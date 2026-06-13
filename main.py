#!/usr/bin/env python3
"""
SageQuant — 圣贤量化 CLI 主入口

用法:
  sagequant data sync          # 同步数据
  sagequant factor compute     # 计算因子
  sagequant backtest run       # 运行回测
  sagequant signal generate    # 生成交易信号
  sagequant monitor start      # 启动风控监控
"""

import click
from loguru import logger
import sys
from pathlib import Path

# 将项目根目录加入 Python path
PROJECT_ROOT = Path(__file__).parent
sys.path.insert(0, str(PROJECT_ROOT))


@click.group()
@click.version_option(version="0.1.0")
def cli():
    """🧠 SageQuant — A股全链路量化策略研发体系"""
    logger.add(
        PROJECT_ROOT / "logs" / "sagequant.log",
        rotation="10 MB",
        retention="30 days",
        level="INFO",
    )


# ===== 数据命令 =====
@cli.group()
def data():
    """L1 数据层操作"""
    pass


@data.command()
@click.option("--date", default=None, help="日期 (YYYYMMDD)")
@click.option("--source", default="all", help="数据源: mootdx/tencent/akshare/ths/baidu/all")
def sync(date, source):
    """同步当日数据"""
    click.echo(f"🔄 同步数据: source={source}, date={date or 'today'}")
    from data.etl.daily_etl import DailyETL
    etl = DailyETL()
    try:
        results = etl.run(trade_date=date)
        click.echo(f"✅ ETL 完成: {results}")
    finally:
        etl.close()


@data.command()
def status():
    """查看数据状态"""
    click.echo("📊 数据状态:")
    # TODO: 查询 DuckDB 各表最新日期


# ===== 因子命令 =====
@cli.group()
def factor():
    """L2 因子工厂操作"""
    pass


@factor.command()
@click.option("--category", default="all", help="因子类别: value/momentum/flow/sentiment/quality/alternative")
@click.option("--date", default=None, help="日期")
def compute(category, date):
    """计算因子"""
    click.echo(f"🧮 计算因子: category={category}, date={date or 'today'}")
    from factors.factor_builder import FactorBuilder
    builder = FactorBuilder()
    try:
        df = builder.compute_all(trade_date=date)
        if not df.empty:
            click.echo(f"✅ 计算完成: {len(df)} 只股票, {len(df.columns)} 个因子")
            click.echo(df.describe().to_string())
        else:
            click.echo("⚠️ 因子计算返回空（数据不足）")
    finally:
        builder.close()


@factor.command()
def list():
    """列出所有可用因子"""
    from factors.factor_registry import FACTOR_REGISTRY
    for name, info in FACTOR_REGISTRY.items():
        click.echo(f"  {name:30s} | {info.get('category', 'unknown'):12s} | {info.get('description', '')}")


# ===== 回测命令 =====
@cli.group()
def backtest():
    """回测引擎"""
    pass


@backtest.command()
@click.option("--strategy", "-s", required=True, help="策略名称")
@click.option("--start", default="2020-01-01", help="起始日期")
@click.option("--end", default="2025-12-31", help="结束日期")
def run(strategy, start, end):
    """运行回测"""
    click.echo(f"📈 回测: strategy={strategy}, {start} → {end}")
    # TODO: 调用 backtest.engine


# ===== 信号命令 =====
@cli.group()
def signal():
    """交易信号生成"""
    pass


@signal.command()
@click.option("--date", default=None, help="日期")
@click.option("--output", default="signals.json", help="输出文件")
def generate(date, output):
    """生成当日交易信号"""
    click.echo(f"🎯 生成信号: date={date or 'today'}, output={output}")
    # TODO: 调用 execution.signal


# ===== 监控命令 =====
@cli.group()
def monitor():
    """风控监控"""
    pass


@monitor.command()
def start():
    """启动实时监控"""
    click.echo("🛡️ 启动风控监控...")
    # TODO: 调用 risk.monitor


@monitor.command()
def status():
    """查看风控状态"""
    click.echo("📋 风控状态:")
    # TODO: 查询当前持仓/风险指标


if __name__ == "__main__":
    cli()
