"""Walk-forward segment 2: schedule, holdout exclusion, WFE. No grid."""

from __future__ import annotations

import math
from pathlib import Path

import pandas as pd

from crypto_trend_lab.config import load_config
from crypto_trend_lab.walkforward import (
    STEP_MONTHS,
    TEST_MONTHS,
    TRAIN_MONTHS,
    concat_oos_equity,
    headline_wfe,
    make_windows,
    wf_bounds,
    window_metrics,
)


def test_schedule_is_locked_24_6_6():
    assert TRAIN_MONTHS == 24
    assert TEST_MONTHS == 6
    assert STEP_MONTHS == 6


def test_make_windows_rejects_other_schedules():
    try:
        make_windows("2020-01-01", "2025-01-01", train_months=12)
    except ValueError as exc:
        assert "locked" in str(exc)
    else:
        raise AssertionError("expected locked schedule error")


def test_wf_windows_24_6_6_and_contiguous_oos():
    windows = make_windows("2020-01-01", "2025-01-01")
    assert len(windows) == 6
    for w in windows:
        train_m = (w.train_end_excl.year - w.train_start.year) * 12 + (
            w.train_end_excl.month - w.train_start.month
        )
        test_m = (w.test_end_excl.year - w.test_start.year) * 12 + (
            w.test_end_excl.month - w.test_start.month
        )
        assert train_m == 24
        assert test_m == 6
        assert w.test_start == w.train_end_excl
    for a, b in zip(windows, windows[1:]):
        assert a.test_end_excl == b.test_start
    assert windows[0].train_start == pd.Timestamp("2020-01-01", tz="UTC")
    assert windows[0].test_start == pd.Timestamp("2022-01-01", tz="UTC")
    assert windows[-1].test_end_excl == pd.Timestamp("2025-01-01", tz="UTC")


def test_wf_windows_do_not_enter_holdout():
    cfg = load_config()
    holdout_start = pd.Timestamp(next(s.start for s in cfg.splits if s.name == "holdout"), tz="UTC")
    anchor, limit = wf_bounds(cfg, "2019-12-16")
    assert limit == holdout_start
    windows = make_windows(anchor, limit)
    assert windows
    assert all(w.test_end_excl <= holdout_start for w in windows)
    assert all(w.test_start < holdout_start for w in windows)


def test_wfe_is_oos_over_is_cagr():
    idx = pd.date_range("2020-01-01", periods=36, freq="MS", tz="UTC")
    # IS 24 months: 100 -> 121 (approx +10%/yr if we had more points — use exact path)
    eq = pd.DataFrame(
        {
            "timestamp": idx,
            "trend_equity": [100.0 * (1.01 ** i) for i in range(36)],
        }
    )
    windows = make_windows("2020-01-01", "2022-07-01")
    assert len(windows) == 1
    row = window_metrics(eq, [], windows[0])
    assert math.isfinite(row["is_cagr"])
    assert math.isfinite(row["oos_cagr"])
    assert abs(row["wfe"] - row["oos_cagr"] / row["is_cagr"]) < 1e-12
    summary = headline_wfe([row])
    assert summary["params_searched"] == 0
    assert abs(summary["wfe"] - row["wfe"]) < 1e-12


def test_concat_oos_uses_test_span_only():
    idx = pd.date_range("2020-01-01", periods=60, freq="MS", tz="UTC")
    eq = pd.DataFrame({"timestamp": idx, "trend_equity": range(60)})
    windows = make_windows("2020-01-01", "2025-01-01")
    oos = concat_oos_equity(eq, windows)
    assert oos["timestamp"].min() == windows[0].test_start
    assert oos["timestamp"].max() < windows[-1].test_end_excl
    assert (oos["timestamp"] >= windows[0].test_start).all()


def test_run_wf_is_not_a_stub():
    path = Path(__file__).resolve().parents[1] / "research" / "run_wf.py"
    text = path.read_text()
    assert "NotImplementedError" not in text
    assert "24" in text
    from crypto_trend_lab import walkforward as wf

    assert wf.TRAIN_MONTHS == 24
    assert wf.TEST_MONTHS == 6
    assert wf.STEP_MONTHS == 6
