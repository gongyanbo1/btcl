"""Entry gates: 200 daily bars and $200M 30d perp quote volume."""

from __future__ import annotations

import pandas as pd


def _utc(ts: pd.Timestamp) -> pd.Timestamp:
    t = pd.Timestamp(ts)
    if t.tzinfo is None:
        return t.tz_localize("UTC")
    return t.tz_convert("UTC")


def completed_daily(daily: pd.DataFrame, decision_time: pd.Timestamp) -> pd.DataFrame:
    """Daily bars whose close_time <= decision_time (no in-progress candle)."""
    if daily.empty:
        return daily
    ts = pd.to_datetime(daily["timestamp"], utc=True)
    close_time = ts + pd.Timedelta(days=1)
    return daily.loc[close_time <= _utc(decision_time)]


def daily_bar_count(daily: pd.DataFrame, asof: pd.Timestamp) -> int:
    return int(len(completed_daily(daily, asof)))


def quote_volume_30d(daily: pd.DataFrame, asof: pd.Timestamp) -> float:
    """Sum quote_volume of completed daily bars with close in (asof-30d, asof]."""
    done = completed_daily(daily, asof)
    if done.empty or "quote_volume" not in done.columns:
        return 0.0
    ts = pd.to_datetime(done["timestamp"], utc=True)
    close_time = ts + pd.Timedelta(days=1)
    start = _utc(asof) - pd.Timedelta(days=30)
    mask = (close_time > start) & (close_time <= _utc(asof))
    return float(done.loc[mask, "quote_volume"].sum())


def is_eligible(
    daily: pd.DataFrame,
    asof: pd.Timestamp,
    min_daily_bars: int,
    min_30d_quote_volume_usd: float,
) -> tuple[bool, str]:
    n = daily_bar_count(daily, asof)
    if n < min_daily_bars:
        return False, f"min_daily_bars:{n}<{min_daily_bars}"
    qv = quote_volume_30d(daily, asof)
    if qv < min_30d_quote_volume_usd:
        return False, f"min_30d_quote_volume:{qv}<{min_30d_quote_volume_usd}"
    return True, "ok"
