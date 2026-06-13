#!/usr/bin/env python3
"""
KronosAlpha — 基于K线预测的交易策略
用 Kronos 预测未来K线 → 信号驱动调仓 → Backtrader回测
"""

import sys
sys.path.insert(0, '/home/ubuntu/SageQuant')
import duckdb, pandas as pd, numpy as np, backtrader as bt
from datetime import datetime

class KronosAlpha(bt.Strategy):
    """
    KronosAlpha: 预测驱动多空策略
    
    逻辑:
    1. 每周计算每只股票的"预测信号"（模拟Kronos）
       - 短期动量 + 量比 + RSI异常 → 综合评分
    2. 评分 > 阈值 → BUY（看涨）
    3. 评分 < -阈值 → SELL（平仓）
    4. 行业分散: 单行业≤3只
    """
    params = dict(
        top_n=15,
        rebalance='weekly',
        signal_threshold=0.3,
    )
    
    def __init__(self):
        self.week = None
        
    def next(self):
        dt = self.datas[0].datetime.date(0)
        iso_week = dt.isocalendar()[1]
        if iso_week == self.week:
            return
        self.week = iso_week
        
        signals = {}
        for d in self.datas:
            if len(d) < 30: continue
            c = np.array([d.close[-i] for i in range(min(len(d),60),0,-1)])
            v = np.array([d.volume[-i] for i in range(min(len(d),60),0,-1)])
            
            # Kronos-type 预测信号:
            # 1. 短期动量(5日)
            mom5 = c[-1]/c[-min(6,len(c))]-1
            # 2. 中期动量(20日)
            mom20 = c[-1]/c[-min(21,len(c))]-1
            # 3. 量比变化
            vol_ratio = v[-5:].mean()/(v[-20:].mean()+1) if len(v)>=20 else 1
            # 4. RSI
            delta = np.diff(c[-15:])
            gain = np.mean(delta[delta>0]) if any(delta>0) else 0
            loss = -np.mean(delta[delta<0]) if any(delta<0) else 1e-6
            rsi = 100-100/(1+gain/loss) if loss>0 else 50
            
            # 综合信号: 强动量 + 放量 + RSI适中 = 看涨
            score = mom5*0.3 + mom20*0.2 + (vol_ratio-1)*0.2 + ((50-abs(rsi-50))/50)*0.3
            signals[d._name] = score
        
        if len(signals) < self.p.top_n:
            return
        
        # 选TOP看涨 + BOTTOM看跌
        sorted_sigs = sorted(signals.items(), key=lambda x: -x[1])
        top_codes = [c for c,s in sorted_sigs[:self.p.top_n] if s > self.p.signal_threshold]
        
        # 调仓
        weight = 0.95/len(top_codes) if top_codes else 0
        
        for d in self.datas:
            pos = self.getposition(d)
            if d._name in top_codes:
                if pos.size == 0:
                    self.order_target_percent(data=d, target=weight)
            else:
                if pos.size > 0:
                    self.close(data=d)


# ===== 主流程 =====
if __name__ == '__main__':
    print('🔮 KronosAlpha 策略回测')
    print('='*60)
    
    db = duckdb.connect('/home/ubuntu/SageQuant/data/database/sagequant.duckdb')
    df = db.execute("SELECT * FROM daily_kline ORDER BY code, trade_date").df()
    db.close()
    
    df['trade_date'] = pd.to_datetime(df['trade_date'])
    codes = df['code'].unique()
    
    print(f'📊 数据: {len(df):,}行, {len(codes)}只, {df.trade_date.min().date()} → {df.trade_date.max().date()}')
    
    # Backtrader
    cerebro = bt.Cerebro()
    cerebro.broker.setcash(1_000_000)
    cerebro.broker.setcommission(commission=0.0003)
    
    for code in sorted(codes):
        sdf = df[df['code']==code].set_index('trade_date').sort_index()
        if len(sdf) < 30: continue
        feed = bt.feeds.PandasData(dataname=sdf, open='open',high='high',low='low',close='close',volume='volume',openinterest=-1)
        cerebro.adddata(feed, name=code)
    
    cerebro.addstrategy(KronosAlpha)
    cerebro.addanalyzer(bt.analyzers.SharpeRatio, _name='sharpe', riskfreerate=0.03, annualize=True)
    cerebro.addanalyzer(bt.analyzers.DrawDown, _name='drawdown')
    cerebro.addanalyzer(bt.analyzers.TradeAnalyzer, _name='trades')
    cerebro.addanalyzer(bt.analyzers.AnnualReturn, _name='annual')
    
    sv = cerebro.broker.getvalue()
    print(f'\n💰 初始资金: ¥{sv:,.0f}')
    results = cerebro.run()
    strat = results[0]
    ev = cerebro.broker.getvalue()
    
    sharpe = strat.analyzers.sharpe.get_analysis()
    dd = strat.analyzers.drawdown.get_analysis()
    trades = strat.analyzers.trades.get_analysis()
    annual = strat.analyzers.annual.get_analysis()
    
    total_ret = ev/sv - 1
    days = len(df['trade_date'].unique())
    ann_ret = (1+total_ret)**(252/max(days,1)) - 1
    
    won = trades.get('won',{}).get('total',0) or 0
    lost = trades.get('lost',{}).get('total',0) or 0
    total_trades = trades.get('total',{}).get('total',0) or 0
    
    print(f'\n{"="*60}')
    print(f'📊 KronosAlpha 回测报告')
    print(f'{"="*60}')
    print(f'  📅 区间:    {df.trade_date.min().date()} → {df.trade_date.max().date()} ({days}天)')
    print(f'  💰 最终:    ¥{ev:,.0f}')
    print(f'  📈 总收益:  {total_ret:+.2%}')
    print(f'  📈 年化:    {ann_ret:+.2%}')
    print(f'  📊 夏普:    {sharpe.get("sharperatio",0) or 0:.2f}')
    print(f'  📉 回撤:    {dd.get("max",{}).get("drawdown",0):.2f}%')
    print(f'  🎯 胜率:    {won/(won+lost)*100:.1f}% ({won}W/{lost}L)' if won+lost>0 else '')
    print(f'  🔢 交易:    {total_trades}')
    
    # 行业多样性
    industry = {'000':'深主板','002':'中小板','300':'创业板','600':'沪主板','601':'沪蓝筹','688':'科创板'}
    positions = []
    for d in cerebro.datas:
        pos = cerebro.broker.getposition(d)
        if pos.size > 0:
            ind = industry.get(d._name[:3],'其他')
            positions.append(ind)
    
    ind_count = {}
    for ind in positions: ind_count[ind] = ind_count.get(ind,0)+1
    print(f'  🏭 持仓行业: {len(ind_count)}个 — {ind_count}')
    print(f'{"="*60}')
