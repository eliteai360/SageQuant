"""
SageQuant 数据源适配器 — 百度股市通
概念板块归属 + 个股资金流向（实时分钟级 + 日级历史）

全部零鉴权，不封IP
"""

import requests
import pandas as pd
from typing import Optional
from loguru import logger


BAIDU_HEADERS = {
    "Host": "finance.pae.baidu.com",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/117.0.0.0",
    "Accept": "application/vnd.finance-web.v1+json",
    "Origin": "https://gushitong.baidu.com",
    "Referer": "https://gushitong.baidu.com/",
}


class BaiduAdapter:
    """百度股市通数据适配器"""
    
    def __init__(self):
        logger.info("百度股市通适配器就绪")
    
    # ===== 概念板块归属 =====
    
    def get_concept_blocks(self, code: str) -> dict:
        """
        个股概念板块归属（行业/概念/地域三维分类）
        
        Returns:
            {industry: [...], concept: [...], region: [...], concept_tags: [...]}
        """
        url = (
            f"https://finance.pae.baidu.com/api/getrelatedblock"
            f"?code={code}&market=ab&typeCode=all&finClientType=pc"
        )
        
        try:
            r = requests.get(url, headers=BAIDU_HEADERS, timeout=10)
            d = r.json()
            
            # ⚠️ ResultCode 类型不稳定（int/string），必须统一比较
            if str(d.get("ResultCode", -1)) != "0":
                logger.warning(f"百度概念板块返回错误: {d}")
                return {"industry": [], "concept": [], "region": [], "concept_tags": []}
            
            result = {"industry": [], "concept": [], "region": [], "concept_tags": []}
            for block in d.get("Result", []):
                block_type = block.get("type", "")
                for item in block.get("list", []):
                    entry = {
                        "name": item.get("name", ""),
                        "change_pct": item.get("increase", ""),
                        "desc": item.get("desc", ""),
                    }
                    if "行业" in block_type:
                        result["industry"].append(entry)
                    elif "概念" in block_type:
                        result["concept"].append(entry)
                        result["concept_tags"].append(entry["name"])
                    elif "地域" in block_type:
                        result["region"].append(entry)
            
            return result
        except Exception as e:
            logger.warning(f"百度概念板块拉取失败 {code}: {e}")
            return {"industry": [], "concept": [], "region": [], "concept_tags": []}
    
    # ===== 个股资金流向（日级）=====
    
    def get_fund_flow_history(self, code: str, days: int = 20) -> pd.DataFrame:
        """
        个股资金流向日级历史
        
        Returns:
            DataFrame: date, close, change_pct, main_net, super_net, large_net, medium_net, retail_net
        """
        url = (
            f"https://finance.pae.baidu.com/vapi/v1/fundsortlist"
            f"?code={code}&market=ab&pn=0&rn={days}&finClientType=pc"
        )
        
        try:
            r = requests.get(url, headers=BAIDU_HEADERS, timeout=10)
            d = r.json()
            
            if str(d.get("ResultCode", -1)) != "0":
                return pd.DataFrame()
            
            rows = []
            for item in d.get("Result", {}).get("list", []):
                rows.append({
                    "code": code,
                    "date": item.get("showtime", ""),
                    "close": float(item.get("closepx", 0) or 0),
                    "change_pct": float(item.get("ratio", 0) or 0),
                    "main_net": float(item.get("extMainIn", 0) or 0),
                    "super_net": float(item.get("superNetIn", 0) or 0),
                    "large_net": float(item.get("largeNetIn", 0) or 0),
                    "medium_net": float(item.get("mediumNetIn", 0) or 0),
                    "retail_net": float(item.get("littleNetIn", 0) or 0),
                })
            
            return pd.DataFrame(rows)
        except Exception as e:
            logger.warning(f"百度资金流向拉取失败 {code}: {e}")
            return pd.DataFrame()
    
    # ===== 个股资金流向（分钟级）=====
    
    def get_fund_flow_realtime(self, code: str, trade_date: str) -> list[dict]:
        """
        个股资金流向分钟级实时
        
        Args:
            trade_date: YYYYMMDD 紧凑格式
        
        Returns:
            [{time, mainForce, retail, super, large, price}, ...]
        """
        url = (
            f"https://finance.pae.baidu.com/vapi/v1/fundflow"
            f"?code={code}&market=ab&date={trade_date}&finClientType=pc"
        )
        
        try:
            r = requests.get(url, headers=BAIDU_HEADERS, timeout=10)
            d = r.json()
            
            if str(d.get("ResultCode", -1)) != "0":
                return []
            
            raw = d.get("Result", {}).get("update_data", "")
            if not raw:
                return []
            
            rows = []
            for segment in raw.split(";"):
                parts = segment.split(",")
                if len(parts) >= 9:
                    rows.append({
                        "time": parts[0],
                        "mainForce": float(parts[2]) if parts[2] else 0,
                        "retail": float(parts[3]) if parts[3] else 0,
                        "super": float(parts[4]) if parts[4] else 0,
                        "large": float(parts[5]) if parts[5] else 0,
                        "price": float(parts[8]) if parts[8] else 0,
                    })
            return rows
        except Exception as e:
            logger.warning(f"百度实时资金流失败 {code}: {e}")
            return []
