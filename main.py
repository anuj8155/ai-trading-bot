"""
main.py
Main entry point — orchestrates all modules.
Handles: login → market hours → scan → signal → trade → monitor → square-off → report → repeat.
"""

from __future__ import annotations

import json
import signal as _signal
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

import pytz
import schedule
from loguru import logger

import config

# ── Logging setup ─────────────────────────────────────────────────────────────
logger.remove()
logger.add(sys.stdout, level=config.LOG_LEVEL, colorize=True,
           format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | {message}")
logger.add(str(config.LOG_FILE), rotation=config.LOG_ROTATION,
           retention=config.LOG_RETENTION, level="DEBUG",
           format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{line} | {message}")


# ── Lazy imports to avoid startup failures when packages are missing ───────────
def _import_modules():
    from trading.angel_one_broker import AngelOneBroker
    from trading.risk_manager import RiskManager
    from trading.order_manager import OrderManager
    from trading.portfolio_tracker import PortfolioTracker
    from alerts.telegram_bot import TelegramBot
    from alerts.alert_manager import AlertManager
    from strategies.intraday_strategy import IntradayStrategy
    from strategies.delivery_hint import scan_delivery_hints
    from strategies.strategy_selector import get_strategy_params
    from data import market_data
    from backtest.backtester import Backtester
    from backtest.performance_report import generate_report, plot_equity_curve
    return (
        AngelOneBroker, RiskManager, OrderManager, PortfolioTracker,
        TelegramBot, AlertManager, IntradayStrategy, scan_delivery_hints,
        get_strategy_params, market_data, Backtester, generate_report, plot_equity_curve
    )


class TradingBot:
    """Main trading bot orchestrator."""

    def __init__(self):
        self._tz = pytz.timezone(config.TIMEZONE)
        self._running = False
        self._status_file = config.DATA_DIR / "bot_status.json"
        self._signals_file = config.DATA_DIR / "latest_signals.json"
        self._hints_file = config.DATA_DIR / "delivery_hints.json"

        (
            AngelOneBroker, RiskManager, OrderManager, PortfolioTracker,
            TelegramBot, AlertManager, IntradayStrategy, self._scan_hints,
            self._get_strategy_params, self._market_data, Backtester,
            self._gen_report, self._plot_equity
        ) = _import_modules()

        self.broker = AngelOneBroker()
        self.risk = RiskManager()
        self.portfolio = PortfolioTracker()
        self.telegram = TelegramBot()
        self.alerts = AlertManager(self.telegram)

        instruments_df = None

        self.order_manager = OrderManager(self.broker, self.risk)
        self.strategy = IntradayStrategy(
            broker=self.broker,
            order_manager=self.order_manager,
            risk_manager=self.risk,
            alert_manager=self.alerts,
            portfolio_tracker=self.portfolio,
            instruments_df=instruments_df,
        )

    # ── Startup ────────────────────────────────────────────────────────────────

    def start(self):
        """Authenticate and start the main loop."""
        logger.info("=" * 60)
        logger.info("  🤖 AI Trading Bot starting up")
        logger.info(f"  Capital: ₹{config.CAPITAL:,.0f} | Risk/trade: {config.RISK_PER_TRADE*100:.0f}%")
        logger.info("=" * 60)

        if not self._login():
            logger.error("Failed to login — exiting")
            sys.exit(1)

        # Load instrument list (needed for Angel One tokens)
        try:
            instruments_df = self._market_data.load_instrument_list(self.broker)
            self.strategy.instruments_df = instruments_df
        except Exception as exc:
            logger.warning(f"Could not load instrument list: {exc}")

        self.risk.reset_daily_stats()
        self._running = True
        self.alerts.send_custom("🤖 AI Trading Bot started successfully!")

        # ── Scheduled tasks ────────────────────────────────────────────────────
        schedule.every(config.SCAN_INTERVAL).seconds.do(self._run_cycle)
        schedule.every().day.at("09:15").do(self._morning_setup)
        schedule.every().day.at("15:15").do(self._square_off)
        schedule.every().day.at("15:30").do(self._end_of_day_report)

        # ── Register shutdown handlers ────────────────────────────────────────
        _signal.signal(_signal.SIGINT, self._shutdown)
        _signal.signal(_signal.SIGTERM, self._shutdown)

        logger.info("Entering main loop…")
        while self._running:
            try:
                schedule.run_pending()
                time.sleep(1)
            except Exception as exc:
                logger.error(f"Main loop error: {exc}")
                self.alerts.send_error(str(exc))
                time.sleep(10)

    def _login(self, retries: int = 3) -> bool:
        for i in range(retries):
            if self.broker.login():
                return True
            wait = 2 ** i * 5
            logger.warning(f"Login attempt {i+1} failed. Retrying in {wait}s")
            time.sleep(wait)
        return False

    # ── Cycle ─────────────────────────────────────────────────────────────────

    def _run_cycle(self):
        """One full scan-trade-monitor cycle."""
        now = datetime.now(self._tz)
        if not self.risk.is_market_open():
            logger.debug("Market closed — skipping cycle")
            return

        try:
            self.strategy.run_cycle()

            # Collect latest signals for dashboard
            signals = [
                s for s in (
                    self.strategy._analyse_stock(sym)
                    for sym in config.WATCHLIST[:config.DASHBOARD_PREVIEW_COUNT]
                )
                if s is not None
            ]
            self._save_signals(signals)

            # Check delivery hints
            hints = self._scan_hints(config.WATCHLIST, signals)
            if hints:
                self._save_hints(hints)
                for hint in hints:
                    self.alerts.send_delivery_hint_alert(hint)

            # Update status file for dashboard
            self._update_status()

        except Exception as exc:
            logger.error(f"Cycle error: {exc}")
            self.alerts.send_error(f"Cycle error: {exc}")

    def _morning_setup(self):
        """Reset daily stats and re-authenticate at market open."""
        logger.info("🌅 Morning setup…")
        self.risk.reset_daily_stats()
        if not self.broker.ensure_session():
            self._login()
        # Detect market condition and log strategy
        strategy_params = self._get_strategy_params()
        logger.info(f"Market condition: {strategy_params['market_condition']}")
        self.alerts.send_custom(
            f"🌅 Market open! Condition: <b>{strategy_params['market_condition']}</b>\n"
            f"Strategy: {strategy_params['description']}"
        )

    def _square_off(self):
        """Auto square-off all intraday positions at 15:15 IST."""
        logger.warning("⏰ Square-off time — closing all positions")
        closed = self.order_manager.square_off_all()
        for trade in closed:
            self.portfolio.record_trade(trade)
            self.alerts.send_exit_alert(trade)

    def _end_of_day_report(self):
        """Send EOD performance summary."""
        self.alerts.send_end_of_day_report(self.portfolio)
        # Plot and save equity curve
        results = [{"trades": self.portfolio.recent_trades(100), "symbol": "Portfolio", "period": "today"}]
        if results[0]["trades"]:
            from backtest.performance_report import plot_equity_curve
            plot_equity_curve(results[0])

    # ── State persistence ─────────────────────────────────────────────────────

    def _save_signals(self, signals: list):
        try:
            with open(self._signals_file, "w") as f:
                json.dump(signals, f, default=str, indent=2)
        except Exception as exc:
            logger.debug(f"_save_signals: {exc}")

    def _save_hints(self, hints: list):
        try:
            with open(self._hints_file, "w") as f:
                json.dump(hints, f, default=str, indent=2)
        except Exception as exc:
            logger.debug(f"_save_hints: {exc}")

    def _update_status(self):
        status = {
            "status": "Running" if self._running else "Stopped",
            "last_scan": datetime.now(self._tz).isoformat(),
            "open_positions": len(self.order_manager.get_open_positions()),
            "positions": self.order_manager.get_open_positions(),
            "risk_summary": self.risk.summary(),
            "watchlist_size": len(config.WATCHLIST),
        }
        try:
            with open(self._status_file, "w") as f:
                json.dump(status, f, default=str, indent=2)
        except Exception as exc:
            logger.debug(f"_update_status: {exc}")

    # ── Shutdown ──────────────────────────────────────────────────────────────

    def _shutdown(self, signum=None, frame=None):
        logger.info("Shutdown signal received — stopping bot gracefully")
        self._running = False
        self._square_off()
        self._end_of_day_report()
        self.alerts.send_custom("🛑 AI Trading Bot stopped.")
        logger.info("Bot stopped cleanly")
        sys.exit(0)


# ── CLI entry point ────────────────────────────────────────────────────────────

def main():
    import argparse
    parser = argparse.ArgumentParser(description="AI Intraday Trading Bot")
    parser.add_argument(
        "--mode",
        choices=["live", "backtest", "dashboard"],
        default="live",
        help="Run mode: live trading | backtest | launch dashboard",
    )
    parser.add_argument("--symbol", default=None, help="Symbol for backtest")
    parser.add_argument("--days", type=int, default=90, help="Lookback days for backtest")
    args = parser.parse_args()

    if args.mode == "dashboard":
        import subprocess, os
        dashboard_path = Path(__file__).parent / "dashboard" / "app.py"
        subprocess.run(["streamlit", "run", str(dashboard_path)], check=True)

    elif args.mode == "backtest":
        from backtest.backtester import Backtester
        from backtest.performance_report import generate_report, plot_equity_curve

        bt = Backtester()
        symbol = args.symbol or config.WATCHLIST[0]
        result = bt.run(symbol, lookback_days=args.days)
        result_dict = result.to_dict()
        print(generate_report(result_dict))
        plot_equity_curve(result_dict)

    else:  # live
        bot = TradingBot()
        bot.start()


if __name__ == "__main__":
    main()
