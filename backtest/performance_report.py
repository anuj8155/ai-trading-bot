"""
backtest/performance_report.py
Generate performance metrics, equity curve, and summary report from backtest results.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional

from loguru import logger

import config


def calculate_sharpe(pnls: List[float], risk_free_daily: float = 0.0) -> float:
    """Annualised Sharpe ratio from a list of per-trade P&L values."""
    if len(pnls) < 2:
        return 0.0
    import numpy as np
    arr = [p - risk_free_daily for p in pnls]
    mean = sum(arr) / len(arr)
    std = float(np.std(arr, ddof=1))
    if std == 0:
        return 0.0
    return round(mean / std * (252 ** 0.5), 3)


def generate_report(result_dict: Dict, save_path: Optional[str] = None) -> str:
    """
    Generate a human-readable text performance report.
    Optionally saves to *save_path*.
    Returns the report string.
    """
    r = result_dict
    trades = r.get("trades", [])
    pnls = [t["pnl"] for t in trades]

    sharpe = calculate_sharpe(pnls)
    max_dd = _calculate_max_drawdown(pnls)

    lines = [
        "=" * 60,
        f"  BACKTEST PERFORMANCE REPORT — {r.get('symbol', 'PORTFOLIO')}",
        f"  Period: {r.get('period', 'N/A')}",
        "=" * 60,
        f"  Total Trades   : {r['total_trades']}",
        f"  Wins           : {r['wins']}",
        f"  Losses         : {r['losses']}",
        f"  Win Rate       : {r['win_rate']:.2f}%",
        f"  Total P&L      : ₹{r['total_pnl']:.2f}",
        f"  Avg Profit     : ₹{r['avg_profit']:.2f}",
        f"  Avg Loss       : ₹{r['avg_loss']:.2f}",
        f"  Max Drawdown   : ₹{max_dd:.2f}",
        f"  Sharpe Ratio   : {sharpe}",
        "=" * 60,
    ]
    report = "\n".join(lines)

    if save_path:
        Path(save_path).write_text(report)
        logger.info(f"Performance report saved to {save_path}")

    return report


def plot_equity_curve(
    result_dict: Dict,
    save_path: Optional[str] = None,
) -> Optional[str]:
    """
    Generate and save an equity curve chart as PNG.
    Returns the path to the saved file.
    """
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        trades = result_dict.get("trades", [])
        if not trades:
            return None

        cumulative = []
        running = 0.0
        for t in trades:
            running += t["pnl"]
            cumulative.append(running)

        fig, ax = plt.subplots(figsize=(12, 5))
        ax.plot(cumulative, color="green" if cumulative[-1] >= 0 else "red", linewidth=1.5)
        ax.axhline(0, color="gray", linestyle="--", linewidth=0.8)
        ax.fill_between(range(len(cumulative)), cumulative, 0,
                        where=[v >= 0 for v in cumulative], alpha=0.2, color="green")
        ax.fill_between(range(len(cumulative)), cumulative, 0,
                        where=[v < 0 for v in cumulative], alpha=0.2, color="red")
        ax.set_title(f"Equity Curve — {result_dict.get('symbol', 'Portfolio')}")
        ax.set_xlabel("Trade #")
        ax.set_ylabel("Cumulative P&L (₹)")
        plt.tight_layout()

        save_path = save_path or str(config.DATA_DIR / "equity_curve.png")
        fig.savefig(save_path, dpi=100)
        plt.close(fig)
        logger.info(f"Equity curve saved to {save_path}")
        return save_path
    except Exception as exc:
        logger.error(f"plot_equity_curve: {exc}")
        return None


def _calculate_max_drawdown(pnls: List[float]) -> float:
    if not pnls:
        return 0.0
    peak = 0.0
    max_dd = 0.0
    cumulative = 0.0
    for p in pnls:
        cumulative += p
        if cumulative > peak:
            peak = cumulative
        dd = peak - cumulative
        if dd > max_dd:
            max_dd = dd
    return round(max_dd, 2)


def aggregate_watchlist_results(results: List[Dict]) -> Dict:
    """Aggregate results from a full watchlist backtest."""
    if not results:
        return {}
    total_trades = sum(r["total_trades"] for r in results)
    total_pnl = sum(r["total_pnl"] for r in results)
    wins = sum(r["wins"] for r in results)
    all_pnls = [t["pnl"] for r in results for t in r.get("trades", [])]

    return {
        "symbols": len(results),
        "total_trades": total_trades,
        "total_pnl": round(total_pnl, 2),
        "win_rate": round(wins / max(1, total_trades) * 100, 2),
        "sharpe_ratio": calculate_sharpe(all_pnls),
        "max_drawdown": _calculate_max_drawdown(all_pnls),
    }
