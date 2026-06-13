"""
SageQuant QMT 适配器 — 国金证券 XtQuant API 桥接

⚠️ 此模块仅在 Windows 上运行（QMT 客户端依赖 Windows COM）
Linux 端仅生成信号 JSON，此模块在 Windows 侧读取并执行。

依赖:
  pip install xtquant

QMT 路径: C:\\国金证券QMT\\userdata_mini
"""

import json
import time
from pathlib import Path
from datetime import datetime
from typing import Optional
from loguru import logger

# QMT SDK（仅 Windows 可用）
try:
    from xtquant import xtdata, xttrader, xtconstant
    QMT_AVAILABLE = True
except ImportError:
    QMT_AVAILABLE = False
    logger.warning("⚠️ xtquant 未安装，QMT 适配器仅生成信号不执行交易")


class QMTAdapter:
    """
    QMT 交易适配器
    
    功能:
    - 读取 Linux 生成的信号 JSON
    - 通过 XtQuant API 执行下单
    - 查询持仓/资金
    - 回传成交报告
    """
    
    def __init__(
        self,
        qmt_path: str = r"C:\国金证券QMT\userdata_mini",
        account: str = "",
        session_id: int = 0,
    ):
        self.qmt_path = Path(qmt_path)
        self.account = account
        self.session_id = session_id
        self.trader: Optional[object] = None
        self.connected = False
    
    def connect(self) -> bool:
        """连接 QMT 交易终端"""
        if not QMT_AVAILABLE:
            logger.error("xtquant 未安装，无法连接 QMT")
            return False
        
        try:
            # 行情连接
            xtdata.connect()
            
            # 交易连接
            self.trader = xttrader.XtQuantTrader(
                str(self.qmt_path),
                self.session_id,
            )
            self.trader.start()
            
            # 建立交易连接
            connect_result = self.trader.connect()
            if connect_result == 0:
                self.connected = True
                logger.info("✅ QMT 连接成功")
                
                # 订阅账户
                self.trader.subscribe(self.account)
                return True
            else:
                logger.error(f"QMT 连接失败: code={connect_result}")
                return False
                
        except Exception as e:
            logger.error(f"QMT 连接异常: {e}")
            return False
    
    def disconnect(self):
        """断开 QMT 连接"""
        if self.trader:
            self.trader.stop()
        self.connected = False
    
    # ===== 下单 =====
    
    def buy(
        self,
        code: str,
        volume: int,
        price: float = 0.0,
        strategy_name: str = "SageQuant",
        remark: str = "",
    ) -> Optional[int]:
        """
        买入
        
        Args:
            code: 股票代码 (如 '000001.SZ')
            volume: 股数
            price: 限价（0 = 市价）
            strategy_name: 策略名
            remark: 备注
        
        Returns:
            订单编号（失败返回 None）
        """
        if not self.connected:
            logger.error("QMT 未连接")
            return None
        
        try:
            price_type = xtconstant.FIX_PRICE if price > 0 else xtconstant.LATEST_PRICE
            seq = self.trader.order_stock(
                self.account,
                code,
                xtconstant.STOCK_BUY,
                volume,
                price_type,
                price,
                strategy_name,
                remark,
            )
            logger.info(f"✅ 买入: {code} × {volume}股 @ {price if price > 0 else '市价'}, seq={seq}")
            return seq
        except Exception as e:
            logger.error(f"买入失败: {code} — {e}")
            return None
    
    def sell(
        self,
        code: str,
        volume: int,
        price: float = 0.0,
        strategy_name: str = "SageQuant",
        remark: str = "",
    ) -> Optional[int]:
        """卖出"""
        if not self.connected:
            logger.error("QMT 未连接")
            return None
        
        try:
            price_type = xtconstant.FIX_PRICE if price > 0 else xtconstant.LATEST_PRICE
            seq = self.trader.order_stock(
                self.account,
                code,
                xtconstant.STOCK_SELL,
                volume,
                price_type,
                price,
                strategy_name,
                remark,
            )
            logger.info(f"✅ 卖出: {code} × {volume}股 @ {price if price > 0 else '市价'}, seq={seq}")
            return seq
        except Exception as e:
            logger.error(f"卖出失败: {code} — {e}")
            return None
    
    def cancel_order(self, order_id: int) -> bool:
        """撤单"""
        if not self.connected:
            return False
        try:
            self.trader.cancel_order(self.account, order_id)
            logger.info(f"撤单: {order_id}")
            return True
        except Exception as e:
            logger.error(f"撤单失败: {e}")
            return False
    
    # ===== 查询 =====
    
    def query_positions(self) -> list[dict]:
        """查询持仓"""
        if not self.connected:
            return []
        
        try:
            pos = self.trader.query_stock_positions(self.account)
            result = []
            for p in pos:
                result.append({
                    "code": p.stock_code,
                    "volume": p.volume,
                    "can_use": p.can_use_volume,
                    "cost": p.avg_price,
                    "market_value": p.market_value,
                    "pnl": p.income,
                    "pnl_pct": p.income / (p.market_value - p.income) if p.market_value != p.income else 0,
                })
            return result
        except Exception as e:
            logger.error(f"查询持仓失败: {e}")
            return []
    
    def query_asset(self) -> dict:
        """查询资金"""
        if not self.connected:
            return {}
        
        try:
            asset = self.trader.query_stock_asset(self.account)
            return {
                "total": asset.total_asset,
                "cash": asset.cash,
                "market_value": asset.market_value,
                "available": asset.available,
                "frozen": asset.frozen,
            }
        except Exception as e:
            logger.error(f"查询资金失败: {e}")
            return {}
    
    def query_orders(self) -> list[dict]:
        """查询当日委托"""
        if not self.connected:
            return []
        
        try:
            orders = self.trader.query_stock_orders(self.account)
            return [{
                "order_id": o.order_id,
                "code": o.stock_code,
                "type": "买" if o.order_type == xtconstant.STOCK_BUY else "卖",
                "volume": o.order_volume,
                "filled": o.traded_volume,
                "price": o.price,
                "status": o.order_status,
                "time": o.order_time,
            } for o in orders]
        except Exception as e:
            logger.error(f"查询委托失败: {e}")
            return []
    
    # ===== 信号执行 =====
    
    def execute_signals(self, signal_file: str, dry_run: bool = True) -> dict:
        """
        执行信号文件中的交易指令
        
        Args:
            signal_file: 信号 JSON 文件路径
            dry_run: True=仅模拟, False=实际下单
        
        Returns:
            执行报告
        """
        # 读取信号
        signals = json.loads(Path(signal_file).read_text(encoding="utf-8"))
        
        report = {
            "file": signal_file,
            "strategy": signals.get("strategy", "unknown"),
            "date": signals.get("date", ""),
            "dry_run": dry_run,
            "orders": [],
            "errors": [],
        }
        
        for sig in signals.get("signals", []):
            code = sig["code"]
            action = sig["action"]
            weight = sig.get("weight", 0)
            
            if dry_run:
                report["orders"].append({
                    "code": code,
                    "action": action,
                    "weight": weight,
                    "status": "dry_run",
                })
                continue
            
            # 实际下单（需计算股数）
            try:
                asset = self.query_asset()
                total_value = asset.get("total", 0)
                target_value = total_value * weight
                
                # 获取最新价
                quote = xtdata.get_market_data(
                    field_list=["lastPrice"],
                    stock_list=[code],
                    period="1d",
                    count=1,
                ) if QMT_AVAILABLE else None
                
                price = quote["lastPrice"].iloc[-1, 0] if quote is not None else 0
                volume = int(target_value / price / 100) * 100 if price > 0 else 0
                
                if volume < 100:
                    report["errors"].append(f"{code} 计算股数 < 100，跳过")
                    continue
                
                if action == "BUY":
                    seq = self.buy(code, volume)
                elif action == "SELL":
                    seq = self.sell(code, volume)
                else:
                    continue
                
                report["orders"].append({
                    "code": code,
                    "action": action,
                    "volume": volume,
                    "price": price,
                    "seq": seq,
                    "status": "submitted" if seq else "failed",
                })
                
            except Exception as e:
                report["errors"].append(f"{code}: {e}")
                logger.error(f"下单异常: {code} — {e}")
            
            time.sleep(0.5)  # 节流
        
        return report
