"""
strategies/intraday_strategy.py
Main intraday trading strategy — called every SCAN_INTERVAL seconds.
Scans watchlist, generates signals, risk-checks, places orders, monitors positions.
"""

from __future__ import annotations

import time
from datetime import datetime
from typing import Dict, List, Optional

import pytz
from loguru import logger

import config
from ai import signal_generator
from data import market_data
from trading.order_manager import OrderManager
from trading.risk_manager import RiskManager


class IntradayStrategy:
    """
    Main intraday trading strategy.

    Usage:
        strategy = IntradayStrategy(broker, order_manager, risk_manager, alert_manager, portfolio_tracker)
        while True:
            strategy.run_cycle()
            time.sleep(config.SCAN_INTERVAL)
    """

    def __init__(
        self,
        broker,
        order_manager: OrderManager,
        risk_manager: RiskManager,
        alert_manager=None,
        portfolio_tracker=None,
        instruments_df=None,
    ):
        self.broker = broker
        self.om = order_manager
        self.rm = risk_manager
        self.alerts = alert_manager
        self.portfolio = portfolio_tracker
        self.instruments_df = instruments_df
        self._tz = pytz.timezone(config.TIMEZONE)
        self._watchlist = config.WATCHLIST

    # ── Main cycle ─────────────────────────────────────────────────────────────

    def run_cycle(self):
        """One full scan-analyse-trade-monitor cycle."""
        if not self.rm.is_trading_hours():
            logger.debug("Outside trading hours — skipping cycle")
            return

        if self.rm.is_square_off_time():
            logger.warning("Square-off time reached — closing all positions")
            closed = self.om.square_off_all()
            for trade in closed:
                self._handle_close(trade)
            return

        # Monitor existing positions first
        closed_trades = self.om.monitor_positions(self._get_ltp)
        for trade in closed_trades:
            self._handle_close(trade)

        # Scan for new signals
        if self.rm.open_trades >= config.MAX_OPEN_TRADES:
            logger.info("Max open trades reached — skipping scan")
            return

        signals = self._scan_watchlist()
        for signal in signals:
            self._execute_signal(signal)

    # ── Scanning ───────────────────────────────────────────────────────────────

    def _scan_watchlist(self) -> List[Dict]:
        """Scan all watchlist stocks and return actionable signals."""
        signals: List[Dict] = []
        for symbol in self._watchlist:
            if self.rm.open_trades >= config.MAX_OPEN_TRADES:
                break
            # Skip if already in position
            open_symbols = {p["symbol"] for p in self.om.get_open_positions()}
            if symbol in open_symbols:
                continue
            try:
                signal = self._analyse_stock(symbol)
                if signal:
                    signals.append(signal)
            except Exception as exc:
                logger.error(f"Error scanning {symbol}: {exc}")
        return signals

    def _analyse_stock(self, symbol: str) -> Optional[Dict]:
        """Full analysis pipeline for one stock."""
        df_5m = market_data.get_historical_data(symbol, interval="5m")
        df_15m = market_data.get_historical_data(symbol, interval="15m")

        if df_5m.empty:
            return None

        current_price = market_data.get_ltp_angel(self.broker, symbol, self._get_token(symbol))
        signal = signal_generator.generate_signal(
            symbol=symbol,
            df_5m=df_5m,
            df_15m=df_15m,
            broker=self.broker,
            current_price=current_price,
        )
        return signal

    # ── Signal execution ───────────────────────────────────────────────────────

    def _execute_signal(self, signal: Dict):
        """Risk-check then place order for a signal."""
        symbol = signal["stock"]
        entry = signal["entry_price"]
        sl = signal["stop_loss"]
        target = signal["target_price"]
        action = signal["action"]

        can_trade, reason = self.rm.can_take_trade(entry, sl, target)
        if not can_trade:
            logger.info(f"Signal rejected [{symbol}]: {reason}")
            return

        qty = self.rm.calculate_position_size(entry, sl)
        token = self._get_token(symbol)

        if action == "BUY":
            order_id = self.om.place_buy_order(symbol, token, qty, entry, sl, target)
        elif action == "SELL":
            order_id = self.om.place_sell_order(symbol, token, qty, entry, sl, target)
        else:
            return

        if order_id:
            logger.info(
                f"✅ Order placed [{symbol}]: {action} {qty} @ ₹{entry} | "
                f"SL=₹{sl} | T=₹{target} | Conf={signal['confidence']}%"
            )
            if self.alerts:
                self.alerts.send_trade_alert(signal, order_id, qty)

    def _handle_close(self, trade: Dict):
        """Handle a closed position: record + alert."""
        if self.portfolio:
            self.portfolio.record_trade(trade)
        if self.alerts:
            self.alerts.send_exit_alert(trade)

    # ── Helpers ────────────────────────────────────────────────────────────────

    def _get_ltp(self, symbol: str) -> Optional[float]:
        token = self._get_token(symbol)
        return market_data.get_ltp_angel(self.broker, symbol, token)

    def _get_token(self, symbol: str) -> str:
        if self.instruments_df is not None and not self.instruments_df.empty:
            token = market_data.get_angel_token(symbol, self.instruments_df)
            return token or ""
        return ""

    def get_status(self) -> Dict:
        return {
            "open_positions": len(self.om.get_open_positions()),
            "risk_summary": self.rm.summary(),
            "watchlist_size": len(self._watchlist),
            "timestamp": datetime.now(self._tz).isoformat(),
        }
