# SageQuant — AI 策略研发指南

> 这是 SageQuant 量化研发体系的 AI 编码指南。
> Claude Code 会自动加载此文件，用于生成策略、回测、因子研究。

## 项目架构

```
SageQuant/      # A股全链路量化策略研发体系
├── data/       # L1 数据层 — 6源21端点（mootdx/腾讯/akshare/同花顺/百度/龙虎榜）
├── factors/    # L2 因子工厂 — 估值/动量/资金流/情绪/质量/另类 50+因子
├── strategies/ # L3 策略库 — 多因子/行业轮动/事件驱动/ML增强
├── backtest/   # 回测引擎 — Backtrader封装 + Walk-Forward
├── execution/  # L4 执行层 — 信号生成 + QMT桥接（Windows侧）
└── risk/       # 风控 — 实时监控 + 熔断
```

## 核心原则

1. **策略类继承 `strategies.base.BaseStrategy`**，内部封装 Backtrader
2. **因子统一走 `factors.factor_builder.FactorBuilder`**，因子注册在 `factor_registry.py`
3. **数据统一走 ETL 管线**，不直接在策略里调数据源
4. **回测输出标准字段**：Sharpe / MaxDD / 年化收益 / 胜率 / IC / IR
5. **所有参数可配置**，写入 `config/settings.yaml`，不硬编码

## 策略模板

```python
from sagequant.strategies.base import BaseStrategy
from sagequant.factors.factor_registry import FACTOR_REGISTRY

class MyAlphaStrategy(BaseStrategy):
    """多因子选股策略"""
    
    # 策略参数
    stock_pool = '000300.SH'  # 沪深300
    top_n = 20
    rebalance_freq = 'monthly'
    
    def compute_signals(self, date):
        """计算当日交易信号"""
        factors = {
            'pe_fwd': FACTOR_REGISTRY['pe_fwd'](date),
            'momentum_3m': FACTOR_REGISTRY['momentum_3m'](date),
            'north_flow_5d': FACTOR_REGISTRY['north_flow_5d'](date),
        }
        # 因子标准化 + 等权打分
        scores = self.score_stocks(factors)
        return scores.nlargest(self.top_n)
    
    def risk_check(self, signals):
        """风控过滤"""
        # 单票 ≤ 20% 仓位
        # 日最大回撤 > 5% 熔断
        pass
```

## 数据源速查

| 源 | 用途 | 调用方式 |
|----|------|---------|
| mootdx | K线/盘口/财务 | `data.sources.mootdx_adapter` |
| 腾讯财经 | PE/PB/市值 | `data.sources.tencent_adapter` |
| akshare | 研报/新闻/公告 | `data.sources.akshare_adapter` |
| 同花顺 | 热点/北向/行业 | `data.sources.ths_adapter` |
| 百度股市通 | 概念/资金流 | `data.sources.baidu_adapter` |
| 龙虎榜 | 席位/净买 | `data.sources.dragon_tiger_adapter` |

## 依赖

```bash
pip install -e ".[dev]"  # 在 SageQuant/ 目录下
```

## QMT 集成说明

QMT 运行在 Windows 上。开发在 Linux，信号生成后通过 Git 同步到 Windows 端执行：
- `execution/qmt_adapter.py` → Windows 端运行
- `execution/signal.py` → Linux 端生成每日交易信号
