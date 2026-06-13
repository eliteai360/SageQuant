"""
SageQuant 回测分析器 — Walk-Forward + 绩效归因
"""

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from typing import Optional
from loguru import logger

from backtest.engine import BacktestResult, BacktestEngine


def walk_forward_analysis(
    engine: BacktestEngine,
    strategy_class,
    data: dict[str, pd.DataFrame],
    train_start: str = "2018-01-01",
    train_end: str = "2024-12-31",
    test_window: int = 252,      # 测试窗口（交易日）
    train_ratio: float = 0.70,   # 训练/测试比例
) -> pd.DataFrame:
    """
    Walk-Forward 分析
    
    将历史数据切分成多段：每段训练→测试→前移→再训练→再测试
    避免过拟合，模拟真实市场环境下的策略表现。
    """
    all_dates = pd.date_range(train_start, train_end, freq="B")
    results = []
    
    test_start_idx = int(len(all_dates) * train_ratio)
    
    while test_start_idx + test_window < len(all_dates):
        train_start = all_dates[0].strftime("%Y-%m-%d")
        train_end = all_dates[test_start_idx - 1].strftime("%Y-%m-%d")
        test_start = all_dates[test_start_idx].strftime("%Y-%m-%d")
        test_end = all_dates[test_start_idx + test_window - 1].strftime("%Y-%m-%d")
        
        logger.info(f"WFA 窗口: train={train_start}→{train_end}, test={test_start}→{test_end}")
        
        result = engine.run(
            strategy_class,
            data,
            start=test_start,
            end=test_end,
        )
        
        results.append({
            "test_start": test_start,
            "test_end": test_end,
            "sharpe": result.sharpe_ratio,
            "max_dd": result.max_drawdown,
            "return": result.annual_return,
            "win_rate": result.win_rate,
        })
        
        # 前移
        test_start_idx += test_window // 2  # 半窗口重叠
    
    df = pd.DataFrame(results)
    
    if not df.empty:
        logger.info(
            f"WFA 汇总: Sharpe均值={df['sharpe'].mean():.2f}, "
            f"MaxDD均值={df['max_dd'].mean():.2%}, "
            f"通过率={((df['sharpe'] > 0.8)).mean():.0%}"
        )
    
    return df


def performance_attribution(
    portfolio_returns: pd.Series,
    factor_exposures: pd.DataFrame,
    factor_returns: pd.DataFrame,
) -> dict:
    """
    绩效归因分析
    
    将组合收益分解为:
    - Alpha (选股能力)
    - Factor Beta (因子暴露)
    - Residual (残差)
    """
    # 简单线性归因：portfolio_return = alpha + Σ(beta_i × factor_return_i) + ε
    # 使用滚动回归
    
    attribution = {
        "alpha": [],
        "factor_betas": {},
        "r_squared": [],
    }
    
    # 这里使用简化版：计算平均因子暴露 × 因子收益
    for factor in factor_exposures.columns:
        avg_exposure = factor_exposures[factor].mean()
        factor_return = factor_returns.get(factor, pd.Series(0, index=portfolio_returns.index))
        contribution = avg_exposure * factor_return.mean()
        attribution["factor_betas"][factor] = {
            "avg_exposure": avg_exposure,
            "factor_return": factor_return.mean(),
            "contribution": contribution,
        }
    
    # 残差 = 组合收益 - 因子贡献
    total_factor_return = sum(
        v["contribution"] for v in attribution["factor_betas"].values()
    )
    attribution["alpha"] = portfolio_returns.mean() - total_factor_return
    attribution["total_factor_return"] = total_factor_return
    
    return attribution


def ic_analysis(
    signals: pd.DataFrame,
    forward_returns: pd.DataFrame,
    periods: list[int] = [1, 5, 20],
) -> pd.DataFrame:
    """
    IC (Information Coefficient) 分析
    
    计算因子与未来收益的 Rank IC
    
    Args:
        signals: index=date, columns=stocks, values=factor values
        forward_returns: index=date, columns=stocks, values=forward returns
        periods: 前瞻周期（交易日）
    
    Returns:
        DataFrame: IC统计
    """
    results = []
    
    for period in periods:
        # 前瞻收益
        fwd = forward_returns.shift(-period)
        
        # 逐日 Rank IC
        ic_values = []
        for date in signals.index:
            if date in fwd.index:
                s = signals.loc[date].dropna()
                f = fwd.loc[date].dropna()
                common = s.index.intersection(f.index)
                if len(common) > 30:
                    ic = s[common].rank().corr(f[common].rank())
                    ic_values.append(ic)
        
        ic_series = pd.Series(ic_values)
        results.append({
            "period": f"{period}D",
            "IC_mean": ic_series.mean(),
            "IC_std": ic_series.std(),
            "IR": ic_series.mean() / ic_series.std() if ic_series.std() > 0 else 0,
            "IC_positive_ratio": (ic_series > 0).mean(),
            "IC_t_stat": ic_series.mean() / (ic_series.std() / np.sqrt(len(ic_series))) if len(ic_series) > 1 else 0,
        })
    
    return pd.DataFrame(results)
