"""
SageQuant 因子注册表

所有因子在此注册，支持懒加载和缓存。
添加新因子只需在此文件新增条目 + 在对应类别目录下实现计算逻辑。
"""

from typing import Callable, Optional
from datetime import date


# ============================================================
# 因子注册表
# ============================================================
# 格式: {
#    因子名: {
#        "category": "类别",
#        "description": "描述",
#        "func": 计算函数(可选, 懒加载),
#        "params": {额外参数}
#    }
# }

FACTOR_REGISTRY: dict[str, dict] = {
    # ---- 估值因子 ----
    "pe_fwd": {
        "category": "value",
        "description": "前向PE = 股价 / 一致预期EPS",
        "source": ["akshare.forecast_eps", "tencent.price"],
    },
    "pe_ttm": {
        "category": "value",
        "description": "滚动PE(TTM) — 腾讯财经",
        "source": ["tencent.pe_ttm"],
    },
    "pb": {
        "category": "value",
        "description": "市净率 — 腾讯财经",
        "source": ["tencent.pb"],
    },
    "peg": {
        "category": "value",
        "description": "PEG = PE_fwd / (EPS CAGR × 100)",
        "source": ["akshare.forecast_eps", "tencent.price"],
    },
    "pe_digestion": {
        "category": "value",
        "description": "PE消化年限 — 当前PE消化到30x需要多少年",
        "source": ["tencent.pe_ttm", "akshare.forecast_eps"],
    },
    "fcf_yield": {
        "category": "value",
        "description": "自由现金流收益率 = FCF / 市值",
        "source": ["mootdx.finance"],
    },
    "ev_ebitda": {
        "category": "value",
        "description": "企业价值倍数",
        "source": ["mootdx.finance", "tencent.mcap"],
    },

    # ---- 动量因子 ----
    "momentum_1m": {
        "category": "momentum",
        "description": "1个月动量 — 过去20日收益率",
        "source": ["mootdx.kline"],
        "params": {"window": 20},
    },
    "momentum_3m": {
        "category": "momentum",
        "description": "3个月动量 — 过去60日收益率",
        "source": ["mootdx.kline"],
        "params": {"window": 60},
    },
    "momentum_6m": {
        "category": "momentum",
        "description": "6个月动量 — 过去120日收益率",
        "source": ["mootdx.kline"],
        "params": {"window": 120},
    },
    "momentum_12m": {
        "category": "momentum",
        "description": "12个月动量 — 过去250日收益率（剔除最近1月）",
        "source": ["mootdx.kline"],
        "params": {"window": 250, "skip": 20},
    },
    "momentum_1m_rev": {
        "category": "momentum",
        "description": "1个月反转 — 过去20日负收益（反转效应）",
        "source": ["mootdx.kline"],
        "params": {"window": 20, "direction": -1},
    },
    "rsi_14": {
        "category": "momentum",
        "description": "RSI(14) — 相对强弱指标",
        "source": ["mootdx.kline"],
        "params": {"period": 14},
    },
    "macd_signal": {
        "category": "momentum",
        "description": "MACD金叉/死叉信号 (1=金叉, -1=死叉, 0=无)",
        "source": ["mootdx.kline"],
    },
    "volatility_20d": {
        "category": "momentum",
        "description": "20日波动率",
        "source": ["mootdx.kline"],
        "params": {"window": 20},
    },

    # ---- 资金流因子 ----
    "north_flow_5d": {
        "category": "flow",
        "description": "北向资金5日累计净买入",
        "source": ["ths.northbound"],
        "params": {"window": 5},
    },
    "north_flow_20d": {
        "category": "flow",
        "description": "北向资金20日累计净买入",
        "source": ["ths.northbound"],
        "params": {"window": 20},
    },
    "main_force_flow": {
        "category": "flow",
        "description": "主力资金净流入（日级）— 百度股市通",
        "source": ["baidu.fund_flow"],
    },
    "large_order_ratio": {
        "category": "flow",
        "description": "大单净量占比 — 同花顺",
        "source": ["ths.hot"],
    },
    "dragon_net_buy": {
        "category": "flow",
        "description": "龙虎榜机构净买入",
        "source": ["akshare.dragon_tiger"],
    },

    # ---- 情绪因子 ----
    "ths_hot_score": {
        "category": "sentiment",
        "description": "同花顺强势股热度得分（基于reason词频）",
        "source": ["ths.hot"],
    },
    "analyst_upgrade": {
        "category": "sentiment",
        "description": "分析师评级上调信号",
        "source": ["akshare.reports"],
    },
    "report_count": {
        "category": "sentiment",
        "description": "近期研报覆盖数",
        "source": ["akshare.reports"],
    },
    "eps_forecast_up": {
        "category": "sentiment",
        "description": "一致预期EPS上调幅度",
        "source": ["akshare.forecast_eps"],
    },

    # ---- 质量因子 ----
    "roe_ttm": {
        "category": "quality",
        "description": "ROE(TTM) — 净资产收益率",
        "source": ["mootdx.finance"],
    },
    "gross_margin": {
        "category": "quality",
        "description": "毛利率",
        "source": ["mootdx.finance"],
    },
    "net_margin": {
        "category": "quality",
        "description": "净利率",
        "source": ["mootdx.finance"],
    },
    "debt_ratio": {
        "category": "quality",
        "description": "资产负债率",
        "source": ["mootdx.finance"],
    },
    "cash_flow_ratio": {
        "category": "quality",
        "description": "经营现金流/净利润",
        "source": ["mootdx.finance"],
    },

    # ---- 另类因子 ----
    "concept_heat": {
        "category": "alternative",
        "description": "概念板块热度 — 百度概念板块涨跌幅",
        "source": ["baidu.concept"],
    },
    "lockup_pressure": {
        "category": "alternative",
        "description": "解禁压力评分 — 未来90天解禁量/流通市值",
        "source": ["akshare.lockup"],
    },
    "shareholder_change": {
        "category": "alternative",
        "description": "股东户数变化率（筹码集中度）",
        "source": ["mootdx.f10"],
    },
    "inst_coverage": {
        "category": "alternative",
        "description": "机构覆盖密度 — 预测机构数",
        "source": ["akshare.forecast_eps"],
    },
    "turnover_intensity": {
        "category": "alternative",
        "description": "换手率异常度 — 5日均换手 / 20日均换手",
        "source": ["tencent.turnover"],
    },
}


def get_factor_names(category: Optional[str] = None) -> list[str]:
    """获取因子名称列表"""
    if category is None or category == "all":
        return list(FACTOR_REGISTRY.keys())
    return [k for k, v in FACTOR_REGISTRY.items() if v.get("category") == category]


def get_factor_info(name: str) -> Optional[dict]:
    """获取因子详情"""
    return FACTOR_REGISTRY.get(name)


def list_categories() -> list[str]:
    """列出所有因子类别"""
    return sorted(set(v["category"] for v in FACTOR_REGISTRY.values()))
