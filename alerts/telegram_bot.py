"""
alerts/telegram_bot.py
Telegram bot for trade alerts, daily reports, and bot control commands.
Uses python-telegram-bot v20+ (async).
"""

from __future__ import annotations

import asyncio
from typing import Optional

from loguru import logger

import config


class TelegramBot:
    """Send messages and handle commands via Telegram Bot API."""

    def __init__(
        self,
        token: Optional[str] = None,
        chat_id: Optional[str] = None,
    ):
        self.token = token or config.TELEGRAM_BOT_TOKEN
        self.chat_id = chat_id or config.TELEGRAM_CHAT_ID
        self._app = None

    # ── Low-level message sender ───────────────────────────────────────────────

    def send_message(self, text: str, parse_mode: str = "HTML") -> bool:
        """Send a text message synchronously (wraps async call)."""
        if not self.token or not self.chat_id:
            logger.warning("Telegram not configured — skipping message")
            return False
        try:
            return asyncio.run(self._async_send(text, parse_mode))
        except RuntimeError:
            # Already inside an event loop
            loop = asyncio.get_event_loop()
            future = asyncio.ensure_future(self._async_send(text, parse_mode))
            return loop.run_until_complete(future)
        except Exception as exc:
            logger.error(f"Telegram send_message: {exc}")
            return False

    async def _async_send(self, text: str, parse_mode: str = "HTML") -> bool:
        try:
            from telegram import Bot  # type: ignore
            bot = Bot(token=self.token)
            await bot.send_message(
                chat_id=self.chat_id,
                text=text,
                parse_mode=parse_mode,
            )
            return True
        except Exception as exc:
            logger.error(f"Telegram async send: {exc}")
            return False

    # ── Formatted alert helpers ────────────────────────────────────────────────

    def send_trade_placed(self, signal: dict, order_id: str, qty: int):
        action_emoji = "🟢" if signal["action"] == "BUY" else "🔴"
        text = (
            f"{action_emoji} <b>TRADE PLACED</b>\n"
            f"📊 Stock: <b>{signal['stock']}</b>\n"
            f"📌 Action: {signal['action']}\n"
            f"💰 Entry: ₹{signal['entry_price']}\n"
            f"🛑 Stop-Loss: ₹{signal['stop_loss']}\n"
            f"🎯 Target: ₹{signal['target_price']}\n"
            f"📦 Qty: {qty}\n"
            f"🔮 Confidence: {signal['confidence']:.0f}%\n"
            f"🧠 Reasoning: {signal.get('reasoning', '')[:150]}\n"
            f"🆔 Order ID: {order_id}"
        )
        self.send_message(text)

    def send_trade_exit(self, trade: dict):
        emoji = "✅" if trade.get("pnl", 0) >= 0 else "❌"
        text = (
            f"{emoji} <b>TRADE CLOSED</b>\n"
            f"📊 Stock: <b>{trade['symbol']}</b>\n"
            f"📌 Exit reason: {trade.get('exit_reason', 'N/A')}\n"
            f"💰 Entry: ₹{trade['entry_price']} → Exit: ₹{trade.get('exit_price', 'N/A')}\n"
            f"📈 P&amp;L: ₹{trade.get('pnl', 0):.2f}"
        )
        self.send_message(text)

    def send_daily_report(self, stats: dict):
        text = (
            "📊 <b>DAILY REPORT</b>\n"
            f"💰 Total P&amp;L: ₹{stats.get('daily_pnl', 0):.2f}\n"
            f"🏆 Win Rate: {stats.get('win_rate', 0):.1f}%\n"
            f"📈 Total Trades: {stats.get('total_trades', 0)}\n"
            f"⬆️ Avg Profit: ₹{stats.get('average_profit', 0):.2f}\n"
            f"⬇️ Avg Loss: ₹{stats.get('average_loss', 0):.2f}\n"
            f"📉 Max Drawdown: ₹{stats.get('max_drawdown', 0):.2f}"
        )
        self.send_message(text)

    def send_delivery_hint(self, hint: dict):
        text = (
            f"💡 <b>DELIVERY HINT</b>\n"
            f"📊 Stock: <b>{hint['symbol']}</b>\n"
            f"📝 {hint.get('message', '')}\n"
            f"🔮 Confidence: {hint.get('confidence', 0):.0f}%"
        )
        self.send_message(text)

    def send_error_alert(self, error_msg: str):
        self.send_message(f"⚠️ <b>BOT ERROR</b>\n{error_msg[:300]}")

    # ── Command handlers (for polling mode) ───────────────────────────────────

    def start_polling(self, strategy=None, portfolio=None, risk_manager=None):
        """Start the bot in polling mode to handle /commands."""
        if not self.token:
            logger.warning("Telegram token not set — bot polling disabled")
            return
        try:
            from telegram.ext import Application, CommandHandler  # type: ignore

            app = Application.builder().token(self.token).build()

            async def cmd_status(update, context):
                if strategy:
                    st = strategy.get_status()
                    msg = (
                        f"🤖 <b>Bot Status</b>\n"
                        f"Open Trades: {st['open_positions']}\n"
                        f"Trading Hours: {st['risk_summary']['trading_hours']}"
                    )
                else:
                    msg = "🤖 Bot is running"
                await update.message.reply_text(msg, parse_mode="HTML")

            async def cmd_pnl(update, context):
                if portfolio:
                    s = portfolio.summary()
                    msg = (
                        f"💰 <b>P&amp;L Summary</b>\n"
                        f"Daily: ₹{s['daily_pnl']}\n"
                        f"Total: ₹{s['total_pnl']}\n"
                        f"Win Rate: {s['win_rate']}%"
                    )
                else:
                    msg = "No portfolio data"
                await update.message.reply_text(msg, parse_mode="HTML")

            async def cmd_positions(update, context):
                if strategy:
                    positions = strategy.om.get_open_positions()
                    if positions:
                        lines = [f"• {p['symbol']}: {p['side']} {p['qty']} @ ₹{p['entry_price']}" for p in positions]
                        msg = "📌 <b>Open Positions</b>\n" + "\n".join(lines)
                    else:
                        msg = "No open positions"
                else:
                    msg = "Strategy not available"
                await update.message.reply_text(msg, parse_mode="HTML")

            app.add_handler(CommandHandler("status", cmd_status))
            app.add_handler(CommandHandler("pnl", cmd_pnl))
            app.add_handler(CommandHandler("positions", cmd_positions))
            app.run_polling()
        except Exception as exc:
            logger.error(f"Telegram polling failed: {exc}")
