"""
SageQuant 数据源适配器 — mootdx
行情K线 + 五档盘口 + 逐笔成交 + 财务快照 + F10

依赖: pip install mootdx
"""

import pandas as pd
from datetime import datetime, date
from typing import Optional
from loguru import logger

from mootdx.quotes import Quotes


class MootdxAdapter:
    """mootdx 行情数据适配器 — TCP 连通达信服务器(7709)"""
    
    def __init__(self):
        self.client = Quotes.factory(market="std")
        logger.info("mootdx 适配器就绪")
    
    # ===== K线数据 =====
    
    def get_kline(
        self,
        code: str,
        category: int = 4,
        count: int = 250,
    ) -> pd.DataFrame:
        """
        拉取K线数据
        
        Args:
            code: 6位股票代码
            category: 4=日线, 5=周线, 6=月线, 
                      7=1min, 8=5min, 9=15min, 10=30min, 11=60min
            count: K线数量
        
        Returns:
            DataFrame: open, close, high, low, vol, amount, datetime
        """
        try:
            df = self.client.bars(symbol=code, category=category, offset=count)
            if df is None or df.empty:
                return pd.DataFrame()
            
            df = df.rename(columns={
                "open": "open",
                "close": "close",
                "high": "high",
                "low": "low",
                "vol": "volume",
                "amount": "amount",
            })
            df["code"] = code
            return df
        except Exception as e:
            logger.warning(f"mootdx K线拉取失败 {code}: {e}")
            return pd.DataFrame()
    
    def get_daily_kline(self, code: str, count: int = 250) -> pd.DataFrame:
        """获取日K线"""
        return self.get_kline(code, category=4, count=count)
    
    # ===== 实时报价 =====
    
    def get_realtime_quotes(self, codes: list[str]) -> pd.DataFrame:
        """
        获取实时报价（46字段）
        
        Returns:
            DataFrame: price, open, high, low, bid1~bid5, ask1~ask5, vol, amount
        """
        try:
            df = self.client.quotes(symbol=codes)
            if df is None or df.empty:
                return pd.DataFrame()
            return df
        except Exception as e:
            logger.warning(f"mootdx 实时报价失败: {e}")
            return pd.DataFrame()
    
    # ===== 逐笔成交 =====
    
    def get_transactions(self, code: str, trade_date: Optional[str] = None) -> pd.DataFrame:
        """
        逐笔成交（仅交易时间有数据）
        
        Args:
            trade_date: YYYYMMDD 格式
        """
        if trade_date is None:
            trade_date = datetime.now().strftime("%Y%m%d")
        try:
            df = self.client.transaction(symbol=code, date=trade_date)
            return df if df is not None else pd.DataFrame()
        except Exception as e:
            logger.warning(f"mootdx 逐笔成交失败 {code}: {e}")
            return pd.DataFrame()
    
    # ===== 财务快照 =====
    
    def get_finance(self, code: str) -> dict:
        """
        获取季报财务快照（37字段）
        
        核心字段: eps, bvps, roe, net_profit, revenue,
                  total_shares, float_shares, 每股公积金, 每股未分配
        """
        try:
            data = self.client.finance(symbol=code)
            return data or {}
        except Exception as e:
            logger.warning(f"mootdx 财务快照失败 {code}: {e}")
            return {}
    
    def get_finance_dataframe(self, codes: list[str]) -> pd.DataFrame:
        """批量获取财务快照 → DataFrame"""
        rows = []
        for code in codes:
            fin = self.get_finance(code)
            if fin:
                fin["code"] = code
                rows.append(fin)
        return pd.DataFrame(rows)
    
    # ===== F10 公司资料 =====
    
    F10_CATEGORIES = [
        "最新提示", "公司概况", "财务分析",
        "股东研究", "股本结构", "资本运作",
        "业内点评", "行业分析", "公司大事",
    ]
    
    def get_f10(self, code: str, category: str = "最新提示") -> str:
        """获取F10文本资料"""
        try:
            text = self.client.F10(symbol=code, name=category)
            return text or ""
        except Exception as e:
            logger.warning(f"mootdx F10失败 {code}/{category}: {e}")
            return ""
    
    # ===== 辅助 =====
    
    @staticmethod
    def get_market_prefix(code: str) -> str:
        """获取市场前缀"""
        if code.startswith(("6", "9")):
            return "sh"
        elif code.startswith("8"):
            return "bj"
        else:
            return "sz"
    
    @staticmethod
    def normalize_code(code: str) -> str:
        """归一化股票代码为6位数字"""
        return code.replace("SH", "").replace("SZ", "").replace("BJ", "").replace("sh", "").replace("sz", "").replace("bj", "").replace(".SH", "").replace(".SZ", "").replace(".BJ", "")
