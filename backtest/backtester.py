"""
backtest/backtester.py
Simulate the intraday strategy on historical data to evaluate performance.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd
from loguru import logger

import config
from data import market_data, technical_indicators, chart_analyzer


class BacktestResult:
    """Container for backtest results."""

    def __init__(self, trades: List[Dict], symbol: str, period: str):
        self.trades = trades
        self.symbol = symbol
        self.period = period

    def to_dict(self) -> Dict:
        wins = [t for t in self.trades if t["pnl"] > 0]
        losses = [t for t in self.trades if t["pnl"] <= 0]
        total_pnl = sum(t["pnl"] for t in self.trades)
        return {
            "symbol": self.symbol,
            "period": self.period,
            "total_trades": len(self.trades),
            "wins": len(wins),
            "losses": len(losses),
            "win_rate": round(len(wins) / max(1, len(self.trades)) * 100, 2),
            "total_pnl": round(total_pnl, 2),
            "avg_profit": round(sum(t["pnl"] for t in wins) / max(1, len(wins)), 2),
            "avg_loss": round(sum(t["pnl"] for t in losses) / max(1, len(losses)), 2),
            "trades": self.trades,
        }


class Backtester:
    """
    Simulate the intraday strategy on historical OHLCV data.

    The backtester uses a simplified signal generation (technical indicators only,
    no live AI API calls) to make backtesting fast and reproducible.
    """

    def __init__(self, capital: float = config.CAPITAL):
        self.capital = capital

    def run(
        self,
        symbol: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        interval: str = "5m",
        lookback_days: int = 90,
    ) -> BacktestResult:
        """
        Run backtest for *symbol* over *lookback_days* of history.
        Returns a BacktestResult.
        """
        logger.info(f"Starting backtest for {symbol} ({lookback_days} days)")

        df = market_data.get_historical_data(
            symbol, interval=interval, n_candles=lookback_days * 78
        )  # ~78 5-min candles per day
        if df.empty:
            logger.warning(f"No data for {symbol} backtest")
            return BacktestResult([], symbol, f"{lookback_days}d")

        trades = self._simulate(df, symbol)
        logger.info(f"Backtest complete: {len(trades)} simulated trades for {symbol}")
        return BacktestResult(trades, symbol, f"{lookback_days}d")

    def _simulate(self, df: pd.DataFrame, symbol: str) -> List[Dict]:
        """Walk-forward simulation over candle data."""
        trades: List[Dict] = []
        warm_up = 60   # candles needed to compute all indicators
        open_trade: Optional[Dict] = None

        for i in range(warm_up, len(df)):
            window = df.iloc[:i + 1].copy()
            indicators = technical_indicators.calculate_all(window)
            if not indicators:
                continue

            close = float(df["Close"].iloc[i])
            atr = indicators.get("atr", close * 0.005)

            # ── Monitor open trade ─────────────────────────────────────────────
            if open_trade:
                pnl_side = 1 if open_trade["side"] == "BUY" else -1
                sl_hit = (close <= open_trade["sl"]) if open_trade["side"] == "BUY" else (close >= open_trade["sl"])
                tgt_hit = (close >= open_trade["target"]) if open_trade["side"] == "BUY" else (close <= open_trade["target"])

                if tgt_hit:
                    pnl = (open_trade["target"] - open_trade["entry"]) * pnl_side * open_trade["qty"]
                    trades.append({**open_trade, "exit": open_trade["target"], "exit_reason": "TARGET", "pnl": round(pnl, 2)})
                    open_trade = None
                elif sl_hit:
                    pnl = (open_trade["sl"] - open_trade["entry"]) * pnl_side * open_trade["qty"]
                    trades.append({**open_trade, "exit": open_trade["sl"], "exit_reason": "SL", "pnl": round(pnl, 2)})
                    open_trade = None
                continue

            # ── Entry conditions ───────────────────────────────────────────────
            direction = self._get_direction(indicators)
            if direction == "HOLD":
                continue

            entry = close
            if direction == "BUY":
                sl = round(entry - 1.5 * atr, 2)
                target = round(entry + 3.0 * atr, 2)
            else:
                sl = round(entry + 1.5 * atr, 2)
                target = round(entry - 3.0 * atr, 2)

            risk = abs(entry - sl)
            if risk == 0:
                continue
            qty = max(1, int(self.capital * config.RISK_PER_TRADE / risk))

            open_trade = {
                "symbol": symbol,
                "side": direction,
                "entry": entry,
                "sl": sl,
                "target": target,
                "qty": qty,
                "entry_candle": i,
                "entry_time": str(df.index[i]),
            }

        # Close any remaining open trade at last price
        if open_trade:
            last_price = float(df["Close"].iloc[-1])
            pnl_side = 1 if open_trade["side"] == "BUY" else -1
            pnl = (last_price - open_trade["entry"]) * pnl_side * open_trade["qty"]
            trades.append({**open_trade, "exit": last_price, "exit_reason": "EOD", "pnl": round(pnl, 2)})

        return trades

    def _get_direction(self, indicators: Dict) -> str:
        """Simplified technical-only direction logic for backtesting."""
        buy_votes = 0
        sell_votes = 0

        if indicators.get("macd_bullish_cross"):
            buy_votes += 2
        if indicators.get("macd_bearish_cross"):
            sell_votes += 2
        if indicators.get("price_above_vwap"):
            buy_votes += 1
        else:
            sell_votes += 1
        if indicators.get("ema_golden_cross"):
            buy_votes += 2
        if indicators.get("ema_death_cross"):
            sell_votes += 2
        if indicators.get("supertrend_bullish"):
            buy_votes += 2
        elif indicators.get("supertrend_bullish") is False:
            sell_votes += 2

        if buy_votes >= 3 and buy_votes > sell_votes:
            return "BUY"
        elif sell_votes >= 3 and sell_votes > buy_votes:
            return "SELL"
        return "HOLD"

    def run_watchlist(self, watchlist: Optional[List[str]] = None, **kwargs) -> List[Dict]:
        """Run backtest for all symbols in the watchlist."""
        watchlist = watchlist or config.WATCHLIST
        results = []
        for symbol in watchlist:
            try:
                result = self.run(symbol, **kwargs)
                results.append(result.to_dict())
            except Exception as exc:
                logger.error(f"Backtest failed for {symbol}: {exc}")
        return results
