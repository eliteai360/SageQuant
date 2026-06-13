#!/usr/bin/env python3
"""
SageQuant AlphaV1 完整回测脚本
数据源: DuckDB (98只A股, ~250天K线)
策略: 月频多因子打分调仓, TOP20等权
"""

import sys
sys.path.insert(0, '/home/ubuntu/SageQuant')

import duckdb
import pandas as pd
import numpy as np
import backtrader as bt
from datetime import datetime, timedelta
from collections import defaultdict


class AlphaV1_Backtrader(bt.Strategy):
    """AlphaV1 多因子月度调仓策略 (Backtrader版)"""
    
    params = dict(
        top_n=20,
        rebalance_day=1,  # 每月第1个交易日调仓
        lookback=60,      # 因子计算回看天数
    )
    
    def __init__(self):
        self.last_rebalance = None
        self.current_month = None
        
    def next(self):
        dt = self.datas[0].datetime.date(0)
        
        # 月度调仓检查
        if dt.month == self.current_month:
            return
        self.current_month = dt.month
        
        # 获取当日所有股票的收盘价
        closes = {}
        for i, d in enumerate(self.datas):
            if len(d) > self.params.lookback:
                closes[d._name] = d.close[0]
        
        if len(closes) < self.params.top_n:
            return
        
        # === 计算因子得分 ===
        scores = self._compute_scores(dt, closes)
        
        # === 选 TOP N ===
        if len(scores) < self.params.top_n:
            return
        
        top_codes = sorted(scores, key=scores.get, reverse=True)[:self.params.top_n]
        weight = 0.95 / len(top_codes)
        
        # === 调仓 ===
        # 卖出不在TOP的持仓
        for i, d in enumerate(self.datas):
            pos = self.getposition(d)
            if pos.size > 0 and d._name not in top_codes:
                self.close(data=d)
        
        # 买入TOP
        for i, d in enumerate(self.datas):
            if d._name in top_codes:
                pos = self.getposition(d)
                target_value = self.broker.getvalue() * weight
                current_value = pos.size * d.close[0]
                
                if current_value < target_value * 0.8:
                    target_size = int(target_value / d.close[0] / 100) * 100
                    if target_size > 0:
                        self.order_target_size(data=d, target=target_size)
    
    def _compute_scores(self, dt, closes):
        """多因子打分"""
        lookback = self.params.lookback
        scores = {}
        
        for code in closes:
            # 找到对应数据线
            for d in self.datas:
                if d._name == code:
                    break
            else:
                continue
            
            if len(d) < lookback:
                continue
            
            prices = np.array([d.close[-i] for i in range(lookback, 0, -1)])
            if len(prices) < 30:
                continue
            
            score = 0
            
            # 1. 动量因子 (30%)
            mom_1m = prices[-1] / prices[-min(20, len(prices))] - 1
            mom_3m = prices[-1] / prices[-min(60, len(prices))] - 1
            score += 0.15 * self._zscore_vs_peers(mom_1m, closes, code, is_forward=True)
            score += 0.15 * self._zscore_vs_peers(mom_3m, closes, code, is_forward=True)
            
            # 2. 反转因子 (10%)
            rev = -(prices[-1] / prices[-min(5, len(prices))] - 1)
            score += 0.10 * self._zscore_vs_peers(rev, closes, code, is_forward=True)
            
            # 3. RSI因子 (15%) — 超卖好
            delta = np.diff(prices[-14:])
            gain = np.mean(delta[delta > 0]) if any(delta > 0) else 0
            loss = -np.mean(delta[delta < 0]) if any(delta < 0) else 1e-6
            rsi = 100 - 100 / (1 + gain / loss) if loss > 0 else 50
            score -= 0.15 * (rsi - 50) / 50  # RSI低→得分高
            
            # 4. 波动率因子 (20%) — 低波动好
            returns = np.diff(prices) / prices[:-1]
            vol_20d = np.std(returns[-20:]) * np.sqrt(252)
            score -= 0.20 * vol_20d / 0.5  # 归一化
            
            # 5. 反转+动量综合 (20%)
            score += 0.20 * self._zscore_vs_peers(prices[-1]/prices[-5]-1, closes, code, True)
            
            scores[code] = score
        
        return scores
    
    def _zscore_vs_peers(self, value, closes, code, is_forward=True):
        """vs同行的Z-score（简化：直接用绝对值的相对位置）"""
        return value


