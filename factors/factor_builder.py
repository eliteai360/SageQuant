"""
SageQuant 因子计算引擎

从 DuckDB 读取数据，计算 35 个因子，输出标准化因子表。

用法:
  builder = FactorBuilder()
  factors = builder.compute_all("2026-06-06")
  # factors: DataFrame, index=stock_code, columns=factor_names
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import duckdb
import pandas as pd
import numpy as np
from pathlib import Path
from datetime import date, datetime, timedelta
from typing import Optional
from loguru import logger

from factors.factor_registry import FACTOR_REGISTRY, get_factor_names


class FactorBuilder:
    """因子计算引擎"""
    
    def __init__(self, db_path: Optional[str] = None):
        if db_path is None:
            project_root = Path(__file__).parent.parent
            db_path = str(project_root / "data" / "database" / "sagequant.duckdb")
        
        self.db = duckdb.connect(db_path)
        logger.info("因子计算引擎就绪")
    
    # ================================================================
    # 估值因子
    # ================================================================
    
    def pe_fwd(self, trade_date: str) -> pd.Series:
        """
        前向PE = 当前股价 / 一致预期EPS
        
        需要: 腾讯股价 + akshare一致预期
        """
        try:
            price_df = self.db.execute(f"""
                SELECT code, close FROM daily_kline WHERE trade_date = '{trade_date}'
            """).df()
            
            # 一致预期取最新一期
            eps_df = self.db.execute(f"""
                SELECT code, eps_avg FROM analyst_forecast 
                WHERE trade_date <= '{trade_date}'
                QUALIFY ROW_NUMBER() OVER (PARTITION BY code ORDER BY forecast_year) = 1
            """).df()
            
            merged = price_df.merge(eps_df, on="code", how="left")
            merged["pe_fwd"] = merged["close"] / merged["eps_avg"].replace(0, np.nan)
            return merged.set_index("code")["pe_fwd"]
        except Exception as e:
            logger.warning(f"pe_fwd 计算失败: {e}")
            return pd.Series(dtype=float)
    
    def pe_ttm(self, trade_date: str) -> pd.Series:
        """PE(TTM) — 直接从腾讯财经获取"""
        try:
            df = self.db.execute(f"""
                SELECT code, pe_ttm FROM daily_kline WHERE trade_date = '{trade_date}'
            """).df()
            return df.set_index("code")["pe_ttm"]
        except Exception:
            return pd.Series(dtype=float)
    
    def pb(self, trade_date: str) -> pd.Series:
        """市净率"""
        try:
            df = self.db.execute(f"""
                SELECT code, pb FROM daily_kline WHERE trade_date = '{trade_date}'
            """).df()
            return df.set_index("code")["pb"]
        except Exception:
            return pd.Series(dtype=float)
    
    def peg(self, trade_date: str) -> pd.Series:
        """
        PEG = PE_fwd / (EPS CAGR × 100)
        """
        pe = self.pe_fwd(trade_date)
        if pe.empty:
            return pd.Series(dtype=float)
        
        # EPS CAGR: (next_year_eps / current_year_eps) - 1
        try:
            eps = self.db.execute(f"""
                SELECT code, forecast_year, eps_avg FROM analyst_forecast
                WHERE trade_date <= '{trade_date}'
                ORDER BY code, forecast_year
            """).df()
            
            if eps.empty:
                return pd.Series(dtype=float)
            
            # 对每个code取最近两年
            eps_pivot = eps.pivot(index="code", columns="forecast_year", values="eps_avg")
            if len(eps_pivot.columns) >= 2:
                cagr = (eps_pivot.iloc[:, 1] / eps_pivot.iloc[:, 0]) - 1
            else:
                cagr = pd.Series(0, index=eps_pivot.index)
            
            result = pe / (cagr * 100)
            result.replace([np.inf, -np.inf], np.nan, inplace=True)
            return result
        except Exception as e:
            logger.warning(f"PEG 计算失败: {e}")
            return pd.Series(dtype=float)
    
    def pe_digestion(self, trade_date: str) -> pd.Series:
        """
        PE消化年限 = ln(PE / 30) / ln(1 + CAGR)
        """
        pe = self.pe_fwd(trade_date)
        if pe.empty:
            return pd.Series(dtype=float)
        
        try:
            eps = self.db.execute(f"""
                SELECT code, forecast_year, eps_avg FROM analyst_forecast
                WHERE trade_date <= '{trade_date}'
                ORDER BY code, forecast_year
            """).df()
            
            if eps.empty:
                return pd.Series(dtype=float)
            
            eps_pivot = eps.pivot(index="code", columns="forecast_year", values="eps_avg")
            if len(eps_pivot.columns) >= 2:
                cagr = (eps_pivot.iloc[:, 1] / eps_pivot.iloc[:, 0]) - 1
            else:
                cagr = pd.Series(0, index=eps_pivot.index)
            
            result = pd.Series(np.log(pe / 30) / np.log(1 + cagr.clip(lower=-0.99)), index=pe.index)
            result.replace([np.inf, -np.inf], np.nan, inplace=True)
            result = result.clip(lower=0)
            return result
        except Exception as e:
            logger.warning(f"PE消化计算失败: {e}")
            return pd.Series(dtype=float)
    
    # ================================================================
    # 动量因子
    # ================================================================
    
    def _momentum(self, trade_date: str, window: int, skip: int = 0) -> pd.Series:
        """通用动量计算"""
        try:
            # 获取过去window+skip天的数据
            end = pd.Timestamp(trade_date)
            start = end - pd.Timedelta(days=window * 2)  # 多取一些以防非交易日
            
            df = self.db.execute(f"""
                SELECT code, trade_date, close FROM daily_kline
                WHERE trade_date >= '{start.strftime('%Y-%m-%d')}' 
                  AND trade_date <= '{trade_date}'
                ORDER BY code, trade_date
            """).df()
            
            if df.empty:
                return pd.Series(dtype=float)
            
            result = {}
            for code, group in df.groupby("code"):
                if len(group) >= window + skip:
                    # 取最近window天，跳过最近skip天
                    prices = group["close"].values
                    if skip > 0:
                        prices = prices[:-(skip)]
                    ret = (prices[-1] / prices[-min(window, len(prices))] - 1)
                    result[code] = ret
            
            return pd.Series(result)
        except Exception as e:
            logger.warning(f"动量计算失败 window={window}: {e}")
            return pd.Series(dtype=float)
    
    def momentum_1m(self, trade_date: str) -> pd.Series:
        return self._momentum(trade_date, 20)
    
    def momentum_3m(self, trade_date: str) -> pd.Series:
        return self._momentum(trade_date, 60)
    
    def momentum_6m(self, trade_date: str) -> pd.Series:
        return self._momentum(trade_date, 120)
    
    def momentum_12m(self, trade_date: str) -> pd.Series:
        """12月动量，剔除最近1月"""
        return self._momentum(trade_date, 250, skip=20)
    
    def momentum_1m_rev(self, trade_date: str) -> pd.Series:
        """1月反转（取负）"""
        mom = self.momentum_1m(trade_date)
        return -mom if not mom.empty else mom
    
    def rsi_14(self, trade_date: str) -> pd.Series:
        """RSI(14)"""
        try:
            start = pd.Timestamp(trade_date) - pd.Timedelta(days=30)
            df = self.db.execute(f"""
                SELECT code, trade_date, close FROM daily_kline
                WHERE trade_date >= '{start.strftime('%Y-%m-%d')}' AND trade_date <= '{trade_date}'
                ORDER BY code, trade_date
            """).df()
            
            if df.empty:
                return pd.Series(dtype=float)
            
            result = {}
            for code, group in df.groupby("code"):
                if len(group) >= 14:
                    delta = group["close"].diff()
                    gain = delta.clip(lower=0).rolling(14).mean()
                    loss = (-delta.clip(upper=0)).rolling(14).mean()
                    rs = gain / loss.replace(0, np.nan)
                    rsi = 100 - (100 / (1 + rs))
                    result[code] = rsi.iloc[-1]
            
            return pd.Series(result)
        except Exception:
            return pd.Series(dtype=float)
    
    def volatility_20d(self, trade_date: str) -> pd.Series:
        """20日波动率"""
        try:
            start = pd.Timestamp(trade_date) - pd.Timedelta(days=40)
            df = self.db.execute(f"""
                SELECT code, trade_date, close FROM daily_kline
                WHERE trade_date >= '{start.strftime('%Y-%m-%d')}' AND trade_date <= '{trade_date}'
                ORDER BY code, trade_date
            """).df()
            
            if df.empty:
                return pd.Series(dtype=float)
            
            result = {}
            for code, group in df.groupby("code"):
                if len(group) >= 20:
                    returns = group["close"].pct_change().dropna()
                    result[code] = returns.iloc[-20:].std() * np.sqrt(252)
            
            return pd.Series(result)
        except Exception:
            return pd.Series(dtype=float)
    
    # ================================================================
    # 资金流因子
    # ================================================================
    
    def _north_flow_window(self, trade_date: str, window: int) -> pd.Series:
        """北向资金N日累计净买"""
        try:
            df = self.db.execute(f"""
                SELECT trade_date, total_net FROM northbound_daily
                WHERE trade_date <= '{trade_date}'
                ORDER BY trade_date DESC
                LIMIT {window}
            """).df()
            
            if df.empty:
                return pd.Series(dtype=float)
            
            # 北向是全市场的，这里返回总量
            # 个股北向需要 xtdata（QMT），这里用全市场替代
            total = df["total_net"].sum()
            return pd.Series({"market": total})
        except Exception:
            return pd.Series(dtype=float)
    
    def north_flow_5d(self, trade_date: str) -> pd.Series:
        return self._north_flow_window(trade_date, 5)
    
    def north_flow_20d(self, trade_date: str) -> pd.Series:
        return self._north_flow_window(trade_date, 20)
    
    def main_force_flow(self, trade_date: str) -> pd.Series:
        """主力资金净流入（日级）"""
        try:
            df = self.db.execute(f"""
                SELECT code, main_net FROM fund_flow_daily WHERE trade_date = '{trade_date}'
            """).df()
            return df.set_index("code")["main_net"] if not df.empty else pd.Series(dtype=float)
        except Exception:
            return pd.Series(dtype=float)
    
    def large_order_ratio(self, trade_date: str) -> pd.Series:
        """大单净量"""
        try:
            df = self.db.execute(f"""
                SELECT code, dde_net FROM ths_hot_stocks WHERE trade_date = '{trade_date}'
            """).df()
            return df.set_index("code")["dde_net"] if not df.empty else pd.Series(dtype=float)
        except Exception:
            return pd.Series(dtype=float)
    
    def dragon_net_buy(self, trade_date: str) -> pd.Series:
        """龙虎榜净买入"""
        try:
            df = self.db.execute(f"""
                SELECT code, net_buy FROM dragon_tiger WHERE trade_date = '{trade_date}'
            """).df()
            return df.set_index("code")["net_buy"] if not df.empty else pd.Series(dtype=float)
        except Exception:
            return pd.Series(dtype=float)
    
    # ================================================================
    # 情绪因子
    # ================================================================
    
    def ths_hot_score(self, trade_date: str) -> pd.Series:
        """同花顺强势股热度得分（基于reason词频）"""
        try:
            df = self.db.execute(f"""
                SELECT code, reason FROM ths_hot_stocks WHERE trade_date = '{trade_date}'
            """).df()
            
            if df.empty:
                return pd.Series(dtype=float)
            
            # 简单热度: 有reason=1, 无=0
            df["hot_score"] = df["reason"].notna().astype(float)
            return df.set_index("code")["hot_score"]
        except Exception:
            return pd.Series(dtype=float)
    
    def analyst_upgrade(self, trade_date: str) -> pd.Series:
        """分析师评级上调（简化：一致预期上调）"""
        # 简化实现：比较最近两次一致预期
        try:
            recent = self.db.execute(f"""
                SELECT code, eps_avg, trade_date FROM analyst_forecast
                WHERE trade_date <= '{trade_date}'
                QUALIFY ROW_NUMBER() OVER (PARTITION BY code ORDER BY trade_date DESC) <= 2
            """).df()
            
            if recent.empty:
                return pd.Series(dtype=float)
            
            result = {}
            for code, group in recent.groupby("code"):
                if len(group) >= 2:
                    result[code] = 1.0 if group.iloc[0]["eps_avg"] > group.iloc[1]["eps_avg"] else 0.0
            
            return pd.Series(result)
        except Exception:
            return pd.Series(dtype=float)
    
    def report_count(self, trade_date: str) -> pd.Series:
        """近期研报数（简化）"""
        return pd.Series(dtype=float)  # 需要研报表，暂空
    
    def eps_forecast_up(self, trade_date: str) -> pd.Series:
        """一致预期EPS上调幅度"""
        try:
            recent = self.db.execute(f"""
                SELECT code, eps_avg, trade_date FROM analyst_forecast
                WHERE trade_date <= '{trade_date}'
                QUALIFY ROW_NUMBER() OVER (PARTITION BY code ORDER BY trade_date DESC) <= 2
            """).df()
            
            if recent.empty:
                return pd.Series(dtype=float)
            
            result = {}
            for code, group in recent.groupby("code"):
                if len(group) >= 2:
                    old, new = group.iloc[1]["eps_avg"], group.iloc[0]["eps_avg"]
                    if old > 0:
                        result[code] = (new / old) - 1
            
            return pd.Series(result)
        except Exception:
            return pd.Series(dtype=float)
    
    # ================================================================
    # 综合计算
    # ================================================================
    
    def compute_all(self, trade_date: Optional[str] = None) -> pd.DataFrame:
        """
        计算所有因子
        
        Returns:
            DataFrame: index=code, columns=factor_names
        """
        if trade_date is None:
            trade_date = date.today().strftime("%Y-%m-%d")
        
        logger.info(f"🧮 计算因子: {trade_date}")
        
        factor_methods = {
            "pe_fwd": self.pe_fwd, "pe_ttm": self.pe_ttm, "pb": self.pb,
            "peg": self.peg, "pe_digestion": self.pe_digestion,
            "momentum_1m": self.momentum_1m, "momentum_3m": self.momentum_3m,
            "momentum_6m": self.momentum_6m, "momentum_12m": self.momentum_12m,
            "momentum_1m_rev": self.momentum_1m_rev,
            "rsi_14": self.rsi_14, "volatility_20d": self.volatility_20d,
            "north_flow_5d": self.north_flow_5d, "north_flow_20d": self.north_flow_20d,
            "main_force_flow": self.main_force_flow, "large_order_ratio": self.large_order_ratio,
            "dragon_net_buy": self.dragon_net_buy,
            "ths_hot_score": self.ths_hot_score, "analyst_upgrade": self.analyst_upgrade,
            "eps_forecast_up": self.eps_forecast_up,
        }
        
        results = {}
        for name, method in factor_methods.items():
            try:
                s = method(trade_date)
                if not s.empty:
                    results[name] = s
            except Exception as e:
                logger.warning(f"因子 {name} 计算失败: {e}")
        
        if not results:
            logger.error("所有因子计算失败")
            return pd.DataFrame()
        
        df = pd.DataFrame(results)
        df.index.name = "code"
        
        logger.info(f"✅ 因子计算完成: {len(df)} 只股票, {len(df.columns)} 个因子")
        return df
    
    def compute_subset(self, trade_date: str, factor_names: list[str]) -> pd.DataFrame:
        """计算指定因子子集"""
        all_df = self.compute_all(trade_date)
        available = [f for f in factor_names if f in all_df.columns]
        return all_df[available]
    
    def close(self):
        self.db.close()
