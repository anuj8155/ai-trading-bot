"""
trading/risk_manager.py
Enforce strict trading risk rules:
  - Max 2 % capital risk per trade
  - Max 3 simultaneous open trades
  - Daily loss limit 5 %
  - Minimum 1:2 R:R ratio
  - No trades before 9:30 AM or after 2:30 PM IST
  - Every trade MUST have a stop-loss
"""

from __future__ import annotations

from datetime import datetime
from typing import Dict, Optional, Tuple

import pytz
from loguru import logger

import config


class RiskManager:
    def __init__(self, capital: float = config.CAPITAL):
        self.capital = capital
        self.daily_pnl: float = 0.0
        self.open_trades: int = 0
        self._tz = pytz.timezone(config.TIMEZONE)

    # ── Core gate-keeper ──────────────────────────────────────────────────────

    def can_take_trade(
        self,
        entry: float,
        stop_loss: float,
        target: float,
    ) -> Tuple[bool, str]:
        """
        Check all risk rules.
        Returns (True, "OK") or (False, "<reason>").
        """
        now = self._ist_now()

        # Trading hours
        open_time = now.replace(hour=9, minute=30, second=0, microsecond=0)
        close_time = now.replace(hour=14, minute=30, second=0, microsecond=0)
        if now < open_time:
            return False, "Market not open yet (before 09:30 IST)"
        if now > close_time:
            return False, "No new trades after 14:30 IST"

        # Max open trades
        if self.open_trades >= config.MAX_OPEN_TRADES:
            return False, f"Max open trades reached ({config.MAX_OPEN_TRADES})"

        # Daily loss limit
        daily_loss_limit = self.capital * config.MAX_DAILY_LOSS
        if self.daily_pnl <= -daily_loss_limit:
            return False, f"Daily loss limit hit (₹{-self.daily_pnl:.2f} lost)"

        # Stop-loss must exist
        if stop_loss == 0 or stop_loss == entry:
            return False, "Stop-loss not set"

        # Risk:Reward
        risk = abs(entry - stop_loss)
        reward = abs(target - entry)
        if risk == 0:
            return False, "Zero risk (entry == stop_loss)"
        if reward / risk < config.MIN_RISK_REWARD:
            return False, f"R:R {reward/risk:.2f} < minimum {config.MIN_RISK_REWARD}"

        # Capital at risk per trade
        max_risk_amount = self.capital * config.RISK_PER_TRADE
        qty = self.calculate_position_size(entry, stop_loss)
        trade_risk = qty * risk
        if trade_risk > max_risk_amount * (1 + config.RISK_TOLERANCE):
            return False, f"Trade risk ₹{trade_risk:.2f} exceeds max ₹{max_risk_amount:.2f}"

        return True, "OK"

    # ── Position sizing ────────────────────────────────────────────────────────

    def calculate_position_size(self, entry: float, stop_loss: float) -> int:
        """
        qty = (capital × risk_per_trade) / |entry − stop_loss|
        Returns minimum 1 share.
        """
        risk_per_share = abs(entry - stop_loss)
        if risk_per_share == 0:
            return 1
        max_risk = self.capital * config.RISK_PER_TRADE
        qty = int(max_risk / risk_per_share)
        return max(1, qty)

    # ── State updates ──────────────────────────────────────────────────────────

    def register_trade_open(self):
        self.open_trades += 1

    def register_trade_close(self, pnl: float):
        self.open_trades = max(0, self.open_trades - 1)
        self.daily_pnl += pnl
        logger.info(f"Trade closed. P&L: ₹{pnl:.2f} | Daily P&L: ₹{self.daily_pnl:.2f}")

    def reset_daily_stats(self):
        """Call at start of each trading day."""
        self.daily_pnl = 0.0
        self.open_trades = 0
        logger.info("Daily risk stats reset")

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _ist_now(self) -> datetime:
        return datetime.now(self._tz)

    def is_trading_hours(self) -> bool:
        now = self._ist_now()
        open_t = now.replace(hour=9, minute=30, second=0, microsecond=0)
        close_t = now.replace(hour=14, minute=30, second=0, microsecond=0)
        return open_t <= now <= close_t

    def is_square_off_time(self) -> bool:
        now = self._ist_now()
        sq_h, sq_m = map(int, config.SQUARE_OFF_TIME.split(":"))
        sq_time = now.replace(hour=sq_h, minute=sq_m, second=0, microsecond=0)
        return now >= sq_time

    def is_market_open(self) -> bool:
        now = self._ist_now()
        # Skip weekends
        if now.weekday() >= 5:
            return False
        open_t = now.replace(hour=9, minute=15, second=0, microsecond=0)
        close_t = now.replace(hour=15, minute=30, second=0, microsecond=0)
        return open_t <= now <= close_t

    def daily_loss_percentage(self) -> float:
        if self.capital == 0:
            return 0.0
        return abs(min(0, self.daily_pnl)) / self.capital * 100

    def remaining_risk_budget(self) -> float:
        """Remaining capital at risk today (₹)."""
        daily_loss_limit = self.capital * config.MAX_DAILY_LOSS
        return max(0.0, daily_loss_limit + self.daily_pnl)

    def summary(self) -> Dict:
        return {
            "capital": self.capital,
            "daily_pnl": round(self.daily_pnl, 2),
            "daily_loss_pct": round(self.daily_loss_percentage(), 2),
            "open_trades": self.open_trades,
            "remaining_risk_budget": round(self.remaining_risk_budget(), 2),
            "trading_hours": self.is_trading_hours(),
            "square_off_time": self.is_square_off_time(),
        }
