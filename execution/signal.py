"""
SageQuant 交易信号生成器

每日生成交易信号 → 输出 JSON → 同步到 Windows QMT 执行
"""

import json
from datetime import date, datetime
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Optional
from loguru import logger

from strategies.base import BaseStrategy, TradeSignal


@dataclass
class DailySignal:
    """每日交易信号"""
    date: str
    generated_at: str
    strategy: str
    signals: list[dict]
    summary: dict
    
    def to_json(self, path: Optional[str] = None) -> str:
        """导出为 JSON"""
        data = asdict(self)
        json_str = json.dumps(data, ensure_ascii=False, indent=2, default=str)
        if path:
            Path(path).write_text(json_str)
            logger.info(f"信号已导出: {path}")
        return json_str
    
    @classmethod
    def from_signals(cls, strategy_name: str, signals: list[TradeSignal], summary: dict) -> "DailySignal":
        return cls(
            date=date.today().isoformat(),
            generated_at=datetime.now().isoformat(),
            strategy=strategy_name,
            signals=[{"code": s.code, "name": s.name, "action": s.action, 
                       "weight": s.weight, "price_limit": s.price_limit, "reason": s.reason} 
                      for s in signals],
            summary=summary,
        )


class SignalGenerator:
    """信号生成器"""
    
    def __init__(self, output_dir: str = "reports/signals"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
    
    def generate(
        self,
        strategy: BaseStrategy,
        trade_date: Optional[date] = None,
        dry_run: bool = True,
    ) -> DailySignal:
        """
        生成当日交易信号
        
        Args:
            strategy: 策略实例
            trade_date: 交易日（默认今天）
            dry_run: 仅生成不执行（默认 True）
        
        Returns:
            DailySignal
        """
        if trade_date is None:
            trade_date = date.today()
        
        logger.info(f"🎯 生成信号: {strategy.config.name}, {trade_date}")
        
        # 1. 策略生成原始信号
        raw_signals = strategy.compute_signals(trade_date)
        logger.info(f"  原始信号: {len(raw_signals)} 条")
        
        # 2. 风控过滤
        signals = strategy.risk_check(raw_signals)
        logger.info(f"  风控后信号: {len(signals)} 条")
        
        # 3. 汇总
        buy_count = sum(1 for s in signals if s.action == "BUY")
        sell_count = sum(1 for s in signals if s.action == "SELL")
        
        summary = {
            "total_signals": len(signals),
            "buy": buy_count,
            "sell": sell_count,
            "target_weight": sum(s.weight for s in signals if s.action == "BUY"),
            "dry_run": dry_run,
        }
        
        # 4. 导出
        daily_signal = DailySignal.from_signals(
            strategy.config.name, signals, summary
        )
        
        output_path = self.output_dir / f"signal_{trade_date.isoformat()}.json"
        daily_signal.to_json(str(output_path))
        
        # 打印摘要
        if signals:
            logger.info("  📋 交易信号:")
            for s in signals:
                logger.info(f"    {s.action:4s} {s.code} {s.name:8s} @ {s.weight:.1%} | {s.reason}")
        
        return daily_signal
