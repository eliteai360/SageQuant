"""
SageQuant 日频 ETL 管线

每天 15:30 自动运行，将6个数据源的数据同步到 DuckDB

使用: python -m data.etl.daily_etl [--date YYYYMMDD]
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import duckdb
import yaml
import pandas as pd
from datetime import datetime, date
from pathlib import Path
from typing import Optional
from loguru import logger

from data.sources.mootdx_adapter import MootdxAdapter
from data.sources.tencent_adapter import TencentAdapter
from data.sources.akshare_adapter import AkshareAdapter
from data.sources.ths_adapter import THSAdapter
from data.sources.baidu_adapter import BaiduAdapter
from data.sources.dragon_tiger_adapter import DragonTigerAdapter


class DailyETL:
    """日频 ETL 管线"""
    
    def __init__(self, config_path: str = "config/settings.yaml"):
        # 加载配置
        project_root = Path(__file__).parent.parent.parent
        config_file = project_root / config_path
        if config_file.exists():
            with open(config_file) as f:
                self.config = yaml.safe_load(f)
        else:
            self.config = {}
        
        # DuckDB
        db_path = project_root / self.config.get("data", {}).get("database", "data/database/sagequant.duckdb")
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self.db = duckdb.connect(str(db_path))
        
        # 初始化 schema
        schema_file = project_root / "data/database/schema.sql"
        if schema_file.exists():
            self.db.execute(schema_file.read_text())
            logger.info("DuckDB schema 初始化完成")
        
        # 数据源适配器
        self.mootdx = MootdxAdapter()
        self.tencent = TencentAdapter()
        self.akshare = AkshareAdapter()
        self.ths = THSAdapter()
        self.baidu = BaiduAdapter()
        self.dragon = DragonTigerAdapter()
        
        logger.info("日频 ETL 管线就绪")
    
    def run(self, trade_date: Optional[str] = None):
        """执行全量 ETL"""
        if trade_date is None:
            trade_date = date.today().strftime("%Y-%m-%d")
        
        logger.info(f"🚀 开始日频 ETL: {trade_date}")
        
        steps = [
            ("行情K线", self.sync_kline),
            ("腾讯估值", self.sync_tencent_valuation),
            ("同花顺热点", self.sync_hot_stocks),
            ("北向资金", self.sync_northbound),
            ("资金流向", self.sync_fund_flow),
            ("龙虎榜", self.sync_dragon_tiger),
            ("行业对比", self.sync_industry),
        ]
        
        results = {}
        for name, func in steps:
            try:
                logger.info(f"  📡 {name}...")
                count = func(trade_date)
                results[name] = count
                logger.info(f"    ✅ {name}: {count} 条")
            except Exception as e:
                logger.error(f"    ❌ {name}: {e}")
                results[name] = 0
        
        # 汇总
        total = sum(results.values())
        logger.info(f"📊 ETL 完成: 共 {total} 条, {results}")
        return results
    
    # ===== 各数据源同步 =====
    
    def sync_kline(self, trade_date: str) -> int:
        """同步行情K线 + 基础数据"""
        # 全A股票列表（简化：从腾讯拉取）→ 批量K线
        # 正式版需要维护全A列表，这里从同花顺热点获取当前活跃股票池
        codes = self._get_active_codes(trade_date)
        
        count = 0
        for code in codes[:50]:  # 限制批量大小
            try:
                df = self.mootdx.get_daily_kline(code, count=1)
                if not df.empty:
                    # 只取最新一天
                    latest = df.iloc[-1] if len(df) > 0 else None
                    if latest is not None:
                        self.db.execute("""
                            INSERT OR REPLACE INTO daily_kline 
                            (code, trade_date, open, high, low, close, volume, amount)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """, [code, trade_date, 
                              latest.get("open"), latest.get("high"), 
                              latest.get("low"), latest.get("close"),
                              latest.get("volume"), latest.get("amount")])
                        count += 1
            except Exception:
                pass
        
        return count
    
    def sync_tencent_valuation(self, trade_date: str) -> int:
        """同步腾讯估值数据（PE/PB/市值）"""
        codes = self._get_active_codes(trade_date)
        
        # 批量拉取（每批50个）
        count = 0
        for i in range(0, len(codes), 50):
            batch = codes[i:i+50]
            quotes = self.tencent.get_quotes(batch)
            
            for code, q in quotes.items():
                try:
                    self.db.execute("""
                        UPDATE daily_kline 
                        SET pe_ttm = ?, pb = ?, mcap = ?, float_mcap = ?, 
                            turnover = ?, change_pct = ?, amplitude = ?
                        WHERE code = ? AND trade_date = ?
                    """, [
                        q.get("pe_ttm", 0), q.get("pb", 0),
                        q.get("mcap_yi", 0), q.get("float_mcap_yi", 0),
                        q.get("turnover_pct", 0), q.get("change_pct", 0),
                        q.get("amplitude_pct", 0),
                        code, trade_date,
                    ])
                    count += 1
                except Exception:
                    pass
        
        return count
    
    def sync_hot_stocks(self, trade_date: str) -> int:
        """同步同花顺热点"""
        df = self.ths.get_hot_stocks(trade_date)
        if df.empty:
            return 0
        
        count = 0
        for _, row in df.iterrows():
            try:
                self.db.execute("""
                    INSERT OR REPLACE INTO ths_hot_stocks 
                    (code, trade_date, name, close, change_pct, turnover, amount, reason, dde_net, market)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, [
                    str(row.get("code", "")), trade_date,
                    str(row.get("name", "")),
                    float(row.get("close", 0) or 0),
                    float(row.get("change_pct", 0) or 0),
                    float(row.get("turnover", 0) or 0),
                    float(row.get("amount", 0) or 0),
                    str(row.get("reason", "")),
                    float(row.get("dde_net", 0) or 0),
                    str(row.get("market", "")),
                ])
                count += 1
            except Exception:
                pass
        
        return count
    
    def sync_northbound(self, trade_date: str) -> int:
        """同步北向资金"""
        data = self.ths.get_northbound_daily(trade_date)
        if not data:
            return 0
        
        try:
            self.db.execute("""
                INSERT OR REPLACE INTO northbound_daily 
                (trade_date, hgt_net, sgt_net, total_net)
                VALUES (?, ?, ?, ?)
            """, [
                trade_date,
                data.get("hgt_net", 0),
                data.get("sgt_net", 0),
                data.get("total_net", 0),
            ])
            return 1
        except Exception:
            return 0
    
    def sync_fund_flow(self, trade_date: str) -> int:
        """同步资金流向（采样N只股票）"""
        codes = self._get_active_codes(trade_date)
        sample = codes[:20]  # 采样TOP20
        
        count = 0
        for code in sample:
            try:
                df = self.baidu.get_fund_flow_history(code, days=1)
                if not df.empty:
                    row = df.iloc[0]
                    self.db.execute("""
                        INSERT OR REPLACE INTO fund_flow_daily 
                        (code, trade_date, close, change_pct, main_net, super_net, large_net, medium_net, retail_net)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, [
                        code, trade_date,
                        float(row.get("close", 0) or 0),
                        float(row.get("change_pct", 0) or 0),
                        float(row.get("main_net", 0) or 0),
                        float(row.get("super_net", 0) or 0),
                        float(row.get("large_net", 0) or 0),
                        float(row.get("medium_net", 0) or 0),
                        float(row.get("retail_net", 0) or 0),
                    ])
                    count += 1
            except Exception:
                pass
        
        return count
    
    def sync_dragon_tiger(self, trade_date: str) -> int:
        """同步龙虎榜"""
        df = self.dragon.get_daily_board(trade_date)
        if df.empty:
            return 0
        
        count = 0
        for _, row in df.iterrows():
            try:
                self.db.execute("""
                    INSERT OR REPLACE INTO dragon_tiger 
                    (code, trade_date, name, reason, close, change_pct, net_buy, buy_amt, sell_amt, turnover)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, [
                    str(row.get("code", "")), trade_date,
                    str(row.get("name", "")),
                    str(row.get("reason", "")),
                    float(row.get("close", 0) or 0),
                    float(row.get("change_pct", 0) or 0),
                    float(row.get("net_buy_wan", 0) or 0),
                    float(row.get("buy_wan", 0) or 0),
                    float(row.get("sell_wan", 0) or 0),
                    float(row.get("turnover_pct", 0) or 0),
                ])
                count += 1
            except Exception:
                pass
        
        return count
    
    def sync_industry(self, trade_date: str) -> int:
        """同步行业对比"""
        df = self.akshare.get_industry_comparison()
        if df.empty:
            return 0
        
        count = 0
        for _, row in df.iterrows():
            try:
                self.db.execute("""
                    INSERT OR REPLACE INTO industry_daily 
                    (trade_date, ind_name, change_pct, turnover, net_inflow, up_count, down_count, leader)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, [
                    trade_date,
                    str(row.get("板块", "")),
                    float(row.get("涨跌幅", 0) or 0),
                    float(row.get("总成交额", 0) or 0),
                    float(row.get("净流入", 0) or 0) if "净流入" in df.columns else 0,
                    int(row.get("上涨家数", 0) or 0),
                    int(row.get("下跌家数", 0) or 0),
                    str(row.get("领涨股", "")),
                ])
                count += 1
            except Exception:
                pass
        
        return count
    
    # ===== 辅助 =====
    
    def _get_active_codes(self, trade_date: str) -> list[str]:
        """获取当日活跃股票池（从同花顺热点）"""
        try:
            df = self.ths.get_hot_stocks(trade_date)
            if not df.empty and "code" in df.columns:
                codes = df["code"].dropna().astype(str).tolist()
                return codes[:100]
        except Exception:
            pass
        
        # fallback: 从数据库已有数据获取
        try:
            result = self.db.execute(
                "SELECT DISTINCT code FROM daily_kline ORDER BY code LIMIT 100"
            ).fetchall()
            return [r[0] for r in result]
        except Exception:
            pass
        
        return []
    
    def close(self):
        """关闭数据库连接"""
        self.db.close()


# ===== 命令行入口 =====
if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="SageQuant 日频 ETL")
    parser.add_argument("--date", type=str, default=None, help="日期 YYYY-MM-DD")
    args = parser.parse_args()
    
    etl = DailyETL()
    try:
        results = etl.run(args.date)
        print(f"\n📊 ETL 结果: {results}")
    finally:
        etl.close()
