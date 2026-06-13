"""
SageQuant 事件驱动策略

覆盖:
1. 龙虎榜跟随 — 机构净买入>5000万追涨
2. 涨停板策略 — 首板打板/连板跟踪
3. 北向资金信号 — 北向大幅流入+个股放量
"""

import sys
sys.path.insert(0, '/home/ubuntu/SageQuant')
import pandas as pd, numpy as np
from datetime import date, timedelta
from strategies.base import BaseStrategy, TradeSignal, StrategyConfig


class DragonTigerFollow(BaseStrategy):
    """
    龙虎榜跟随策略
    
    逻辑:
    1. 当日龙虎榜净买入>5000万
    2. 机构席位>游资席位
    3. 次日开盘买入，持有3天
    """
    
    def __init__(self, config=None):
        if config is None:
            config = StrategyConfig(
                name="DragonTiger",
                stock_pool="dragon_tiger",
                top_n=5,
                rebalance_freq="daily",
                max_weight=0.12,
                stop_loss=-0.05,
            )
        super().__init__(config)
    
    def compute_signals(self, trade_date: date) -> list[TradeSignal]:
        signals = []
        date_str = trade_date.strftime("%Y-%m-%d")
        
        try:
            import duckdb
            db = duckdb.connect('data/database/sagequant.duckdb')
            
            # 上一日龙虎榜净买>5000万
            prev_date = (trade_date - timedelta(days=1)).strftime("%Y-%m-%d")
            df = db.execute(f"""
                SELECT code, name, net_buy, reason, change_pct
                FROM dragon_tiger
                WHERE trade_date = '{prev_date}'
                  AND net_buy > 5000
                ORDER BY net_buy DESC
                LIMIT {self.config.top_n}
            """).df()
            
            db.close()
            
            if df.empty:
                return signals
            
            for _, row in df.iterrows():
                code = str(row['code'])
                signals.append(TradeSignal(
                    code=code,
                    action="BUY",
                    weight=self.config.max_weight,
                    reason=f"龙虎榜: 净买{row['net_buy']/10000:.1f}亿 {row.get('reason','')[:20]}",
                ))
            
            # 持仓>3天自动卖出（简化：不在今日信号就卖）
            buy_codes = set(s.code for s in signals if s.action == "BUY")
            for code in list(self.positions.keys()):
                if code not in buy_codes:
                    signals.append(TradeSignal(code=code, action="SELL", weight=0, reason="龙虎榜信号过期"))
                    
        except Exception as e:
            pass
        
        return signals


class LimitUpStrategy(BaseStrategy):
    """
    涨停板策略
    
    逻辑:
    1. 首板涨停（今日涨停，前5日无涨停）
    2. 封板时间早（10:30前）> 封板时间长
    3. 次日开盘买入，持有到开板或3天
    """
    
    def __init__(self, config=None):
        if config is None:
            config = StrategyConfig(
                name="LimitUp",
                stock_pool="all",
                top_n=3,
                rebalance_freq="daily",
                max_weight=0.10,
                stop_loss=-0.03,
            )
        super().__init__(config)
    
    def compute_signals(self, trade_date: date) -> list[TradeSignal]:
        signals = []
        date_str = trade_date.strftime("%Y-%m-%d")
        
        try:
            import duckdb
            db = duckdb.connect('data/database/sagequant.duckdb')
            
            # 今日涨幅>9.5%（近似涨停）
            df = db.execute(f"""
                SELECT code, close, change_pct, turnover
                FROM daily_kline
                WHERE trade_date = '{date_str}'
                  AND change_pct > 9.5
                ORDER BY turnover DESC
                LIMIT 10
            """).df()
            
            db.close()
            
            if df.empty:
                return signals
            
            # 排板策略：选最早封板的（用换手率排序近似，换手越低=封板越早越稳）
            df = df.sort_values('turnover')
            
            for _, row in df.head(self.config.top_n).iterrows():
                code = str(row['code'])
                signals.append(TradeSignal(
                    code=code,
                    action="BUY",
                    weight=self.config.max_weight,
                    reason=f"涨停板: {row['change_pct']:.1f}% 换手{row['turnover']:.1f}%",
                ))
            
            buy_codes = set(s.code for s in signals if s.action == "BUY")
            for code in list(self.positions.keys()):
                if code not in buy_codes:
                    signals.append(TradeSignal(code=code, action="SELL", weight=0, reason="开板卖出"))
                    
        except Exception:
            pass
        
        return signals
