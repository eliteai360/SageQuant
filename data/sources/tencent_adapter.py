"""
SageQuant 数据源适配器 — 腾讯财经
PE/PB/市值/换手率/涨跌停价 — HTTP, GBK编码

不需要 API Key, 不封IP
"""

import urllib.request
import pandas as pd
from typing import Optional
from loguru import logger


class TencentAdapter:
    """腾讯财经行情适配器 — 估值数据主力"""
    
    BASE_URL = "https://qt.gtimg.cn/q="
    
    # 字段索引（实测校准 2026-05-03）
    FIELD_MAP = {
        1:  "name",
        3:  "price",
        4:  "last_close",
        5:  "open",
        31: "change_amt",
        32: "change_pct",
        33: "high",
        34: "low",
        37: "amount_wan",
        38: "turnover_pct",
        39: "pe_ttm",           # ⚠️ 网上教程常写错，这里是pe_ttm不是am
        43: "amplitude_pct",    # ⚠️ 不是PB！是振幅
        44: "mcap_yi",          # 总市值(亿)
        45: "float_mcap_yi",    # 流通市值(亿)
        46: "pb",               # ⚠️ PB在这里，不在43
        47: "limit_up",
        48: "limit_down",
        49: "vol_ratio",
        52: "pe_static",
    }
    
    def __init__(self):
        self.session_headers = {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
        }
        logger.info("腾讯财经适配器就绪")
    
    @staticmethod
    def _prefix_code(code: str) -> str:
        """6位代码 → 腾讯格式"""
        if code.startswith(("6", "9")):
            return f"sh{code}"
        elif code.startswith("8"):
            return f"bj{code}"
        else:
            return f"sz{code}"
    
    def get_quotes(self, codes: list[str]) -> dict[str, dict]:
        """
        批量拉取腾讯财经实时行情
        
        Args:
            codes: ["688017", "300476", "002463"]
            
        Returns:
            {code: {name, price, pe_ttm, pb, mcap_yi, ...}}
        """
        if not codes:
            return {}
        
        prefixed = [self._prefix_code(c) for c in codes]
        url = self.BASE_URL + ",".join(prefixed)
        
        try:
            req = urllib.request.Request(url)
            for k, v in self.session_headers.items():
                req.add_header(k, v)
            resp = urllib.request.urlopen(req, timeout=10)
            data = resp.read().decode("gbk")
        except Exception as e:
            logger.error(f"腾讯财经请求失败: {e}")
            return {}
        
        result = {}
        for line in data.strip().split(";"):
            if not line.strip() or "=" not in line or '"' not in line:
                continue
            
            key = line.split("=")[0].split("_")[-1]
            vals = line.split('"')[1].split("~")
            
            if len(vals) < 53:
                continue
            
            code = key[2:]  # 去掉 sh/sz/bj 前缀
            result[code] = {}
            
            for idx, field_name in self.FIELD_MAP.items():
                raw = vals[idx] if idx < len(vals) else ""
                if field_name in ("name",):
                    result[code][field_name] = raw
                elif raw and raw != "0.000" and raw != "0.00":
                    try:
                        result[code][field_name] = float(raw)
                    except (ValueError, TypeError):
                        result[code][field_name] = 0.0
                else:
                    result[code][field_name] = 0.0
        
        return result
    
    def get_single_quote(self, code: str) -> Optional[dict]:
        """获取单只股票行情"""
        result = self.get_quotes([code])
        return result.get(code)
    
    def quotes_to_dataframe(self, quotes: dict[str, dict]) -> pd.DataFrame:
        """行情字典 → DataFrame"""
        rows = []
        for code, q in quotes.items():
            q["code"] = code
            rows.append(q)
        
        df = pd.DataFrame(rows)
        if not df.empty:
            df = df.set_index("code")
        return df
