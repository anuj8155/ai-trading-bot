"""
trading/portfolio_tracker.py
Track holdings, open positions, and P&L.
Persists trade history to JSON and supports CSV export.
"""

from __future__ import annotations

import csv
import json
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

import pytz
from loguru import logger

import config


class PortfolioTracker:
    """Maintains trade history and calculates performance metrics."""

    def __init__(self, history_file: Optional[Path] = None):
        self.history_file = history_file or config.TRADE_HISTORY_FILE
        self._history: List[Dict] = self._load_history()
        self._tz = pytz.timezone(config.TIMEZONE)

    # ── Trade recording ────────────────────────────────────────────────────────

    def record_trade(self, trade: Dict):
        """Add a completed trade to history and persist to disk."""
        trade.setdefault("recorded_at", datetime.now(self._tz).isoformat())
        self._history.append(trade)
        self._save_history()
        logger.debug(f"Trade recorded: {trade.get('symbol')} P&L=₹{trade.get('pnl', 0):.2f}")

    # ── Metrics ────────────────────────────────────────────────────────────────

    def total_pnl(self) -> float:
        return sum(t.get("pnl", 0.0) for t in self._history)

    def win_rate(self) -> float:
        if not self._history:
            return 0.0
        wins = sum(1 for t in self._history if t.get("pnl", 0) > 0)
        return round(wins / len(self._history) * 100, 2)

    def average_profit(self) -> float:
        profits = [t["pnl"] for t in self._history if t.get("pnl", 0) > 0]
        return round(sum(profits) / len(profits), 2) if profits else 0.0

    def average_loss(self) -> float:
        losses = [t["pnl"] for t in self._history if t.get("pnl", 0) < 0]
        return round(sum(losses) / len(losses), 2) if losses else 0.0

    def max_drawdown(self) -> float:
        """Maximum peak-to-trough drawdown over all recorded trades."""
        if not self._history:
            return 0.0
        cumulative = 0.0
        peak = 0.0
        max_dd = 0.0
        for t in self._history:
            cumulative += t.get("pnl", 0.0)
            if cumulative > peak:
                peak = cumulative
            dd = peak - cumulative
            if dd > max_dd:
                max_dd = dd
        return round(max_dd, 2)

    def daily_pnl(self, date_str: Optional[str] = None) -> float:
        today = date_str or datetime.now(self._tz).strftime("%Y-%m-%d")
        return sum(
            t.get("pnl", 0.0)
            for t in self._history
            if str(t.get("recorded_at", "")).startswith(today)
        )

    def weekly_pnl(self) -> float:
        from datetime import timedelta
        cutoff = (datetime.now(self._tz) - timedelta(days=7)).isoformat()
        return sum(
            t.get("pnl", 0.0)
            for t in self._history
            if str(t.get("recorded_at", "")) >= cutoff
        )

    def monthly_pnl(self) -> float:
        month = datetime.now(self._tz).strftime("%Y-%m")
        return sum(
            t.get("pnl", 0.0)
            for t in self._history
            if str(t.get("recorded_at", "")).startswith(month)
        )

    def total_trades(self) -> int:
        return len(self._history)

    def summary(self) -> Dict:
        return {
            "total_trades": self.total_trades(),
            "total_pnl": round(self.total_pnl(), 2),
            "win_rate": self.win_rate(),
            "average_profit": self.average_profit(),
            "average_loss": self.average_loss(),
            "max_drawdown": self.max_drawdown(),
            "daily_pnl": round(self.daily_pnl(), 2),
            "weekly_pnl": round(self.weekly_pnl(), 2),
            "monthly_pnl": round(self.monthly_pnl(), 2),
        }

    def recent_trades(self, n: int = 20) -> List[Dict]:
        return self._history[-n:]

    # ── Export ─────────────────────────────────────────────────────────────────

    def export_csv(self, path: Optional[str] = None) -> str:
        export_path = path or str(config.DATA_DIR / "trade_history.csv")
        if not self._history:
            logger.warning("No trade history to export")
            return export_path
        keys = list(self._history[0].keys())
        with open(export_path, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(self._history)
        logger.info(f"Trade history exported to {export_path}")
        return export_path

    # ── Persistence ────────────────────────────────────────────────────────────

    def _load_history(self) -> List[Dict]:
        if self.history_file.exists():
            try:
                with open(self.history_file, "r") as f:
                    return json.load(f)
            except Exception as exc:
                logger.error(f"Failed to load trade history: {exc}")
        return []

    def _save_history(self):
        try:
            with open(self.history_file, "w") as f:
                json.dump(self._history, f, indent=2, default=str)
        except Exception as exc:
            logger.error(f"Failed to save trade history: {exc}")
