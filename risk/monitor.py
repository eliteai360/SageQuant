"""
SageQuant 风控监控 — 实时风险监控 + 熔断机制
"""

import time
from dataclasses import dataclass, field
from datetime import datetime, date
from typing import Optional
import pandas as pd
from loguru import logger


@dataclass
class RiskConfig:
    """风控参数"""
    max_position_pct: float = 0.20       # 单票最大仓位
    max_total_position: float = 0.95     # 总仓位上限
    max_industry_exposure: float = 0.30  # 单行业最大暴露
    stop_loss_daily: float = -0.03       # 日内止损线
    stop_loss_total: float = -0.08       # 累计止损线
    take_profit: float = 0.20            # 止盈线
    circuit_daily_dd: float = 0.05       # 日回撤熔断
    circuit_weekly_dd: float = 0.10      # 周回撤熔断


@dataclass
class RiskAlert:
    """风控告警"""
    level: str                # INFO / WARN / CRITICAL
    rule: str                 # 触发规则
    detail: str               # 详情
    timestamp: datetime = field(default_factory=datetime.now)


class CircuitBreaker:
    """熔断器"""
    
    def __init__(self, config: RiskConfig):
        self.config = config
        self.triggered = False
        self.trigger_reason: Optional[str] = None
        self.trigger_time: Optional[datetime] = None
        self.daily_pnl: float = 0.0
        self.weekly_pnl: float = 0.0
        self.start_value: float = 0.0
    
    def update(self, current_value: float, start_of_day_value: float, start_of_week_value: float):
        """更新熔断器状态"""
        if self.triggered:
            return  # 已经熔断，不再检查
        
        self.daily_pnl = (current_value / start_of_day_value - 1) if start_of_day_value > 0 else 0
        self.weekly_pnl = (current_value / start_of_week_value - 1) if start_of_week_value > 0 else 0
        
        # 日回撤熔断
        if self.daily_pnl < -self.config.circuit_daily_dd:
            self._trip(f"日内回撤 {self.daily_pnl:.2%} 超过熔断线 {self.config.circuit_daily_dd:.1%}")
            return
        
        # 周回撤熔断
        if self.weekly_pnl < -self.config.circuit_weekly_dd:
            self._trip(f"周回撤 {self.weekly_pnl:.2%} 超过熔断线 {self.config.circuit_weekly_dd:.1%}")
            return
    
    def _trip(self, reason: str):
        """触发熔断"""
        self.triggered = True
        self.trigger_reason = reason
        self.trigger_time = datetime.now()
        logger.critical(f"🔴 熔断触发: {reason}")
    
    def reset(self):
        """重置熔断（新交易日）"""
        self.triggered = False
        self.trigger_reason = None
        self.trigger_time = None
        self.daily_pnl = 0.0


class RiskMonitor:
    """实时风控监控器"""
    
    def __init__(self, config: Optional[RiskConfig] = None):
        self.config = config or RiskConfig()
        self.breaker = CircuitBreaker(self.config)
        self.alerts: list[RiskAlert] = []
        
        # 持仓数据
        self.positions: dict[str, dict] = {}     # code → {weight, cost, industry, ...}
        self.total_value: float = 0.0
        self.start_of_day_value: float = 0.0
        self.start_of_week_value: float = 0.0
    
    def update_positions(self, positions: dict[str, dict], total_value: float):
        """更新持仓"""
        self.positions = positions
        self.total_value = total_value
    
    def check_all(self) -> list[RiskAlert]:
        """执行全部风控检查"""
        new_alerts = []
        
        # 1. 单票仓位检查
        for code, pos in self.positions.items():
            weight = pos.get("weight", 0)
            if weight > self.config.max_position_pct:
                new_alerts.append(RiskAlert(
                    level="WARN",
                    rule="单票仓位超限",
                    detail=f"{code} 仓位 {weight:.1%} > {self.config.max_position_pct:.1%}",
                ))
        
        # 2. 总仓位检查
        total_weight = sum(p.get("weight", 0) for p in self.positions.values())
        if total_weight > self.config.max_total_position:
            new_alerts.append(RiskAlert(
                level="WARN",
                rule="总仓位超限",
                detail=f"总仓位 {total_weight:.1%} > {self.config.max_total_position:.1%}",
            ))
        
        # 3. 行业暴露检查
        industry_weights: dict[str, float] = {}
        for code, pos in self.positions.items():
            industry = pos.get("industry", "未知")
            industry_weights[industry] = industry_weights.get(industry, 0) + pos.get("weight", 0)
        
        for industry, weight in industry_weights.items():
            if weight > self.config.max_industry_exposure:
                new_alerts.append(RiskAlert(
                    level="WARN",
                    rule="行业暴露超限",
                    detail=f"{industry} 行业暴露 {weight:.1%} > {self.config.max_industry_exposure:.1%}",
                ))
        
        # 4. 熔断检查
        self.breaker.update(
            self.total_value,
            self.start_of_day_value,
            self.start_of_week_value,
        )
        if self.breaker.triggered:
            new_alerts.append(RiskAlert(
                level="CRITICAL",
                rule="熔断触发",
                detail=self.breaker.trigger_reason or "未知原因",
            ))
        
        # 5. 止损检查
        for code, pos in self.positions.items():
            pnl_pct = pos.get("pnl_pct", 0)
            if pnl_pct < self.config.stop_loss_daily:
                new_alerts.append(RiskAlert(
                    level="CRITICAL",
                    rule="日内止损触发",
                    detail=f"{code} 亏损 {pnl_pct:.2%} 触发止损线 {self.config.stop_loss_daily:.1%}",
                ))
        
        self.alerts.extend(new_alerts)
        return new_alerts
    
    def is_trading_allowed(self) -> bool:
        """是否允许继续交易"""
        # 熔断状态下禁止开新仓，只允许平仓
        if self.breaker.triggered:
            return False
        return True
    
    def get_summary(self) -> dict:
        """风控摘要"""
        total_weight = sum(p.get("weight", 0) for p in self.positions.values())
        return {
            "总仓位": f"{total_weight:.1%}",
            "持仓数": len(self.positions),
            "日盈亏": f"{self.breaker.daily_pnl:.2%}",
            "熔断状态": "🔴 已熔断" if self.breaker.triggered else "🟢 正常",
            "告警数": len([a for a in self.alerts if a.level == "CRITICAL"]),
        }
