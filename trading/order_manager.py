"""
trading/order_manager.py
Manage order lifecycle: place, monitor, trailing SL, auto square-off.
"""

from __future__ import annotations

import json
import time
from datetime import datetime
from typing import Dict, List, Optional

import pytz
from loguru import logger

import config
from trading.risk_manager import RiskManager


class OrderManager:
    """Tracks and manages all orders for the trading session."""

    def __init__(self, broker, risk_manager: RiskManager):
        self.broker = broker
        self.risk = risk_manager
        self._orders: Dict[str, Dict] = {}   # order_id → order info
        self._positions: Dict[str, Dict] = {} # symbol → position info
        self._tz = pytz.timezone(config.TIMEZONE)

    # ── Order placement ────────────────────────────────────────────────────────

    def place_buy_order(
        self,
        symbol: str,
        token: str,
        qty: int,
        price: float,
        sl_price: float,
        target_price: float,
    ) -> Optional[str]:
        """Place a buy order with associated SL and target tracking."""
        order_id = self.broker.place_order(
            symbol=symbol, token=token, qty=qty, side="BUY",
            order_type="LIMIT", price=price, product_type="INTRADAY",
        )
        if order_id:
            self._register_order(order_id, symbol, token, "BUY", qty, price, sl_price, target_price)
            self.risk.register_trade_open()
        return order_id

    def place_sell_order(
        self,
        symbol: str,
        token: str,
        qty: int,
        price: float,
        sl_price: float,
        target_price: float,
    ) -> Optional[str]:
        """Place a sell (short) order with associated SL and target tracking."""
        order_id = self.broker.place_order(
            symbol=symbol, token=token, qty=qty, side="SELL",
            order_type="LIMIT", price=price, product_type="INTRADAY",
        )
        if order_id:
            self._register_order(order_id, symbol, token, "SELL", qty, price, sl_price, target_price)
            self.risk.register_trade_open()
        return order_id

    def _register_order(
        self, order_id: str, symbol: str, token: str, side: str,
        qty: int, entry: float, sl: float, target: float,
    ):
        self._orders[order_id] = {
            "order_id": order_id,
            "symbol": symbol,
            "token": token,
            "side": side,
            "qty": qty,
            "entry_price": entry,
            "stop_loss": sl,
            "target_price": target,
            "original_sl": sl,
            "status": "OPEN",
            "filled_qty": 0,
            "pnl": 0.0,
            "placed_at": datetime.now(self._tz).isoformat(),
            "trailing_active": False,
        }
        self._positions[symbol] = self._orders[order_id]
        logger.info(f"Order registered: {order_id} | {side} {qty} {symbol} @ {entry}")

    # ── Order modification ─────────────────────────────────────────────────────

    def cancel_order(self, order_id: str) -> bool:
        ok = self.broker.cancel_order(order_id)
        if ok and order_id in self._orders:
            self._orders[order_id]["status"] = "CANCELLED"
            symbol = self._orders[order_id]["symbol"]
            self._positions.pop(symbol, None)
            self.risk.register_trade_close(0.0)
        return ok

    # ── Position monitoring ────────────────────────────────────────────────────

    def monitor_positions(self, get_ltp_func) -> List[Dict]:
        """
        Check each open position for SL hit, target hit, or trailing SL trigger.
        Returns list of closed trade dicts.
        """
        closed: List[Dict] = []

        for symbol, pos in list(self._positions.items()):
            if pos["status"] != "OPEN":
                continue

            ltp = get_ltp_func(symbol)
            if ltp is None:
                continue

            side = pos["side"]
            entry = pos["entry_price"]
            sl = pos["stop_loss"]
            target = pos["target_price"]
            qty = pos["qty"]

            pnl = (ltp - entry) * qty if side == "BUY" else (entry - ltp) * qty

            # ── Target hit ────────────────────────────────────────────────────
            target_hit = (ltp >= target) if side == "BUY" else (ltp <= target)
            if target_hit:
                logger.info(f"🎯 Target hit: {symbol} @ ₹{ltp} (target=₹{target})")
                self._close_position(symbol, ltp, "TARGET_HIT", pnl)
                closed.append({**pos, "exit_price": ltp, "exit_reason": "TARGET_HIT", "pnl": pnl})
                continue

            # ── SL hit ────────────────────────────────────────────────────────
            sl_hit = (ltp <= sl) if side == "BUY" else (ltp >= sl)
            if sl_hit:
                logger.info(f"🛑 Stop-loss hit: {symbol} @ ₹{ltp} (sl=₹{sl})")
                self._close_position(symbol, ltp, "SL_HIT", pnl)
                closed.append({**pos, "exit_price": ltp, "exit_reason": "SL_HIT", "pnl": pnl})
                continue

            # ── Trailing SL ────────────────────────────────────────────────────
            self._update_trailing_sl(pos, ltp)
            pos["pnl"] = pnl

        return closed

    def _update_trailing_sl(self, pos: Dict, ltp: float):
        """
        Move SL to breakeven after 1 % profit, then trail by 0.5 % increments.
        """
        entry = pos["entry_price"]
        side = pos["side"]
        current_sl = pos["stop_loss"]

        profit_pct = ((ltp - entry) / entry * 100) if side == "BUY" else ((entry - ltp) / entry * 100)

        if profit_pct >= 1.0 and not pos["trailing_active"]:
            pos["stop_loss"] = entry  # move to breakeven
            pos["trailing_active"] = True
            logger.info(f"Trailing SL: {pos['symbol']} moved to breakeven ₹{entry}")
        elif pos["trailing_active"]:
            if side == "BUY":
                new_sl = round(ltp * 0.995, 2)
                if new_sl > current_sl:
                    pos["stop_loss"] = new_sl
            else:
                new_sl = round(ltp * 1.005, 2)
                if new_sl < current_sl:
                    pos["stop_loss"] = new_sl

    def _close_position(self, symbol: str, exit_price: float, reason: str, pnl: float):
        pos = self._positions.get(symbol)
        if not pos:
            return
        pos["status"] = "CLOSED"
        pos["exit_price"] = exit_price
        pos["exit_reason"] = reason
        pos["pnl"] = pnl
        pos["closed_at"] = datetime.now(self._tz).isoformat()
        self._positions.pop(symbol, None)
        self.risk.register_trade_close(pnl)

    # ── Auto square-off ────────────────────────────────────────────────────────

    def square_off_all(self) -> List[Dict]:
        """Square off all open intraday positions at market price."""
        logger.warning("⏰ Auto square-off triggered for all intraday positions")
        squared: List[Dict] = []
        for symbol, pos in list(self._positions.items()):
            if pos["status"] != "OPEN":
                continue
            exit_side = "SELL" if pos["side"] == "BUY" else "BUY"
            order_id = self.broker.place_order(
                symbol=symbol, token=pos["token"],
                qty=pos["qty"], side=exit_side,
                order_type="MARKET", product_type="INTRADAY",
            )
            if order_id:
                ltp = pos.get("pnl", 0) / pos["qty"] + pos["entry_price"]
                self._close_position(symbol, ltp, "SQUARE_OFF", pos.get("pnl", 0.0))
                squared.append(pos)
        return squared

    # ── Getters ────────────────────────────────────────────────────────────────

    def get_open_positions(self) -> List[Dict]:
        return [p for p in self._positions.values() if p["status"] == "OPEN"]

    def get_all_orders(self) -> List[Dict]:
        return list(self._orders.values())
