"""Funding gap-fill: merge prefers OKX; no invented rates."""

from __future__ import annotations

import pandas as pd

from crypto_trend_lab.funding_archive import merge_funding, parse_binance_vision_csv


def test_merge_prefers_okx_on_overlap():
    ts = pd.Timestamp("2022-01-01", tz="UTC")
    okx = pd.DataFrame({"timestamp": [ts], "funding_rate": [0.0003]})
    vision = pd.DataFrame(
        {
            "timestamp": [ts, ts + pd.Timedelta(hours=8)],
            "funding_rate": [0.0001, 0.0002],
        }
    )
    merged = merge_funding(okx, vision)
    by_ts = {pd.Timestamp(r.timestamp): r.funding_rate for r in merged.itertuples()}
    assert by_ts[ts] == 0.0003
    assert by_ts[ts + pd.Timedelta(hours=8)] == 0.0002
    assert len(merged) == 2


def test_merge_empty_stays_empty():
    empty = merge_funding(pd.DataFrame(), pd.DataFrame())
    assert empty.empty
    assert list(empty.columns) == ["timestamp", "funding_rate"]


def test_parse_binance_vision_csv_floors_to_hour():
    text = (
        "calc_time,funding_interval_hours,last_funding_rate\n"
        "1640995200006,8,0.00010000\n"
        "1641024000009,8,-0.00005000\n"
    )
    df = parse_binance_vision_csv(text)
    assert len(df) == 2
    assert df.iloc[0]["timestamp"] == pd.Timestamp("2022-01-01", tz="UTC")
    assert abs(df.iloc[0]["funding_rate"] - 0.0001) < 1e-12
    assert abs(df.iloc[1]["funding_rate"] + 0.00005) < 1e-12
