"""
alerts/alert_manager.py
Format and manage all bot notifications with rate limiting.
"""

from __future__ import annotations

import time
from collections import deque
from datetime import datetime
from typing import Deque, Dict, Optional

import pytz
from loguru import logger

import config
from alerts.telegram_bot import TelegramBot


class AlertManager:
    """
    Central hub for all outgoing alerts.
    Applies rate limiting to avoid Telegram API rate limits.
    """

    _MIN_INTERVAL = 1.0        # minimum seconds between messages
    _MAX_QUEUE = 50            # max queued alerts

    def __init__(self, telegram_bot: Optional[TelegramBot] = None):
        self.tg = telegram_bot or TelegramBot()
        self._queue: Deque[Dict] = deque(maxlen=self._MAX_QUEUE)
        self._last_sent: float = 0.0
        self._tz = pytz.timezone(config.TIMEZONE)

    # ── Public API ─────────────────────────────────────────────────────────────

    def send_trade_alert(self, signal: Dict, order_id: str, qty: int):
        self._enqueue({"type": "trade_placed", "signal": signal, "order_id": order_id, "qty": qty})
        self._flush()

    def send_exit_alert(self, trade: Dict):
        self._enqueue({"type": "trade_exit", "trade": trade})
        self._flush()

    def send_daily_report(self, stats: Dict):
        self._enqueue({"type": "daily_report", "stats": stats})
        self._flush()

    def send_delivery_hint_alert(self, hint: Dict):
        self._enqueue({"type": "delivery_hint", "hint": hint})
        self._flush()

    def send_error(self, message: str):
        self._enqueue({"type": "error", "message": message})
        self._flush()

    def send_custom(self, message: str):
        self._enqueue({"type": "custom", "message": message})
        self._flush()

    # ── Queue management ───────────────────────────────────────────────────────

    def _enqueue(self, item: Dict):
        item["queued_at"] = time.time()
        self._queue.append(item)

    def _flush(self):
        """Send all queued messages, respecting rate limits."""
        while self._queue:
            now = time.time()
            elapsed = now - self._last_sent
            if elapsed < self._MIN_INTERVAL:
                time.sleep(self._MIN_INTERVAL - elapsed)

            item = self._queue.popleft()
            try:
                self._dispatch(item)
            except Exception as exc:
                logger.error(f"AlertManager dispatch error: {exc}")
            self._last_sent = time.time()

    def _dispatch(self, item: Dict):
        t = item["type"]
        if t == "trade_placed":
            self.tg.send_trade_placed(item["signal"], item["order_id"], item["qty"])
        elif t == "trade_exit":
            self.tg.send_trade_exit(item["trade"])
        elif t == "daily_report":
            self.tg.send_daily_report(item["stats"])
        elif t == "delivery_hint":
            self.tg.send_delivery_hint(item["hint"])
        elif t == "error":
            self.tg.send_error_alert(item["message"])
        elif t == "custom":
            self.tg.send_message(item["message"])
        else:
            logger.warning(f"Unknown alert type: {t}")

    # ── Daily report helper ────────────────────────────────────────────────────

    def send_end_of_day_report(self, portfolio):
        """Compile and send end-of-day performance summary."""
        if portfolio is None:
            return
        stats = portfolio.summary()
        logger.info(f"EOD Report: {stats}")
        self.send_daily_report(stats)
