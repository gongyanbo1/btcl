"""Mutating candles after T must not change signals at t <= T."""

from __future__ import annotations

import numpy as np
import pandas as pd

from crypto_trend_lab.signals import daily_regime, signal_arrays_for_test
from tests.helpers import ohlcv_frame


def test_no_lookahead_signals_4h():
    df = ohlcv_frame("2020-01-01", 80, "4h", price=100.0, drift=0.001, range_frac=0.015)
    # Add a bit of path variation so highs/lows are not collinear.
    rng = np.random.default_rng(0)
    noise = rng.normal(0, 0.4, size=len(df))
    df = df.copy()
    df["close"] = df["close"] + noise
    df["high"] = np.maximum(df["high"], df["close"]) + 0.2
    df["low"] = np.minimum(df["low"], df["close"]) - 0.2

    T = 40
    base = signal_arrays_for_test(df)

    mutated = df.copy()
    mutated.loc[mutated.index[T + 1 :], ["open", "high", "low", "close"]] *= 3.0
    mutated.loc[mutated.index[T + 1 :], "high"] = (
        mutated.loc[mutated.index[T + 1 :], ["open", "high", "low", "close"]].max(axis=1) * 1.1
    )
    after = signal_arrays_for_test(mutated)

    for key in base:
        a = base[key][: T + 1]
        b = after[key][: T + 1]
        np.testing.assert_allclose(a, b, equal_nan=True, rtol=0, atol=0)


def test_no_lookahead_daily_regime():
    daily = ohlcv_frame("2019-01-01", 250, "1D", price=10000.0, drift=0.003)
    T = 210
    r1 = daily_regime(daily)
    mutated = daily.copy()
    mutated.loc[mutated.index[T + 1 :], ["open", "high", "low", "close"]] *= 0.2
    r2 = daily_regime(mutated)
    pd.testing.assert_series_equal(
        r1["regime"].iloc[: T + 1],
        r2["regime"].iloc[: T + 1],
        check_names=False,
    )
    pd.testing.assert_series_equal(
        r1["sma"].iloc[: T + 1],
        r2["sma"].iloc[: T + 1],
        check_names=False,
    )


def test_donchian_excludes_current_bar_high():
    """Current bar's high must not enter the prior-20 window."""
    df = ohlcv_frame("2020-01-01", 30, "4h", price=100.0, drift=0.0, range_frac=0.0)
    df.loc[df.index[25], "high"] = 999.0
    df.loc[df.index[25], "close"] = 100.0
    arr = signal_arrays_for_test(df, lookback=20)
    # At bar 25, prior_high is from bars 5..24, none of which is 999.
    assert arr["prior_high"][25] < 200
    assert bool(arr["long_breakout"][25]) is False
    # At bar 26, prior window includes bar 25's high=999.
    assert arr["prior_high"][26] >= 999
