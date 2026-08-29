"""Fixed-parameter walk-forward evaluation. No grid. No holdout tuning."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from crypto_trend_lab.broker import Trade
from crypto_trend_lab.config import Config
from crypto_trend_lab.metrics import cagr, max_drawdown, per_symbol_contribution

# Locked segment-2 schedule. Not a search space.
TRAIN_MONTHS = 24
TEST_MONTHS = 6
STEP_MONTHS = 6


@dataclass(frozen=True)
class WFWindow:
    window_id: int
    train_start: pd.Timestamp
    train_end_excl: pd.Timestamp
    test_start: pd.Timestamp
    test_end_excl: pd.Timestamp

    @property
    def train_end_incl(self) -> pd.Timestamp:
        return self.train_end_excl - pd.Timedelta(days=1)

    @property
    def test_end_incl(self) -> pd.Timestamp:
        return self.test_end_excl - pd.Timedelta(days=1)


def _utc(ts) -> pd.Timestamp:
    t = pd.Timestamp(ts)
    if t.tzinfo is None:
        return t.tz_localize("UTC")
    return t.tz_convert("UTC")


def wf_bounds(cfg: Config, first_bar) -> tuple[pd.Timestamp, pd.Timestamp]:
    """Anchor at next month-start on/after first bar. Limit is validate end (excl holdout)."""
    first = _utc(first_bar).normalize()
    design = _utc(next(s.start for s in cfg.splits if s.name == "design")).normalize()
    validate = next(s for s in cfg.splits if s.name == "validate")
    holdout = next(s for s in cfg.splits if s.name == "holdout")
    floor = max(first, design)
    anchor = floor.replace(day=1)
    if floor > anchor:
        anchor = anchor + pd.DateOffset(months=1)
        anchor = pd.Timestamp(anchor)
        if anchor.tzinfo is None:
            anchor = anchor.tz_localize("UTC")
    # WF test windows must end before holdout starts.
    limit_excl = _utc(holdout.start).normalize()
    validate_end_excl = _utc(validate.end).normalize() + pd.Timedelta(days=1)
    if validate_end_excl < limit_excl:
        limit_excl = validate_end_excl
    return pd.Timestamp(anchor), limit_excl


def make_windows(
    start,
    limit_excl,
    train_months: int = TRAIN_MONTHS,
    test_months: int = TEST_MONTHS,
    step_months: int = STEP_MONTHS,
) -> list[WFWindow]:
    """Rolling train/test windows. test_end_excl must be <= limit_excl (holdout-safe)."""
    if train_months != TRAIN_MONTHS or test_months != TEST_MONTHS or step_months != STEP_MONTHS:
        raise ValueError("v0.1 walk-forward schedule is locked at 24/6/6")
    cursor = _utc(start).normalize()
    limit = _utc(limit_excl).normalize()
    out: list[WFWindow] = []
    wid = 1
    while True:
        train_end = pd.Timestamp(cursor + pd.DateOffset(months=train_months))
        test_start = train_end
        test_end = pd.Timestamp(test_start + pd.DateOffset(months=test_months))
        if train_end.tzinfo is None:
            train_end = train_end.tz_localize("UTC")
        if test_end.tzinfo is None:
            test_end = test_end.tz_localize("UTC")
        if test_end > limit:
            break
        out.append(
            WFWindow(
                window_id=wid,
                train_start=cursor,
                train_end_excl=train_end,
                test_start=test_start,
                test_end_excl=test_end,
            )
        )
        nxt = pd.Timestamp(cursor + pd.DateOffset(months=step_months))
        if nxt.tzinfo is None:
            nxt = nxt.tz_localize("UTC")
        cursor = nxt
        wid += 1
    return out


def _as_utc_index(series_or_index) -> pd.DatetimeIndex:
    idx = pd.to_datetime(series_or_index, utc=True)
    return pd.DatetimeIndex(idx)


def slice_equity(equity: pd.DataFrame, start, end_excl, col: str = "trend_equity") -> pd.Series:
    if equity is None or equity.empty:
        return pd.Series(dtype=float)
    ts = _as_utc_index(equity["timestamp"])
    mask = (ts >= _utc(start)) & (ts < _utc(end_excl))
    sl = equity.loc[mask, col].astype(float)
    sl.index = ts[mask]
    return sl


def _entry_ts(trade) -> pd.Timestamp:
    if isinstance(trade, Trade):
        return _utc(trade.entry_time)
    return _utc(trade["entry_time"])


def trades_in_range(trades, start, end_excl) -> list:
    lo, hi = _utc(start), _utc(end_excl)
    return [t for t in trades if lo <= _entry_ts(t) < hi]


def window_metrics(
    equity: pd.DataFrame,
    trades,
    window: WFWindow,
    col: str = "trend_equity",
) -> dict:
    is_eq = slice_equity(equity, window.train_start, window.train_end_excl, col)
    oos_eq = slice_equity(equity, window.test_start, window.test_end_excl, col)
    oos_tr = trades_in_range(trades, window.test_start, window.test_end_excl)
    is_cagr = cagr(is_eq)
    oos_cagr = cagr(oos_eq)
    oos_dd = max_drawdown(oos_eq)
    wfe = _wfe_ratio(oos_cagr, is_cagr)
    return {
        "window_id": window.window_id,
        "train_start": window.train_start,
        "train_end": window.train_end_incl,
        "test_start": window.test_start,
        "test_end": window.test_end_incl,
        "is_cagr": is_cagr,
        "oos_cagr": oos_cagr,
        "oos_max_dd": oos_dd,
        "oos_trade_count": len(oos_tr),
        "wfe": wfe,
    }


def _wfe_ratio(oos_cagr: float, is_cagr: float) -> float:
    if not np.isfinite(oos_cagr) or not np.isfinite(is_cagr) or is_cagr == 0:
        return float("nan")
    return float(oos_cagr / is_cagr)


def headline_wfe(window_rows: list[dict]) -> dict:
    """Pardo-style WFE = mean of per-window OOS_CAGR / IS_CAGR over finite ratios.

    Also report CAGR(concat OOS) / mean(IS CAGR) when those exist.
    """
    ratios = [r["wfe"] for r in window_rows if np.isfinite(r.get("wfe", float("nan")))]
    is_cagrs = [r["is_cagr"] for r in window_rows if np.isfinite(r.get("is_cagr", float("nan")))]
    oos_cagrs = [r["oos_cagr"] for r in window_rows if np.isfinite(r.get("oos_cagr", float("nan")))]
    mean_ratio = float(np.mean(ratios)) if ratios else float("nan")
    mean_is = float(np.mean(is_cagrs)) if is_cagrs else float("nan")
    mean_oos = float(np.mean(oos_cagrs)) if oos_cagrs else float("nan")
    return {
        "wfe": mean_ratio,
        "wfe_definition": "mean(oos_cagr / is_cagr) over windows with finite ratio",
        "n_windows": len(window_rows),
        "n_wfe_defined": len(ratios),
        "mean_is_cagr": mean_is,
        "mean_oos_cagr": mean_oos,
        "params_searched": 0,
    }


def concat_oos_equity(equity: pd.DataFrame, windows: list[WFWindow], col: str = "trend_equity") -> pd.DataFrame:
    """Contiguous OOS tests (step == test length) → slice of the continuous curve."""
    if not windows or equity is None or equity.empty:
        return pd.DataFrame(columns=["timestamp", "window_id", "trend_equity"])
    ts = _as_utc_index(equity["timestamp"])
    start = windows[0].test_start
    end = windows[-1].test_end_excl
    mask = (ts >= _utc(start)) & (ts < _utc(end))
    sl = equity.loc[mask].copy()
    sl["timestamp"] = ts[mask]
    labels = []
    for t in sl["timestamp"]:
        wid = 0
        for w in windows:
            if w.test_start <= t < w.test_end_excl:
                wid = w.window_id
                break
        labels.append(wid)
    sl["window_id"] = labels
    return sl[["timestamp", "window_id", col]].rename(columns={col: "trend_equity"})


def holdout_unused_metrics(equity: pd.DataFrame, trades, cfg: Config, col: str = "trend_equity") -> dict:
    holdout = next(s for s in cfg.splits if s.name == "holdout")
    start = _utc(holdout.start)
    end_excl = _utc(holdout.end) + pd.Timedelta(days=1)
    eq = slice_equity(equity, start, end_excl, col)
    tr = trades_in_range(trades, start, end_excl)
    return {
        "slice": "holdout_unused",
        "start": start,
        "end": _utc(holdout.end),
        "cagr": cagr(eq),
        "max_dd": max_drawdown(eq),
        "trade_count": len(tr),
        "used_for_selection": False,
        "used_for_wfe": False,
    }


def per_window_symbol_rows(trades, windows: list[WFWindow]) -> pd.DataFrame:
    frames = []
    for w in windows:
        oos_tr = trades_in_range(trades, w.test_start, w.test_end_excl)
        contrib = per_symbol_contribution(oos_tr)
        contrib.insert(0, "window_id", w.window_id)
        frames.append(contrib)
    if not frames:
        return pd.DataFrame(
            columns=[
                "window_id",
                "symbol",
                "trade_count",
                "total_pnl",
                "fees",
                "funding",
                "win_rate",
            ]
        )
    return pd.concat(frames, ignore_index=True)
