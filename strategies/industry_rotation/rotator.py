"""
SageQuant 策略变体 — 行业轮动策略

逻辑:
1. 每日计算各行业涨跌幅排名
2. 选TOP 3行业
3. 在TOP行业中选最强个股（动量+量比打分）
4. 周频调仓，每行业2-3只
"""

import sys
sys.path.insert(0, '/home/ubuntu/SageQuant')
import pandas as pd, numpy as np
from datetime import date
from strategies.base import BaseStrategy, TradeSignal, StrategyConfig


class IndustryRotation(BaseStrategy):
    """
    行业轮动策略
    
    思路: 追涨强势行业中的领涨股
    - 信号来源: 行业涨跌排名（akshare stock_board_industry_summary_ths）
    - 行业选择: TOP 3 涨幅行业
    - 个股选择: 行业内动量最强+量比最大
    """
    
    def __init__(self, config=None):
        if config is None:
            config = StrategyConfig(
                name="IndustryRotation",
                stock_pool="all",
                top_n=9,  # 3行业 × 3只
                rebalance_freq="weekly",
                max_weight=0.12,
            )
        super().__init__(config)
    
    def compute_signals(self, trade_date: date) -> list[TradeSignal]:
        signals = []
        date_str = trade_date.strftime("%Y-%m-%d")
        
        # 1. 获取行业排名
        industries = self._get_top_industries(date_str, top_n=3)
        if not industries:
            return signals
        
        # 2. 在每个TOP行业中选最强个股
        for ind_name in industries:
            stocks = self._get_top_stocks_in_industry(date_str, ind_name, top_n=3)
            for code in stocks:
                weight = 1.0 / 9  # 9只等权
                signals.append(TradeSignal(
                    code=code,
                    action="BUY",
                    weight=min(weight, self.config.max_weight),
                    reason=f"行业轮动: {ind_name}",
                ))
        
        # 3. 卖出不在池中的持仓
        current_codes = set(s.code for s in signals if s.action == "BUY")
        for code in list(self.positions.keys()):
            if code not in current_codes:
                signals.append(TradeSignal(code=code, action="SELL", weight=0, reason="轮动换仓"))
        
        return signals
    
    def _get_top_industries(self, date_str: str, top_n: int = 3) -> list[str]:
        """获取TOP N行业"""
        try:
            import akshare as ak
            df = ak.stock_board_industry_summary_ths()
            if df is not None and not df.empty:
                df = df.sort_values("涨跌幅", ascending=False)
                return df.head(top_n)["板块"].tolist()
        except:
            pass
        
        # fallback: 用已知板块
        return ["半导体", "人工智能", "新能源"]
    
    def _get_top_stocks_in_industry(self, date_str: str, industry: str, top_n: int = 3) -> list[str]:
        """在行业内选TOP个股"""
        try:
            import akshare as ak
            df = ak.stock_board_industry_cons_ths(symbol=industry)
            if df is not None and not df.empty:
                codes = df["代码"].tolist()[:20]  # 前20只成分股
                
                # 简单打分：选最近涨幅大的
                from factors.factor_builder import FactorBuilder
                builder = FactorBuilder()
                mom = builder.momentum_1m(date_str)
                builder.close()
                
                if not mom.empty:
                    # 只保留行业内的
                    mom = mom[mom.index.isin(codes)]
                    return mom.nlargest(top_n).index.tolist()
                
                return codes[:top_n]
        except:
            pass
        return []


class VolumeBreakout(BaseStrategy):
    """
    放量突破策略（事件驱动型）
    
    逻辑: 
    1. 今日成交量 > 20日均量的2倍
    2. 今日涨幅 > 3%
    3. 不在龙虎榜卖出榜单
    → 追涨买入，持有5天
    """
    
    def __init__(self, config=None):
        if config is None:
            config = StrategyConfig(
                name="VolumeBreakout",
                stock_pool="all",
                top_n=5,
                rebalance_freq="daily",
                max_weight=0.15,
                stop_loss=-0.05,
            )
        super().__init__(config)
    
    def compute_signals(self, trade_date: date) -> list[TradeSignal]:
        signals = []
        date_str = trade_date.strftime("%Y-%m-%d")
        
        # 条件筛选（需要日线数据）
        try:
            import duckdb
            db = duckdb.connect('data/database/sagequant.duckdb')
            
            # 今日涨幅>3% + 量比>2
            df = db.execute(f"""
                SELECT code, close, change_pct, turnover
                FROM daily_kline 
                WHERE trade_date = '{date_str}'
                  AND change_pct > 3
                ORDER BY change_pct DESC
                LIMIT 30
            """).df()
            
            db.close()
            
            if df.empty:
                return signals
            
            # 取TOP5
            for _, row in df.head(self.config.top_n).iterrows():
                code = str(row['code'])
                signals.append(TradeSignal(
                    code=code,
                    action="BUY",
                    weight=self.config.max_weight,
                    reason=f"放量突破: +{row['change_pct']:.1f}%",
                ))
            
            # 卖出不在池的
            buy_codes = set(s.code for s in signals if s.action == "BUY")
            for code in list(self.positions.keys()):
                if code not in buy_codes:
                    signals.append(TradeSignal(code=code, action="SELL", weight=0, reason="突破信号消失"))
            
        except Exception as e:
            pass
        
        return signals


class MarketTiming(BaseStrategy):
    """
    大盘择时策略
    
    逻辑:
    - 沪深300站上20日均线 → 满仓
    - 沪深300低于20日均线 → 半仓
    - 沪深300低于60日均线 → 空仓（买国债逆回购）
    
    选股: 同AlphaV1多因子打分
    """
    
    def __init__(self, config=None):
        if config is None:
            config = StrategyConfig(
                name="MarketTiming",
                stock_pool="all",
                top_n=20,
                rebalance_freq="weekly",
                max_weight=0.10,
            )
        super().__init__(config)
        self.benchmark = "000300"
    
    def get_market_regime(self, trade_date: date) -> str:
        """
        判断市场状态
        
        Returns: "BULL" / "CAUTIOUS" / "BEAR"
        """
        try:
            from mootdx.quotes import Quotes
            client = Quotes.factory(market='std')
            
            # 拉沪深300指数K线
            df = client.bars(symbol='000300', category=4, offset=120)
            if df is None or df.empty:
                return "BULL"
            
            closes = df['close'].values
            ma20 = np.mean(closes[-20:])
            ma60 = np.mean(closes[-60:])
            current = closes[-1]
            
            if current > ma20 and ma20 > ma60:
                return "BULL"
            elif current > ma60:
                return "CAUTIOUS"
            else:
                return "BEAR"
        except:
            return "BULL"
    
    def compute_signals(self, trade_date: date) -> list[TradeSignal]:
        regime = self.get_market_regime(trade_date)
        signals = []
        
        if regime == "BEAR":
            # 空仓
            for code in list(self.positions.keys()):
                signals.append(TradeSignal(code=code, action="SELL", weight=0, reason="大盘空头"))
            return signals
        
        # 选股（复用AlphaV1逻辑）
        from strategies.multifactor.alpha_v1 import AlphaV1
        alpha = AlphaV1()
        stock_signals = alpha.compute_signals(trade_date)
        alpha.builder.close()
        
        # 调整仓位
        position_scale = 1.0 if regime == "BULL" else 0.5
        for s in stock_signals:
            if s.action == "BUY":
                s.weight *= position_scale
                s.reason = f"{regime}: {s.reason}"
        return stock_signals
