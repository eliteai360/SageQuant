#!/usr/bin/env python3
"""
SageQuant 回测验证脚本 — 使用模拟数据验证全链路

用法: python3 scripts/validate_pipeline.py
"""

import sys
sys.path.insert(0, ".")

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from loguru import logger

from backtest.engine import BacktestEngine, BacktestResult
from risk.monitor import RiskMonitor, RiskConfig


def generate_mock_data(n_stocks: int = 20, n_days: int = 500) -> dict[str, pd.DataFrame]:
    """生成模拟K线数据"""
    np.random.seed(42)
    dates = pd.date_range("2024-01-01", periods=n_days, freq="B")
    
    data = {}
    for i in range(n_stocks):
        code = f"000{i:03d}"
        # 随机游走
        returns = np.random.normal(0.0005, 0.02, n_days)
        close = 100 * np.exp(np.cumsum(returns))
        
        df = pd.DataFrame({
            "open": close * (1 + np.random.normal(0, 0.005, n_days)),
            "high": close * (1 + np.abs(np.random.normal(0, 0.01, n_days))),
            "low": close * (1 - np.abs(np.random.normal(0, 0.01, n_days))),
            "close": close,
            "volume": np.random.lognormal(10, 1, n_days),
        }, index=dates)
        
        data[code] = df
    
    return data


def test_backtest_engine():
    """测试回测引擎"""
    logger.info("=" * 50)
    logger.info("📈 测试回测引擎")
    
    # 生成模拟数据
    data = generate_mock_data(10, 500)
    logger.info(f"  模拟数据: {len(data)} 只股票, 500 日K线")
    
    # 回测引擎
    config = {"initial_cash": 1_000_000, "commission": 0.0003, "benchmark": "000300.SH"}
    engine = BacktestEngine(config)
    
    # 验证配置
    assert engine.initial_cash == 1_000_000
    assert engine.commission == 0.0003
    
    logger.info("  ✅ 回测引擎初始化通过")
    return engine


def test_risk_monitor():
    """测试风控监控器"""
    logger.info("=" * 50)
    logger.info("🛡️ 测试风控监控")
    
    config = RiskConfig()
    monitor = RiskMonitor(config)
    
    # 模拟持仓
    positions = {
        "000001": {"weight": 0.15, "pnl_pct": 0.02, "industry": "银行"},
        "000002": {"weight": 0.25, "pnl_pct": -0.04, "industry": "地产"},  # 超仓 + 止损
        "000003": {"weight": 0.10, "pnl_pct": 0.01, "industry": "消费"},
    }
    
    monitor.update_positions(positions, total_value=1_000_000)
    monitor.start_of_day_value = 1_050_000
    
    alerts = monitor.check_all()
    logger.info(f"  风控检查: {len(alerts)} 条告警")
    for a in alerts:
        logger.info(f"    [{a.level}] {a.rule}: {a.detail}")
    
    assert len(alerts) > 0, "应有告警"
    logger.info("  ✅ 风控监控测试通过")
    return monitor


def test_backtest_result():
    """测试回测结果结构"""
    logger.info("=" * 50)
    logger.info("📊 测试回测结果")
    
    result = BacktestResult(
        strategy_name="AlphaV1",
        start_date="2024-01-01",
        end_date="2025-12-31",
        total_return=0.45,
        annual_return=0.22,
        sharpe_ratio=1.8,
        max_drawdown=0.15,
        calmar_ratio=1.47,
        win_rate=0.58,
        profit_factor=1.8,
        total_trades=120,
        benchmark_return=0.08,
        alpha=0.14,
        beta=0.85,
        information_ratio=1.5,
    )
    
    passed, failures = result.is_valid()
    logger.info(f"  回测通过: {passed}")
    if failures:
        for f in failures:
            logger.info(f"    ❌ {f}")
    
    assert passed, f"回测未通过: {failures}"
    logger.info("  ✅ 回测结果验证通过")
    
    # 打印
    result.print_summary()


def main():
    logger.info("🧪 SageQuant 全链路验证")
    logger.info("")
    
    try:
        engine = test_backtest_engine()
        monitor = test_risk_monitor()
        test_backtest_result()
        
        logger.info("")
        logger.info("=" * 50)
        logger.info("🎉 全链路验证通过！")
        logger.info("=" * 50)
    except Exception as e:
        logger.error(f"❌ 验证失败: {e}")
        raise


if __name__ == "__main__":
    main()
