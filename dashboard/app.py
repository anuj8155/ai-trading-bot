"""
dashboard/app.py
Streamlit web dashboard for the AI Trading Bot.
Auto-refreshes every 30 seconds.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

# ── Streamlit page config must be the very first Streamlit call ───────────────
import streamlit as st

st.set_page_config(
    page_title="🤖 AI Trading Bot",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)

sys.path.insert(0, str(Path(__file__).parent.parent))

import config
from trading.portfolio_tracker import PortfolioTracker

# ── Auto-refresh ──────────────────────────────────────────────────────────────
REFRESH_INTERVAL = 30  # seconds
st_autorefresh = st.empty()


def _load_signals() -> list:
    """Try to load the latest signals from shared state file."""
    signals_file = config.DATA_DIR / "latest_signals.json"
    if signals_file.exists():
        try:
            with open(signals_file) as f:
                return json.load(f)
        except Exception:
            pass
    return []


def _load_status() -> dict:
    """Try to load bot status from shared state file."""
    status_file = config.DATA_DIR / "bot_status.json"
    if status_file.exists():
        try:
            with open(status_file) as f:
                return json.load(f)
        except Exception:
            pass
    return {}


# ── Main dashboard ─────────────────────────────────────────────────────────────

def main():
    st.title("🤖 AI Intraday Trading Bot — Dashboard")

    portfolio = PortfolioTracker()
    stats = portfolio.summary()
    status = _load_status()
    signals = _load_signals()

    # ── Header KPIs ───────────────────────────────────────────────────────────
    col1, col2, col3, col4, col5 = st.columns(5)
    col1.metric("💰 Daily P&L", f"₹{stats['daily_pnl']:,.2f}")
    col2.metric("📈 Win Rate", f"{stats['win_rate']:.1f}%")
    col3.metric("🔢 Total Trades", stats["total_trades"])
    col4.metric("📦 Open Positions", status.get("open_positions", 0))
    col5.metric("🔮 Capital", f"₹{config.CAPITAL:,.0f}")

    st.divider()

    # ── Row 2: Risk & Performance ─────────────────────────────────────────────
    col_a, col_b, col_c = st.columns(3)
    with col_a:
        st.subheader("📊 Performance Summary")
        st.json({
            "Total P&L": f"₹{stats['total_pnl']:,.2f}",
            "Monthly P&L": f"₹{stats['monthly_pnl']:,.2f}",
            "Weekly P&L": f"₹{stats['weekly_pnl']:,.2f}",
            "Avg Profit": f"₹{stats['average_profit']:,.2f}",
            "Avg Loss": f"₹{stats['average_loss']:,.2f}",
            "Max Drawdown": f"₹{stats['max_drawdown']:,.2f}",
        })

    with col_b:
        st.subheader("⚠️ Risk Monitor")
        risk_summary = status.get("risk_summary", {})
        st.json({
            "Daily Loss %": f"{risk_summary.get('daily_loss_pct', 0):.2f}%",
            "Open Trades": risk_summary.get("open_trades", 0),
            "Remaining Budget": f"₹{risk_summary.get('remaining_risk_budget', 0):,.2f}",
            "Trading Hours": "✅" if risk_summary.get("trading_hours") else "❌",
            "Square-Off": "⚠️ YES" if risk_summary.get("square_off_time") else "No",
        })

    with col_c:
        st.subheader("🤖 Bot Status")
        st.json({
            "Status": status.get("status", "Unknown"),
            "Last Scan": status.get("last_scan", "N/A"),
            "Market Condition": status.get("market_condition", "N/A"),
            "Watchlist Size": status.get("watchlist_size", len(config.WATCHLIST)),
        })

    st.divider()

    # ── AI Signals ────────────────────────────────────────────────────────────
    st.subheader("🔮 Latest AI Signals")
    if signals:
        import pandas as pd
        signal_rows = []
        for s in signals:
            signal_rows.append({
                "Stock": s.get("stock", ""),
                "Action": s.get("action", ""),
                "Entry ₹": s.get("entry_price", ""),
                "SL ₹": s.get("stop_loss", ""),
                "Target ₹": s.get("target_price", ""),
                "Confidence": f"{s.get('confidence', 0):.0f}%",
                "Delivery Hint": "💡 Yes" if s.get("delivery_hint") else "No",
            })
        st.dataframe(pd.DataFrame(signal_rows), use_container_width=True)
    else:
        st.info("No signals generated yet. Bot will scan stocks during market hours.")

    st.divider()

    # ── Active Positions ──────────────────────────────────────────────────────
    st.subheader("📌 Active Positions")
    positions = status.get("positions", [])
    if positions:
        import pandas as pd
        st.dataframe(pd.DataFrame(positions), use_container_width=True)
    else:
        st.info("No open positions.")

    st.divider()

    # ── Delivery Hints ────────────────────────────────────────────────────────
    hints_file = config.DATA_DIR / "delivery_hints.json"
    if hints_file.exists():
        try:
            with open(hints_file) as f:
                hints = json.load(f)
            if hints:
                st.subheader("💡 Delivery Hold Hints")
                for h in hints:
                    st.success(h.get("message", str(h)))
        except Exception:
            pass

    st.divider()

    # ── Equity Curve ──────────────────────────────────────────────────────────
    eq_curve = config.DATA_DIR / "equity_curve.png"
    if eq_curve.exists():
        st.subheader("📉 Equity Curve")
        st.image(str(eq_curve), use_column_width=True)

    st.divider()

    # ── Trade History ─────────────────────────────────────────────────────────
    st.subheader("📋 Trade History")
    recent = portfolio.recent_trades(50)
    if recent:
        import pandas as pd
        cols = ["symbol", "side", "entry_price", "exit_price", "qty", "pnl", "exit_reason", "recorded_at"]
        df = pd.DataFrame(recent)
        display_cols = [c for c in cols if c in df.columns]
        st.dataframe(df[display_cols], use_container_width=True)

        if st.button("📥 Export to CSV"):
            path = portfolio.export_csv()
            st.success(f"Exported to {path}")
    else:
        st.info("No trade history yet.")

    # ── Auto-refresh ──────────────────────────────────────────────────────────
    st.caption(f"⏱ Auto-refreshing every {REFRESH_INTERVAL}s | Last update: {time.strftime('%H:%M:%S')}")
    # Use st.rerun with a small delay via query params to avoid blocking the UI thread
    import streamlit.components.v1 as components
    components.html(
        f"<script>setTimeout(function(){{window.location.reload();}}, {REFRESH_INTERVAL * 1000});</script>",
        height=0,
    )


if __name__ == "__main__":
    main()
