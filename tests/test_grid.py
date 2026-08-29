"""Locked 9-cell grid: holdout excluded, no winner, plateau vs overfit."""

from __future__ import annotations

import math

import pandas as pd

from crypto_trend_lab.config import load_config
from crypto_trend_lab.grid import (
    LOOKBACK_GRID,
    SMA_GRID,
    cell_metrics,
    holdout_start,
    locked_cells,
    mark_plateau,
    slice_selection,
    with_grid_params,
)
from crypto_trend_lab.metrics import sharpe


def test_grid_is_exactly_nine_locked_cells():
    cells = locked_cells()
    assert len(cells) == 9
    assert SMA_GRID == (150, 200, 250)
    assert LOOKBACK_GRID == (15, 20, 30)
    assert {(c.sma, c.lookback) for c in cells} == {
        (s, lb) for s in SMA_GRID for lb in LOOKBACK_GRID
    }


def test_grid_rejects_cells_outside_lock():
    cfg = load_config()
    try:
        with_grid_params(cfg, 100, 20)
    except ValueError as exc:
        assert "locked" in str(exc)
    else:
        raise AssertionError("expected lock error")


def test_with_grid_params_does_not_mutate_base_config():
    cfg = load_config()
    assert cfg.daily_sma == 200
    other = with_grid_params(cfg, 150, 30)
    assert other.daily_sma == 150
    assert other.breakout_lookback == 30
    assert cfg.daily_sma == 200
    assert cfg.breakout_lookback == 20


def test_selection_slice_excludes_holdout():
    cfg = load_config()
    ho = holdout_start(cfg)
    idx = pd.date_range("2024-12-01", periods=80, freq="4h", tz="UTC")
    eq = pd.DataFrame({"timestamp": idx, "trend_equity": range(1, 81)})
    # Fake a holdout-period trade via a simple namespace.
    class T:
        def __init__(self, ts):
            self.entry_time = ts

    trades = [T(ho - pd.Timedelta(days=2)), T(ho), T(ho + pd.Timedelta(days=5))]
    series, kept = slice_selection(eq, trades, cfg)
    assert series.index.max() < ho
    assert all(pd.Timestamp(t.entry_time) < ho for t in kept)
    assert len(kept) == 1


def test_cell_metrics_ignore_holdout_equity_and_trades():
    cfg = load_config()
    ho = holdout_start(cfg)
    pre = pd.date_range("2024-11-01", periods=200, freq="4h", tz="UTC")
    post = pd.date_range(ho, periods=200, freq="4h", tz="UTC")
    # Strong rise in holdout only — must not inflate selection Sharpe.
    eq = pd.DataFrame(
        {
            "timestamp": list(pre) + list(post),
            "trend_equity": [100.0] * 200 + [100.0 * (1.02 ** i) for i in range(200)],
        }
    )

    class T:
        def __init__(self, ts):
            self.entry_time = ts

    trades = [T(ho + pd.Timedelta(hours=4))]
    m = cell_metrics(eq, trades, cfg)
    assert m["holdout_used"] is False
    assert m["trade_count"] == 0
    # Flat pre-holdout path → Sharpe near 0 / nan, not the holdout rocket.
    if math.isfinite(m["sharpe"]):
        assert abs(m["sharpe"]) < 0.5


def test_plateau_marks_neighbors_and_selects_no_winner():
    # Top row similar; other cells spaced so they are not a second plateau.
    table = {
        (150, 15): (0.40, -0.10),
        (150, 20): (0.42, -0.11),
        (150, 30): (0.38, -0.10),
        (200, 15): (-0.80, -0.30),
        (200, 20): (0.10, -0.20),
        (200, 30): (-0.75, -0.28),
        (250, 15): (0.05, -0.22),
        (250, 20): (-0.70, -0.31),
        (250, 30): (0.08, -0.18),
    }
    rows = []
    for sma in SMA_GRID:
        for lb in LOOKBACK_GRID:
            sharpe_v, dd = table[(sma, lb)]
            rows.append(
                {
                    "sma": sma,
                    "lookback": lb,
                    "sharpe": sharpe_v,
                    "max_dd": dd,
                    "trade_count": 10,
                }
            )
    marked, summary = mark_plateau(rows)
    plateau = {(r["sma"], r["lookback"]) for r in marked if r["on_plateau"]}
    assert plateau == {(150, 15), (150, 20), (150, 30)}
    assert all(r["selected_winner"] is False for r in marked)
    assert summary["selected_winner"] == ""
    assert summary["params_changed"] is False
    assert summary["holdout_used"] is False
    assert summary["conclusion_kind"] == "plateau"
    assert "winner" in summary["conclusion"].lower() and "no winner" in summary["conclusion"].lower()


def test_isolated_good_cell_is_overfitting_risk():
    # Neighbor Sharpes differ by > 0.20 so nothing clusters; one isolated spike.
    table = {
        (150, 15): 0.10,
        (150, 20): 0.40,
        (150, 30): 0.10,
        (200, 15): 0.70,
        (200, 20): 0.10,
        (200, 30): 0.70,
        (250, 15): 0.10,
        (250, 20): 0.70,
        (250, 30): 1.50,
    }
    rows = []
    for sma in SMA_GRID:
        for lb in LOOKBACK_GRID:
            rows.append(
                {
                    "sma": sma,
                    "lookback": lb,
                    "sharpe": table[(sma, lb)],
                    "max_dd": -0.10,
                    "trade_count": 10,
                }
            )
    marked, summary = mark_plateau(rows)
    assert summary["conclusion_kind"] == "high_overfitting_risk"
    assert "overfitting" in summary["conclusion"].lower()
    assert all(r["selected_winner"] is False for r in marked)
    assert summary["selected_winner"] == ""


def test_sharpe_zero_rf_formula():
    idx = pd.date_range("2020-01-01", periods=100, freq="4h", tz="UTC")
    eq = pd.Series([100.0 * (1.001 ** i) for i in range(100)], index=idx)
    s = sharpe(eq, 365.25 * 6)
    assert math.isfinite(s)
    assert s > 0
