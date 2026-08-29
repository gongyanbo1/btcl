"""Causal daily-regime, Donchian breakout, and ATR. No future bars."""

from __future__ import annotations

import numpy as np
import pandas as pd

REGIME_LONG = "long"
REGIME_SHORT = "short"
REGIME_RANGING = "ranging"


def true_range(high: pd.Series, low: pd.Series, close: pd.Series) -> pd.Series:
    prev_close = close.shift(1)
    return pd.concat(
        [(high - low), (high - prev_close).abs(), (low - prev_close).abs()],
        axis=1,
    ).max(axis=1)


def wilder_atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """Wilder ATR: first value SMA(TR, period), then ewm alpha=1/period.

    Uses bars through t inclusive. Documented in assumptions.md.
    """
    tr = true_range(df["high"], df["low"], df["close"])
    return tr.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()


def daily_regime(
    daily: pd.DataFrame,
    sma_period: int = 200,
    slope_lookback: int = 5,
) -> pd.DataFrame:
    """Regime at daily bar D uses only closes through D."""
    out = daily.copy()
    close = out["close"]
    sma = close.rolling(sma_period, min_periods=sma_period).mean()
    slope = sma - sma.shift(slope_lookback)
    regime = pd.Series(REGIME_RANGING, index=out.index, dtype=object)
    long_mask = (close > sma) & (slope > 0)
    short_mask = (close < sma) & (slope < 0)
    regime = regime.mask(long_mask, REGIME_LONG)
    regime = regime.mask(short_mask, REGIME_SHORT)
    # Until SMA exists, stay ranging (no new entries).
    regime = regime.where(sma.notna() & slope.notna(), REGIME_RANGING)
    out["sma"] = sma
    out["sma_slope"] = slope
    out["regime"] = regime
    return out


def donchian_breakout(df: pd.DataFrame, lookback: int = 20) -> pd.DataFrame:
    """Breakout at t uses prior lookback bars only: [t-lookback, t)."""
    out = df.copy()
    prior_high = out["high"].shift(1).rolling(lookback, min_periods=lookback).max()
    prior_low = out["low"].shift(1).rolling(lookback, min_periods=lookback).min()
    out["prior_high"] = prior_high
    out["prior_low"] = prior_low
    out["long_breakout"] = out["close"] > prior_high
    out["short_breakout"] = out["close"] < prior_low
    return out


def attach_atr(df: pd.DataFrame, period: int = 14) -> pd.DataFrame:
    out = df.copy()
    out["atr"] = wilder_atr(out, period=period)
    return out


def period_end(ts: pd.Series, timeframe: str) -> pd.Series:
    if timeframe == "1d":
        delta = pd.Timedelta(days=1)
    elif timeframe == "4h":
        delta = pd.Timedelta(hours=4)
    else:
        raise ValueError(f"unsupported timeframe {timeframe}")
    return pd.to_datetime(ts, utc=True) + delta


def map_daily_regime_to_4h(daily: pd.DataFrame, fourh: pd.DataFrame) -> pd.Series:
    """At 4h bar t close, use the last daily bar whose close_time <= 4h close_time."""
    if daily.empty or fourh.empty:
        return pd.Series(REGIME_RANGING, index=fourh.index, dtype=object)

    d = daily.copy()
    if "regime" not in d.columns:
        raise ValueError("daily frame must include regime")
    d = d.reset_index(drop=True)
    d["close_time"] = period_end(d["timestamp"], "1d")
    d = d.sort_values("close_time")

    f = fourh.copy().reset_index(drop=True)
    f["close_time"] = period_end(f["timestamp"], "4h")
    f["_orig"] = f.index
    f = f.sort_values("close_time")

    mapped = pd.merge_asof(
        f[["close_time", "_orig"]],
        d[["close_time", "regime"]],
        on="close_time",
        direction="backward",
    )
    mapped = mapped.sort_values("_orig")
    regime = mapped["regime"].fillna(REGIME_RANGING).astype(object)
    regime.index = fourh.index
    return regime


def compute_symbol_signals(
    daily: pd.DataFrame,
    fourh: pd.DataFrame,
    sma_period: int = 200,
    slope_lookback: int = 5,
    breakout_lookback: int = 20,
    atr_period: int = 14,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (daily_with_regime, fourh_with_signals). Strictly causal."""
    d = daily_regime(daily, sma_period=sma_period, slope_lookback=slope_lookback)
    f = donchian_breakout(fourh, lookback=breakout_lookback)
    f = attach_atr(f, period=atr_period)
    f = f.copy()
    f["daily_regime"] = map_daily_regime_to_4h(d, f)
    return d, f


def desired_entry_side(
    daily_regime_value: str,
    long_breakout: bool,
    short_breakout: bool,
    tier: str,
    btc_regime: str | None,
    satellite_requires_btc: bool = True,
) -> int | None:
    """Return +1 / -1 / None. Satellites require BTC filter when configured."""
    if tier == "satellite" and satellite_requires_btc:
        if btc_regime is None or btc_regime == REGIME_RANGING:
            return None
        # Satellite must match BTC macro direction AND own daily filter.
        if daily_regime_value != btc_regime:
            return None
        if btc_regime == REGIME_LONG and long_breakout:
            return 1
        if btc_regime == REGIME_SHORT and short_breakout:
            return -1
        return None

    if daily_regime_value == REGIME_LONG and long_breakout:
        return 1
    if daily_regime_value == REGIME_SHORT and short_breakout:
        return -1
    return None


def regime_matches_side(regime: str, side: int) -> bool:
    if side > 0:
        return regime == REGIME_LONG
    if side < 0:
        return regime == REGIME_SHORT
    return False


def signal_arrays_for_test(df: pd.DataFrame, lookback: int = 20, atr_period: int = 14) -> dict[str, np.ndarray]:
    """Compact causal arrays used by the look-ahead test."""
    bo = donchian_breakout(df, lookback=lookback)
    atr = wilder_atr(df, period=atr_period)
    return {
        "long_breakout": bo["long_breakout"].to_numpy(),
        "short_breakout": bo["short_breakout"].to_numpy(),
        "prior_high": bo["prior_high"].to_numpy(),
        "prior_low": bo["prior_low"].to_numpy(),
        "atr": atr.to_numpy(),
    }
