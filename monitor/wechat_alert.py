"""
SageQuant 微信告警 — 通过 Hermes 推送到微信
"""

from datetime import datetime
from loguru import logger

# Hermes send_message 通过 agent 调用，此模块封装消息格式化


class WeChatAlert:
    """微信告警推送"""
    
    EMOJI = {
        "BUY": "🟢",
        "SELL": "🔴",
        "HOLD": "⚪",
        "INFO": "ℹ️",
        "WARN": "⚠️",
        "CRITICAL": "🚨",
        "PASS": "✅",
        "FAIL": "❌",
        "MONEY": "💰",
        "CHART": "📈",
        "SHIELD": "🛡️",
    }
    
    @staticmethod
    def trade_signal(strategy_name: str, signals: list[dict]) -> str:
        """交易信号消息"""
        if not signals:
            return f"📊 {strategy_name}: 今日无交易信号"
        
        lines = [
            f"🎯 **{strategy_name}** 交易信号",
            f"📅 {datetime.now().strftime('%Y-%m-%d %H:%M')}",
            f"📊 共 {len(signals)} 条信号",
            "",
        ]
        
        for s in signals:
            emoji = WeChatAlert.EMOJI.get(s.get("action", ""), "•")
            lines.append(
                f"{emoji} **{s.get('action', '')}** {s.get('code', '')} {s.get('name', '')} "
                f"权重 {s.get('weight', 0):.1%}"
            )
            if s.get("reason"):
                lines.append(f"  └ {s['reason']}")
        
        return "\n".join(lines)
    
    @staticmethod
    def order_fill(order: dict) -> str:
        """成交确认消息"""
        return (
            f"✅ **成交确认**\n"
            f"📌 {order.get('code', '')} {order.get('name', '')}\n"
            f"{order.get('action', '')} {order.get('volume', 0)}股 @ {order.get('price', 0):.2f}\n"
            f"💰 金额: {order.get('amount', 0):,.0f}"
        )
    
    @staticmethod
    def stop_loss(code: str, pnl_pct: float, price: float) -> str:
        """止损告警"""
        return (
            f"🚨 **止损触发**\n"
            f"📌 {code}\n"
            f"📉 亏损: {pnl_pct:.2%}\n"
            f"💵 当前价: {price:.2f}\n"
            f"⏰ {datetime.now().strftime('%H:%M:%S')}"
        )
    
    @staticmethod
    def circuit_breaker(reason: str) -> str:
        """熔断告警"""
        return (
            f"🔴 **熔断触发**\n"
            f"⚠️ {reason}\n"
            f"⏰ {datetime.now().strftime('%H:%M:%S')}\n"
            f"📛 自动停止开仓，仅允许平仓"
        )
    
    @staticmethod
    def daily_summary(
        date: str,
        total_pnl: float,
        positions: int,
        alerts: int,
        signals_today: int,
    ) -> str:
        """日终汇总"""
        pnl_emoji = "🟢" if total_pnl >= 0 else "🔴"
        return (
            f"📊 **SageQuant 日终汇总** — {date}\n"
            f"{'─' * 30}\n"
            f"💰 当日盈亏: {pnl_emoji} {total_pnl:+.2%}\n"
            f"📦 持仓数: {positions}\n"
            f"🎯 今日信号: {signals_today} 条\n"
            f"⚠️ 告警: {alerts} 条"
        )
    
    @staticmethod
    def backtest_report(result: dict) -> str:
        """回测报告摘要"""
        return (
            f"📈 **回测完成** — {result.get('策略', '')}\n"
            f"{'─' * 30}\n"
            f"📅 {result.get('回测区间', '')}\n"
            f"💰 年化收益: {result.get('年化收益', '')}\n"
            f"📊 夏普比率: {result.get('夏普比率', '')}\n"
            f"📉 最大回撤: {result.get('最大回撤', '')}\n"
            f"🎯 胜率: {result.get('胜率', '')}"
        )
