"""Month-slice helpers. Uses fake trades only — not market data."""

from __future__ import annotations

import pandas as pd

from crypto_trend_lab.broker import Trade
from crypto_trend_lab.month_report import (
    is_still_open,
    month_bounds,
    start_equity_at,
    trade_overlaps_window,
)


def _t(**kwargs) -> Trade:
    defaults = dict(
        symbol="BTC/USDT:USDT",
        side="long",
        entry_time=pd.Timestamp("2026-09-02 00:00:00+00:00"),
        exit_time=pd.Timestamp("2026-09-03 00:00:00+00:00"),
        entry_px=1.0,
        exit_px=1.0,
        qty=1.0,
        fees=0.0,
        funding=0.0,
        pnl=0.0,
        reason="stop",
        split="holdout",
    )
    defaults.update(kwargs)
    return Trade(**defaults)


def test_month_bounds_september_2026():
    start, end = month_bounds(2026, 9)
    assert start == pd.Timestamp("2026-09-01 00:00:00+00:00")
    assert end == pd.Timestamp("2026-10-01 00:00:00+00:00")


def test_overlap_enter_or_exit_in_month():
    start = pd.Timestamp("2026-09-01 00:00:00+00:00")
    end = pd.Timestamp("2026-09-20 16:00:00+00:00")
    carry_in = _t(
        entry_time=pd.Timestamp("2026-08-20 00:00:00+00:00"),
        exit_time=pd.Timestamp("2026-09-05 00:00:00+00:00"),
    )
    carry_out_closed_before = _t(
        entry_time=pd.Timestamp("2026-08-01 00:00:00+00:00"),
        exit_time=pd.Timestamp("2026-08-31 20:00:00+00:00"),
    )
    entered_still_open = _t(
        entry_time=pd.Timestamp("2026-09-10 00:00:00+00:00"),
        exit_time=pd.Timestamp("2026-09-20 16:00:00+00:00"),
        reason="end_of_data",
    )
    assert trade_overlaps_window(carry_in, start, end)
    assert not trade_overlaps_window(carry_out_closed_before, start, end)
    assert trade_overlaps_window(entered_still_open, start, end)
    assert is_still_open(entered_still_open, end)
    assert not is_still_open(carry_in, end)


def test_start_equity_uses_prior_mark():
    eq = pd.DataFrame(
        {
            "timestamp": pd.to_datetime(
                [
                    "2026-08-31 20:00:00+00:00",
                    "2026-09-01 00:00:00+00:00",
                    "2026-09-01 04:00:00+00:00",
                ]
            ),
            "trend_equity": [100.0, 101.0, 99.0],
        }
    )
    start = pd.Timestamp("2026-09-01 00:00:00+00:00")
    assert start_equity_at(eq, start) == 100.0
