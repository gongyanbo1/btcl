"""Numbers only. No return promises."""

from __future__ import annotations

import math

import pandas as pd

from crypto_trend_lab.broker import Trade


def _safe_div(a: float, b: float) -> float:
    if b == 0:
        return float("nan")
    return a / b


def max_drawdown(equity: pd.Series) -> float:
    if equity.empty:
        return float("nan")
    peak = equity.cummax()
    dd = equity / peak - 1.0
    return float(dd.min())


def sharpe(equity: pd.Series, periods_per_year: float) -> float:
    """Annualized Sharpe of simple returns, rf=0. Not a return promise."""
    if equity.empty or len(equity) < 3:
        return float("nan")
    rets = equity.astype(float).pct_change().dropna()
    if len(rets) < 2:
        return float("nan")
    sd = float(rets.std(ddof=1))
    if sd == 0 or not math.isfinite(sd):
        return float("nan")
    mean = float(rets.mean())
    if not math.isfinite(mean) or periods_per_year <= 0:
        return float("nan")
    return float(mean / sd * math.sqrt(periods_per_year))


def cagr(equity: pd.Series) -> float:
    if equity.empty or len(equity) < 2:
        return float("nan")
    start = float(equity.iloc[0])
    end = float(equity.iloc[-1])
    if start <= 0 or end <= 0:
        return float("nan")
    idx = pd.to_datetime(equity.index)
    days = (idx[-1] - idx[0]).total_seconds() / 86400.0
    if days <= 0:
        return float("nan")
    return float((end / start) ** (365.25 / days) - 1.0)


def trade_metrics(trades: list[Trade]) -> dict[str, float]:
    n = len(trades)
    if n == 0:
        return {
            "cagr": float("nan"),
            "max_dd": float("nan"),
            "trade_count": 0,
            "win_rate": float("nan"),
            "profit_factor": float("nan"),
            "avg_trade": float("nan"),
        }
    pnls = [t.pnl for t in trades]
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p < 0]
    win_rate = len(wins) / n
    profit_factor = _safe_div(sum(wins), abs(sum(losses))) if losses else (math.inf if wins else float("nan"))
    avg_trade = sum(pnls) / n
    return {
        "cagr": float("nan"),
        "max_dd": float("nan"),
        "trade_count": float(n),
        "win_rate": float(win_rate),
        "profit_factor": float(profit_factor) if profit_factor != math.inf else float("inf"),
        "avg_trade": float(avg_trade),
    }


def metrics_for_split(
    equity_df: pd.DataFrame,
    trades: list[Trade],
    split: str,
    equity_col: str = "trend_equity",
) -> dict[str, float]:
    if split == "combined":
        eq = equity_df
        tr = trades
    else:
        eq = equity_df[equity_df["split"] == split] if not equity_df.empty else equity_df
        tr = [t for t in trades if t.split == split]
    m = trade_metrics(tr)
    if eq is not None and not eq.empty and equity_col in eq.columns:
        series = eq.set_index("timestamp")[equity_col].astype(float)
        m["cagr"] = cagr(series)
        m["max_dd"] = max_drawdown(series)
    return m


def per_symbol_contribution(trades: list[Trade]) -> pd.DataFrame:
    if not trades:
        return pd.DataFrame(
            columns=["symbol", "trade_count", "total_pnl", "fees", "funding", "win_rate"]
        )
    rows = []
    symbols = sorted({t.symbol for t in trades})
    for sym in symbols:
        subset = [t for t in trades if t.symbol == sym]
        pnls = [t.pnl for t in subset]
        wins = sum(1 for p in pnls if p > 0)
        rows.append(
            {
                "symbol": sym,
                "trade_count": len(subset),
                "total_pnl": sum(pnls),
                "fees": sum(t.fees for t in subset),
                "funding": sum(t.funding for t in subset),
                "win_rate": wins / len(subset) if subset else float("nan"),
            }
        )
    return pd.DataFrame(rows)
