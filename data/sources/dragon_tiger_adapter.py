"""
SageQuant 数据源适配器 — 龙虎榜全市场汇总
东财 datacenter API, 绕过 akshare 解析 bug

覆盖: 全市场龙虎榜 + 限售解禁日历
"""

import requests
import pandas as pd
from datetime import datetime, timedelta
from typing import Optional
from loguru import logger


class DragonTigerAdapter:
    """龙虎榜 & 限售解禁数据适配器"""
    
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
            "Referer": "https://data.eastmoney.com/",
        })
        logger.info("龙虎榜适配器就绪")
    
    # ===== 全市场龙虎榜 =====
    
    def get_daily_board(
        self,
        trade_date: Optional[str] = None,
        min_net_buy: Optional[float] = None,
    ) -> pd.DataFrame:
        """
        全市场当日龙虎榜汇总
        
        Args:
            trade_date: YYYY-MM-DD (默认今天)
            min_net_buy: 净买入下限(万元), None=不过滤
        
        Returns:
            DataFrame: code, name, reason, close, change_pct, net_buy_wan, ...
        """
        if trade_date is None:
            trade_date = datetime.now().strftime("%Y-%m-%d")
        
        url = "https://datacenter-web.eastmoney.com/api/data/v1/get"
        params = {
            "reportName": "RPT_DAILYBILLBOARD_DETAILSNEW",
            "columns": "ALL",
            "filter": f"(TRADE_DATE>='{trade_date}')(TRADE_DATE<='{trade_date}')",
            "pageNumber": "1",
            "pageSize": "500",
            "sortTypes": "-1",
            "sortColumns": "BILLBOARD_NET_AMT",
            "source": "WEB",
            "client": "WEB",
        }
        
        try:
            r = self.session.get(url, params=params, timeout=15)
            d = r.json()
            
            if not d.get("success") or not d.get("result"):
                logger.info(f"龙虎榜无数据 ({trade_date})")
                return pd.DataFrame()
            
            data = d["result"].get("data") or []
            if not data:
                return pd.DataFrame()
            
            rows = []
            for row in data:
                net_buy = (row.get("BILLBOARD_NET_AMT") or 0) / 10000
                if min_net_buy is not None and net_buy < min_net_buy:
                    continue
                
                rows.append({
                    "code": str(row.get("SECURITY_CODE", "")),
                    "name": row.get("SECURITY_NAME_ABBR", ""),
                    "trade_date": trade_date,
                    "reason": row.get("EXPLANATION", ""),
                    "close": row.get("CLOSE_PRICE") or 0,
                    "change_pct": round(float(row.get("CHANGE_RATE") or 0), 2),
                    "net_buy_wan": round(net_buy, 1),
                    "buy_wan": round((row.get("BILLBOARD_BUY_AMT") or 0) / 10000, 1),
                    "sell_wan": round((row.get("BILLBOARD_SELL_AMT") or 0) / 10000, 1),
                    "turnover_pct": round(float(row.get("TURNOVERRATE") or 0), 2),
                })
            
            return pd.DataFrame(rows)
        except Exception as e:
            logger.warning(f"全市场龙虎榜拉取失败: {e}")
            return pd.DataFrame()
    
    # ===== 限售解禁 =====
    
    def get_lockup_calendar(
        self,
        trade_date: Optional[str] = None,
        forward_days: int = 90,
    ) -> pd.DataFrame:
        """
        未来限售解禁日历
        
        Args:
            trade_date: YYYY-MM-DD
            forward_days: 向前看多少天
        """
        if trade_date is None:
            trade_date = datetime.now().strftime("%Y-%m-%d")
        
        try:
            df = pd.DataFrame()
            # 逐日拉取（东财API按日查询）
            for i in range(0, forward_days, 30):
                date = (datetime.strptime(trade_date, "%Y-%m-%d") + timedelta(days=i)).strftime("%Y%m%d")
                try:
                    import akshare as ak
                    batch = ak.stock_restricted_release_detail_em(date=date)
                    if batch is not None and not batch.empty:
                        df = pd.concat([df, batch], ignore_index=True)
                except Exception:
                    pass
            
            return df
        except Exception as e:
            logger.warning(f"解禁日历拉取失败: {e}")
            return pd.DataFrame()
