# 🧠 SageQuant — 圣贤量化

> A股全链路量化策略研发体系 | 数据→因子→策略→回测→实盘

```
幻方量化 × 兵哥 × 妞博士
```

---

## 🏗️ 架构

```
SageQuant/
├── config/              # 全局配置
├── data/                # L1 数据层 — 6源21端点
├── factors/             # L2 因子工厂 — 35+因子
├── strategies/          # L3 策略库 — AI驱动研发
├── backtest/            # 回测引擎 — Backtrader
├── portfolio/           # 组合优化
├── execution/           # L4 执行层 — QMT桥接
├── risk/                # 风控 — 熔断+止损
├── monitor/             # 告警 — 微信推送
└── main.py              # CLI入口
```

## 🚀 快速开始

```bash
# 1. 安装依赖
cd ~/SageQuant
pip install -e ".[dev]"

# 2. 同步数据
python main.py data sync

# 3. 查看可用因子
python main.py factor list

# 4. 运行回测
python main.py backtest run --strategy AlphaV1 --start 2023-01-01 --end 2025-12-31

# 5. 生成交易信号
python main.py signal generate
```

## 📡 数据源

| 源 | 数据 | 方式 |
|----|------|------|
| mootdx | K线/盘口/财务 | TCP |
| 腾讯财经 | PE/PB/市值/涨跌停 | HTTP |
| akshare | 研报/一致预期/公告 | Python |
| 同花顺 | 热点/北向/行业 | HTTP |
| 百度 | 概念/资金流 | HTTP |
| 龙虎榜 | 席位/净买/解禁 | Python |

## 🧮 因子分类

| 类别 | 数量 | 示例 |
|------|:--:|------|
| 估值 | 5 | PE_fwd, PEG, PE消化 |
| 动量 | 8 | 3M动量, RSI, MACD |
| 资金流 | 5 | 北向5D, 主力流, 龙虎榜 |
| 情绪 | 4 | 热点热度, 评级上调 |
| 质量 | 5 | ROE, 毛利率, 现金流 |
| 另类 | 5 | 概念热度, 解禁压力, 筹码 |

## 🤖 AI 策略研发

```bash
# 用 Claude Code 自动生成策略
cd ~/SageQuant
claude -p "基于 pe_fwd, momentum_3m, north_flow_5d 三个因子
构建一个沪深300月度调仓的TOP20选股策略。要求Sharpe>1.5。
请参考 CLAUDE.md 中的模板。" --allowedTools "Read,Write,Bash" --max-turns 15
```

## 🔗 QMT 实盘

1. **Linux** 生成信号 → `reports/signals/signal_YYYY-MM-DD.json`
2. **Git Push** → Windows PC
3. **Windows** 运行 `python execution/qmt_adapter.py` 执行下单

## 📋 路线图

- [x] 项目骨架 + 配置
- [x] 因子注册表 (35因子)
- [x] 策略基类 + 回测引擎
- [x] QMT 适配器
- [x] 风控 + 告警
- [ ] P0: 数据 ETL 管线
- [ ] P1: 因子计算实现
- [ ] P2: 首条策略 + 回测
- [ ] P3: QMT 环境搭建
- [ ] P4: 模拟盘验证
