"""
SageQuant Alpha V1 — 首条多因子选股策略

因子: PE_fwd (估值) + momentum_3m (动量) + north_flow_5d (资金流)
股票池: 同花顺当日强势股
调仓: 月度
持仓: TOP 20
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import pandas as pd
import numpy as np
from datetime import date, timedelta
from loguru import logger

from strategies.base import BaseStrategy, TradeSignal, StrategyConfig
from factors.factor_builder import FactorBuilder


class AlphaV1(BaseStrategy):
    """
    Alpha V1: 估值 + 动量 + 资金流 三因子等权打分
    
    逻辑:
    1. 在强势股池中筛选（同花顺热点）
    2. PE_fwd 越低越好（取负分）
    3. 3月动量越高越好
    4. 北向5日流入越多越好
    5. 等权打分，选 TOP 20
    """
    
    def __init__(self, config: StrategyConfig = None):
        if config is None:
            config = StrategyConfig(
                name="AlphaV1",
                stock_pool="ths_hot",
                top_n=20,
                rebalance_freq="monthly",
                max_weight=0.10,
                stop_loss=-0.03,
            )
        super().__init__(config)
        self.builder = FactorBuilder()
        
        self.factor_weights = {
            "pe_fwd": 0.35,         # 估值 35%
            "momentum_3m": 0.35,    # 动量 35%
            "north_flow_5d": 0.15,  # 北向 15%
            "dragon_net_buy": 0.10, # 龙虎榜 10%
            "large_order_ratio": 0.05,  # 大单 5%
        }
    
    def compute_signals(self, trade_date: date) -> list[TradeSignal]:
        """生成交易信号"""
        date_str = trade_date.strftime("%Y-%m-%d")
        logger.info(f"AlphaV1 计算信号: {date_str}")
        
        # 1. 获取活跃股票池（同花顺热点）
        try:
            hot_codes = self._get_hot_universe(date_str)
            if not hot_codes:
                logger.warning("无活跃股票")
                return []
        except Exception as e:
            logger.error(f"获取股票池失败: {e}")
            return []
        
        # 2. 计算因子
        factor_names = list(self.factor_weights.keys())
        try:
            factor_df = self.builder.compute_subset(date_str, factor_names)
        except Exception as e:
            logger.error(f"因子计算失败: {e}")
            return []
        
        if factor_df.empty:
            logger.warning("因子数据为空")
            return []
        
        # 只保留活跃股票
        factor_df = factor_df[factor_df.index.isin(hot_codes)]
        
        if len(factor_df) < self.config.top_n:
            logger.warning(f"因子覆盖不足: {len(factor_df)} < {self.config.top_n}")
        
        # 3. 多因子打分
        scores = self.score_stocks(
            {name: factor_df[name] for name in factor_names if name in factor_df.columns},
            weights=self.factor_weights,
        )
        
        # 4. 选 TOP N
        top_codes = scores.nlargest(self.config.top_n).index.tolist()
        
        # 5. 权重分配（等权）
        weight_per_stock = min(1.0 / len(top_codes), self.config.max_weight)
        
        # 6. 生成信号
        signals = []
        
        # 卖出不在TOP N的持仓
        for code in list(self.positions.keys()):
            if code not in top_codes:
                signals.append(TradeSignal(
                    code=code,
                    action="SELL",
                    weight=0,
                    reason="移出TOP20",
                ))
        
        # 买入TOP N
        for code in top_codes:
            if code not in self.positions or self.positions[code] < weight_per_stock * 0.8:
                signals.append(TradeSignal(
                    code=code,
                    action="BUY",
                    weight=weight_per_stock,
                    reason=f"AlphaV1 TOP{top_codes.index(code)+1}",
                ))
        
        logger.info(f"AlphaV1 信号: BUY={sum(1 for s in signals if s.action=='BUY')}, SELL={sum(1 for s in signals if s.action=='SELL')}")
        return signals
    
    def _get_hot_universe(self, date_str: str) -> list[str]:
        """获取活跃股票池"""
        try:
            df = self.builder.db.execute(f"""
                SELECT DISTINCT code FROM ths_hot_stocks 
                WHERE trade_date = '{date_str}'
            """).df()
            if not df.empty:
                return df["code"].tolist()
        except Exception:
            pass
        
        # fallback: 从K线获取
        try:
            df = self.builder.db.execute(f"""
                SELECT DISTINCT code FROM daily_kline 
                WHERE trade_date = '{date_str}'
            """).df()
            return df["code"].tolist() if not df.empty else []
        except Exception:
            return []


# ===== 快速测试 =====
if __name__ == "__main__":
    config = StrategyConfig(
        name="AlphaV1",
        stock_pool="ths_hot",
        top_n=10,
    )
    strategy = AlphaV1(config)
    
    # 生成今日信号
    today = date.today()
    signals = strategy.compute_signals(today)
    
    print(f"\n🎯 Alpha V1 信号 ({today}):")
    for s in signals:
        print(f"  {s.action:4s} {s.code:8s} @ {s.weight:.1%} | {s.reason}")
    
    strategy.builder.close()
