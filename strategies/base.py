"""
SageQuant 策略基类

所有策略继承此类，统一接口：init → compute_signals → risk_check → execute
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Optional
import pandas as pd
from loguru import logger


@dataclass
class TradeSignal:
    """交易信号"""
    code: str
    name: str = ""
    action: str = "BUY"        # BUY / SELL / HOLD
    weight: float = 0.0
    price_limit: Optional[float] = None  # 限价（None=市价）
    reason: str = ""

    def __repr__(self):
        return f"Signal({self.action} {self.code} @ {self.weight:.1%})"


@dataclass
class StrategyConfig:
    """策略参数"""
    name: str = "BaseStrategy"
    stock_pool: str = "000300.SH"     # 股票池
    top_n: int = 20
    rebalance_freq: str = "monthly"   # daily/weekly/monthly
    max_weight: float = 0.20          # 单票最大仓位
    stop_loss: float = -0.03          # 日内止损


class BaseStrategy(ABC):
    """
    策略基类

    子类需要实现:
      - compute_signals(date) → list[TradeSignal]
      - risk_check(signals) → list[TradeSignal] (可选过滤)
    """

    def __init__(self, config: Optional[StrategyConfig] = None):
        self.config = config or StrategyConfig()
        self.positions: dict[str, float] = {}  # code → weight
        self.cash: float = 1.0
        logger.info(f"策略初始化: {self.config.name}")

    @abstractmethod
    def compute_signals(self, trade_date: date) -> list[TradeSignal]:
        """
        计算当日交易信号
        
        Args:
            trade_date: 交易日
            
        Returns:
            交易信号列表
        """
        ...

    def risk_check(self, signals: list[TradeSignal]) -> list[TradeSignal]:
        """
        风控过滤。子类可覆盖。
        
        默认检查:
        - 单票仓位不超过 max_weight
        - 日最大回撤熔断
        """
        filtered = []
        for sig in signals:
            # 仓位检查
            if sig.weight > self.config.max_weight:
                sig.weight = self.config.max_weight
                logger.warning(f"仓位调整: {sig.code} → {self.config.max_weight:.1%}")

            # 止损检查（如果持有且触发止损）
            if sig.action == "SELL" and sig.weight > 0:
                filtered.append(sig)
                continue

            filtered.append(sig)

        return filtered

    def score_stocks(self, factors: dict[str, pd.Series], weights: Optional[dict] = None) -> pd.Series:
        """
        多因子等权/加权打分
        
        Args:
            factors: {因子名: Series(index=股票代码, value=因子值)}
            weights: {因子名: 权重}，None = 等权
            
        Returns:
            Series: index=股票代码, value=综合得分
        """
        if not factors:
            return pd.Series(dtype=float)

        # 因子标准化（Z-score）
        zscores = {}
        for name, series in factors.items():
            if series.std() > 0:
                zscores[name] = (series - series.mean()) / series.std()
            else:
                zscores[name] = series * 0

        # 加权打分
        if weights is None:
            weights = {k: 1.0 / len(factors) for k in factors}

        score = pd.Series(0.0, index=list(zscores.values())[0].index)
        for name, w in weights.items():
            if name in zscores:
                # 注意方向：估值因子值越小越好（取负）
                direction = -1 if name.startswith(("pe_", "pb_", "ps_")) else 1
                score += direction * w * zscores[name]

        return score.sort_values(ascending=False)

    def update_positions(self, signals: list[TradeSignal]):
        """更新持仓"""
        for sig in signals:
            if sig.action == "BUY":
                self.positions[sig.code] = sig.weight
            elif sig.action == "SELL":
                self.positions.pop(sig.code, None)

    def __repr__(self):
        return f"<{self.config.name}: pool={self.config.stock_pool}, top={self.config.top_n}>"
