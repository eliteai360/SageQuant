"""
SageQuant 数据源适配器 — akshare
研报/机构一致预期/新闻/公告/龙虎榜/限售解禁

依赖: pip install akshare
"""

import akshare as ak
import pandas as pd
from datetime import datetime, timedelta
from typing import Optional
from loguru import logger


class AkshareAdapter:
    """akshare 综合数据适配器"""
    
    def __init__(self):
        logger.info("akshare 适配器就绪")
    
    # ===== 一致预期 EPS =====
    
    def get_forecast_eps(self, code: str) -> pd.DataFrame:
        """
        机构一致预期 EPS（同花顺源）
        
        Returns:
            DataFrame: 年度, 预测机构数, 最小值, 均值, 最大值, 行业平均数
        """
        try:
            df = ak.stock_profit_forecast_ths(
                symbol=code,
                indicator="预测年报每股收益",
            )
            if df is None or df.empty:
                return pd.DataFrame()
            return df
        except Exception as e:
            logger.warning(f"一致预期EPS拉取失败 {code}: {e}")
            return pd.DataFrame()
    
    # ===== 研报 =====
    
    def get_reports(self, code: str, max_pages: int = 3) -> pd.DataFrame:
        """
        东财研报列表
        
        Returns:
            DataFrame: title, publishDate, orgSName, predictThisYearEps, ...
        """
        import requests
        import time
        
        all_records = []
        session = requests.Session()
        session.headers.update({
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
            "Referer": "https://data.eastmoney.com/",
        })
        
        for page in range(1, max_pages + 1):
            try:
                params = {
                    "industryCode": "*", "pageSize": "50", "industry": "*",
                    "rating": "*", "ratingChange": "*",
                    "beginTime": "2000-01-01", "endTime": "2030-01-01",
                    "pageNo": str(page), "fields": "", "qType": "0",
                    "orgCode": "", "code": code, "rcode": "",
                    "p": str(page), "pageNum": str(page),
                }
                r = session.get(
                    "https://reportapi.eastmoney.com/report/list",
                    params=params,
                    timeout=30,
                )
                d = r.json()
                rows = d.get("data") or []
                if not rows:
                    break
                all_records.extend(rows)
                
                total_pages = d.get("TotalPage", 1) or 1
                if page >= total_pages:
                    break
                
                time.sleep(0.5)
            except Exception as e:
                logger.warning(f"研报拉取失败 page={page}: {e}")
                break
        
        return pd.DataFrame(all_records)
    
    # ===== 新闻 =====
    
    def get_stock_news(self, code: str) -> pd.DataFrame:
        """个股新闻（东财）"""
        try:
            return ak.stock_news_em(symbol=code)
        except Exception as e:
            logger.warning(f"个股新闻拉取失败 {code}: {e}")
            return pd.DataFrame()
    
    def get_flash_news(self) -> pd.DataFrame:
        """财联社电报快讯"""
        try:
            return ak.stock_info_global_cls()
        except Exception as e:
            logger.warning(f"财联社快讯拉取失败: {e}")
            return pd.DataFrame()
    
    # ===== 公告 =====
    
    def get_disclosure(self, code: str) -> pd.DataFrame:
        """巨潮公告"""
        market_map = {"6": "沪市", "0": "深市", "3": "深市", "8": "北交所"}
        market = market_map.get(code[0], "深市")
        try:
            return ak.stock_zh_a_disclosure_report_cninfo(
                symbol=code, market=market
            )
        except Exception as e:
            logger.warning(f"公告拉取失败 {code}: {e}")
            return pd.DataFrame()
    
    # ===== 龙虎榜（个股维度）=====
    
    def get_dragon_tiger_detail(
        self,
        code: str,
        start_date: str,
        end_date: str,
    ) -> pd.DataFrame:
        """龙虎榜上榜记录"""
        try:
            return ak.stock_lhb_detail_em(
                start_date=start_date.replace("-", ""),
                end_date=end_date.replace("-", ""),
            )
        except Exception as e:
            logger.warning(f"龙虎榜拉取失败: {e}")
            return pd.DataFrame()
    
    def get_dragon_tiger_seats(self, code: str, trade_date: str, flag: str = "买入") -> pd.DataFrame:
        """龙虎榜席位明细"""
        try:
            return ak.stock_lhb_stock_detail_em(
                symbol=code,
                date=trade_date.replace("-", "")[:8],
                flag=flag,
            )
        except Exception as e:
            logger.warning(f"龙虎榜席位失败: {e}")
            return pd.DataFrame()
    
    # ===== 限售解禁 =====
    
    def get_lockup_history(self, code: str) -> pd.DataFrame:
        """限售解禁记录"""
        try:
            return ak.stock_restricted_release_queue_em(symbol=code)
        except Exception as e:
            logger.warning(f"解禁记录拉取失败: {e}")
            return pd.DataFrame()
    
    def get_lockup_upcoming(self, trade_date: str) -> pd.DataFrame:
        """全市场待解禁"""
        try:
            return ak.stock_restricted_release_detail_em(
                date=trade_date.replace("-", "")
            )
        except Exception as e:
            logger.warning(f"待解禁拉取失败: {e}")
            return pd.DataFrame()
    
    # ===== 个股基本面 =====
    
    def get_stock_info(self, code: str) -> pd.DataFrame:
        """个股基本信息"""
        try:
            return ak.stock_individual_info_em(symbol=code)
        except Exception as e:
            logger.warning(f"个股信息拉取失败: {e}")
            return pd.DataFrame()
    
    # ===== 行业对比 =====
    
    def get_industry_comparison(self) -> pd.DataFrame:
        """全行业涨跌排名（同花顺~90行业）"""
        try:
            return ak.stock_board_industry_summary_ths()
        except Exception as e:
            logger.warning(f"行业对比拉取失败: {e}")
            return pd.DataFrame()
