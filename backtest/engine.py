"""
SageQuant 回测引擎 — Backtrader 封装
"""

import backtrader as bt
import pandas as pd
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, Type
from loguru import logger

from strategies.base import BaseStrategy


@dataclass
class BacktestResult:
    """回测结果"""
    strategy_name: str
    start_date: str
    end_date: str
    
    # 核心指标
    total_return: float = 0.0
    annual_return: float = 0.0
    sharpe_ratio: float = 0.0
    sortino_ratio: float = 0.0
    max_drawdown: float = 0.0
    calmar_ratio: float = 0.0
    
    # 交易统计
    win_rate: float = 0.0
    profit_factor: float = 0.0
    total_trades: int = 0
    avg_win: float = 0.0
    avg_loss: float = 0.0
    
    # 基准对比
    benchmark_return: float = 0.0
    alpha: float = 0.0
    beta: float = 0.0
    information_ratio: float = 0.0
    
    # 回撤序列
    drawdown_series: Optional[pd.Series] = None
    equity_curve: Optional[pd.Series] = None
    
    def to_dict(self) -> dict:
        return {
            "策略": self.strategy_name,
            "回测区间": f"{self.start_date} → {self.end_date}",
            "累计收益": f"{self.total_return:.2%}",
            "年化收益": f"{self.annual_return:.2%}",
            "夏普比率": f"{self.sharpe_ratio:.2f}",
            "索提诺比率": f"{self.sortino_ratio:.2f}",
            "最大回撤": f"{self.max_drawdown:.2%}",
            "卡玛比率": f"{self.calmar_ratio:.2f}",
            "胜率": f"{self.win_rate:.2%}",
            "盈亏比": f"{self.profit_factor:.2f}",
            "总交易": self.total_trades,
            "基准收益": f"{self.benchmark_return:.2%}",
            "Alpha": f"{self.alpha:.2%}",
            "Beta": f"{self.beta:.2f}",
            "信息比率": f"{self.information_ratio:.2f}",
        }
    
    def print_summary(self):
        """打印回测摘要"""
        for k, v in self.to_dict().items():
            print(f"  {k:12s}: {v}")
    
    def is_valid(self, thresholds: Optional[dict] = None) -> tuple[bool, list[str]]:
        """
        检查回测结果是否通过阈值
        
        Args:
            thresholds: {"min_sharpe": 1.2, "max_drawdown": 0.25, ...}
        
        Returns:
            (passed, failures)
        """
        if thresholds is None:
            thresholds = {
                "min_sharpe": 1.2,
                "max_drawdown": 0.25,
                "min_annual_return": 0.15,
            }
        
        failures = []
        
        if self.sharpe_ratio < thresholds.get("min_sharpe", 1.2):
            failures.append(f"夏普 {self.sharpe_ratio:.2f} < {thresholds['min_sharpe']}")
        if self.max_drawdown > thresholds.get("max_drawdown", 0.25):
            failures.append(f"最大回撤 {self.max_drawdown:.2%} > {thresholds['max_drawdown']:.1%}")
        if self.annual_return < thresholds.get("min_annual_return", 0.15):
            failures.append(f"年化收益 {self.annual_return:.2%} < {thresholds['min_annual_return']:.1%}")
        
        return len(failures) == 0, failures


class BacktestEngine:
    """回测引擎"""
    
    def __init__(self, config: dict):
        self.config = config
        self.initial_cash = config.get("initial_cash", 1_000_000)
        self.commission = config.get("commission", 0.0003)
        self.slippage = config.get("slippage", 0.001)
        self.benchmark = config.get("benchmark", "000300.SH")
    
    def run(
        self,
        strategy_class: Type[BaseStrategy],
        data: dict[str, pd.DataFrame],
        start: str = "2020-01-01",
        end: str = "2025-12-31",
        **strategy_kwargs,
    ) -> BacktestResult:
        """
        运行回测
        
        Args:
            strategy_class: 策略类
            data: {code: OHLCV DataFrame}
            start/end: 回测区间
            **strategy_kwargs: 策略参数
        
        Returns:
            BacktestResult
        """
        cerebro = bt.Cerebro()
        
        # 基础配置
        cerebro.broker.setcash(self.initial_cash)
        cerebro.broker.setcommission(commission=self.commission)
        cerebro.broker.set_slippage_perc(self.slippage)
        
        # 加载数据
        for code, df in data.items():
            feed = bt.feeds.PandasData(
                dataname=df,
                fromdate=pd.Timestamp(start),
                todate=pd.Timestamp(end),
            )
            cerebro.adddata(feed, name=code)
        
        # 添加策略
        cerebro.addstrategy(strategy_class, **strategy_kwargs)
        
        # 添加分析器
        cerebro.addanalyzer(bt.analyzers.SharpeRatio, _name="sharpe", riskfreerate=0.03)
        cerebro.addanalyzer(bt.analyzers.DrawDown, _name="drawdown")
        cerebro.addanalyzer(bt.analyzers.TradeAnalyzer, _name="trades")
        cerebro.addanalyzer(bt.analyzers.Returns, _name="returns")
        cerebro.addanalyzer(bt.analyzers.SQN, _name="sqn")
        
        # 运行
        logger.info(f"回测: {strategy_class.__name__}, {start} → {end}")
        results = cerebro.run()
        strat = results[0]
        
        # 提取结果
        return self._extract_results(
            strategy_class.__name__,
            start,
            end,
            strat,
            cerebro,
        )
    
    def _extract_results(
        self,
        name: str,
        start: str,
        end: str,
        strat,
        cerebro,
    ) -> BacktestResult:
        """提取回测指标"""
        result = BacktestResult(
            strategy_name=name,
            start_date=start,
            end_date=end,
        )
        
        # 收益
        final_value = cerebro.broker.getvalue()
        result.total_return = (final_value / self.initial_cash) - 1
        
        # 年化收益
        days = (pd.Timestamp(end) - pd.Timestamp(start)).days
        if days > 0:
            result.annual_return = (1 + result.total_return) ** (365 / days) - 1
        
        # 夏普
        sharpe = strat.analyzers.sharpe.get_analysis()
        result.sharpe_ratio = sharpe.get("sharperatio", 0) or 0
        
        # 回撤
        dd = strat.analyzers.drawdown.get_analysis()
        result.max_drawdown = dd.get("max", {}).get("drawdown", 0) / 100
        
        # 卡玛比率
        if result.max_drawdown > 0:
            result.calmar_ratio = result.annual_return / result.max_drawdown
        
        # 交易统计
        trades = strat.analyzers.trades.get_analysis()
        result.total_trades = trades.get("total", {}).get("total", 0) or 0
        won = trades.get("won", {}).get("total", 0) or 0
        lost = trades.get("lost", {}).get("total", 0) or 0
        if won + lost > 0:
            result.win_rate = won / (won + lost)
        
        # 盈亏比
        avg_win = trades.get("won", {}).get("pnl", {}).get("average", 0) or 0
        avg_loss = abs(trades.get("lost", {}).get("pnl", {}).get("average", 0) or 0)
        result.avg_win = avg_win
        result.avg_loss = avg_loss
        if avg_loss > 0:
            result.profit_factor = (won * avg_win) / (lost * avg_loss) if lost > 0 else float("inf")
        
        # SQN (System Quality Number)
        sqn = strat.analyzers.sqn.get_analysis()
        result.sortino_ratio = sqn.get("sqn", 0) or 0
        
        return result