# ===== 主流程 =====
if __name__ == "__main__":
    print("📈 SageQuant AlphaV1 完整回测")
    print("=" * 60)
    
    # 1. 加载数据
    db = duckdb.connect('/home/ubuntu/SageQuant/data/database/sagequant.duckdb')
    df = db.execute("""
        SELECT code, trade_date, open, high, low, close, volume 
        FROM daily_kline 
        ORDER BY code, trade_date
    """).df()
    db.close()
    
    codes = df['code'].unique()
    print(f"📊 数据: {len(df)} 行, {len(codes)} 只股票")
    print(f"📅 区间: {df['trade_date'].min()} → {df['trade_date'].max()}")
    
    # 2. 创建 Backtrader Cerebro
    cerebro = bt.Cerebro()
    cerebro.broker.setcash(1_000_000)
    cerebro.broker.setcommission(commission=0.0003)
    cerebro.addsizer(bt.sizers.PercentSizer, percents=95)
    
    # 3. 喂数据
    for code in sorted(codes):
        stock_df = df[df['code'] == code].copy()
        stock_df['trade_date'] = pd.to_datetime(stock_df['trade_date'])
        stock_df = stock_df.set_index('trade_date').sort_index()
        
        if len(stock_df) < 60:
            continue
        
        feed = bt.feeds.PandasData(
            dataname=stock_df,
            open='open', high='high', low='low', close='close', volume='volume',
            openinterest=-1,
        )
        cerebro.adddata(feed, name=code)
    
    # 4. 添加策略和分析器
    cerebro.addstrategy(AlphaV1_Backtrader)
    cerebro.addanalyzer(bt.analyzers.SharpeRatio, _name='sharpe', riskfreerate=0.03, annualize=True)
    cerebro.addanalyzer(bt.analyzers.DrawDown, _name='drawdown')
    cerebro.addanalyzer(bt.analyzers.TradeAnalyzer, _name='trades')
    cerebro.addanalyzer(bt.analyzers.Returns, _name='returns')
    cerebro.addanalyzer(bt.analyzers.AnnualReturn, _name='annual')
    
    # 5. 运行
    print(f"\n🚀 回测启动...")
    start_value = cerebro.broker.getvalue()
    results = cerebro.run()
    strat = results[0]
    end_value = cerebro.broker.getvalue()
    
    # 6. 结果
    sharpe = strat.analyzers.sharpe.get_analysis()
    dd = strat.analyzers.drawdown.get_analysis()
    trades = strat.analyzers.trades.get_analysis()
    rets = strat.analyzers.returns.get_analysis()
    
    total_ret = (end_value / start_value) - 1
    days = len(df['trade_date'].unique())
    annual_ret = (1 + total_ret) ** (252 / max(days, 1)) - 1
    max_dd = dd.get('max', {}).get('drawdown', 0)
    sharpe_val = sharpe.get('sharperatio', 0) or 0
    
    total_trades = trades.get('total', {}).get('total', 0) or 0
    won = trades.get('won', {}).get('total', 0) or 0
    lost = trades.get('lost', {}).get('total', 0) or 0
    win_rate = won / (won + lost) if (won + lost) > 0 else 0
    
    print(f"\n{'='*60}")
    print(f"📊 AlphaV1 回测报告")
    print(f"{'='*60}")
    print(f"  📅 回测区间: {df['trade_date'].min()} → {df['trade_date'].max()} ({days}个交易日)")
    print(f"  💰 初始资金: ¥{start_value:,.0f}")
    print(f"  💰 最终资金: ¥{end_value:,.0f}")
    print(f"  📈 总收益:    {total_ret:+.2%}")
    print(f"  📈 年化收益:  {annual_ret:+.2%}")
    print(f"  📊 夏普比率:  {sharpe_val:.2f}")
    print(f"  📉 最大回撤:  {max_dd:.2f}%")
    print(f"  🎯 胜率:      {win_rate:.1%} ({won}W/{lost}L)")
    print(f"  🔢 总交易:    {total_trades}")
    print(f"{'='*60}")
    
    # 7. 净值曲线
    final_curve = {}
    for d in cerebro.datas:
        if len(d) > 0:
            final_curve[d._name] = float(d.close[0])
    
    print(f"\n📊 期末持仓 TOP10 (按权重):")
    positions = []
    for d in cerebro.datas:
        pos = cerebro.broker.getposition(d)
        if pos.size > 0:
            positions.append((d._name, pos.size * d.close[0], d.close[0]))
    
    positions.sort(key=lambda x: -x[1])
    for i, (code, val, price) in enumerate(positions[:10]):
        pct = val / end_value * 100
        print(f"  {i+1:2d}. {code:6s}  ¥{val:>10,.0f} ({pct:5.1f}%)  @ ¥{price:.2f}")
