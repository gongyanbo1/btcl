"""Locked 9-cell SMA × lookback grid. No holdout selection. No winner."""

from __future__ import annotations

import copy
from dataclasses import dataclass

import numpy as np
import pandas as pd

from crypto_trend_lab.broker import Trade
from crypto_trend_lab.config import Config
from crypto_trend_lab.metrics import max_drawdown, sharpe

# Locked segment-3 grid. Market-wide. Not a search beyond these 9 cells.
SMA_GRID = (150, 200, 250)
LOOKBACK_GRID = (15, 20, 30)
# 4h closes: 6 bars/day.
PERIODS_PER_YEAR = 365.25 * 6

# Similarity for plateau: documented in assumptions.
SHARPE_ABS_TOL = 0.20
MAX_DD_ABS_TOL = 0.03
ISOLATED_SHARPE_GAP = 0.25


@dataclass(frozen=True)
class GridCell:
    sma: int
    lookback: int

    @property
    def label(self) -> str:
        return f"sma{self.sma}_lb{self.lookback}"


def locked_cells() -> tuple[GridCell, ...]:
    return tuple(GridCell(sma=s, lookback=lb) for s in SMA_GRID for lb in LOOKBACK_GRID)


def with_grid_params(cfg: Config, sma: int, lookback: int) -> Config:
    if sma not in SMA_GRID or lookback not in LOOKBACK_GRID:
        raise ValueError(f"cell ({sma},{lookback}) is outside the locked 9-cell grid")
    raw = copy.deepcopy(cfg.raw)
    raw["strategy"]["daily_sma"] = int(sma)
    raw["strategy"]["breakout_lookback"] = int(lookback)
    return Config(raw=raw, symbols=cfg.symbols, splits=cfg.splits)


def _utc(ts) -> pd.Timestamp:
    t = pd.Timestamp(ts)
    if t.tzinfo is None:
        return t.tz_localize("UTC")
    return t.tz_convert("UTC")


def holdout_start(cfg: Config) -> pd.Timestamp:
    return _utc(next(s.start for s in cfg.splits if s.name == "holdout")).normalize()


def design_start(cfg: Config) -> pd.Timestamp:
    return _utc(next(s.start for s in cfg.splits if s.name == "design")).normalize()


def validate_start(cfg: Config) -> pd.Timestamp:
    return _utc(next(s.start for s in cfg.splits if s.name == "validate")).normalize()


def _entry_ts(trade) -> pd.Timestamp:
    if isinstance(trade, Trade) or hasattr(trade, "entry_time"):
        return _utc(trade.entry_time)
    return _utc(trade["entry_time"])


def slice_selection(
    equity: pd.DataFrame,
    trades,
    cfg: Config,
    col: str = "trend_equity",
) -> tuple[pd.Series, list]:
    """Design+validate only. Holdout is excluded from selection metrics."""
    lo = design_start(cfg)
    hi = holdout_start(cfg)
    if equity is None or equity.empty:
        return pd.Series(dtype=float), []
    ts = pd.to_datetime(equity["timestamp"], utc=True)
    mask = (ts >= lo) & (ts < hi)
    series = equity.loc[mask, col].astype(float)
    series.index = pd.DatetimeIndex(ts[mask])
    kept = [t for t in trades if lo <= _entry_ts(t) < hi]
    return series, kept


def slice_named_split(
    equity: pd.DataFrame,
    trades,
    cfg: Config,
    name: str,
    col: str = "trend_equity",
) -> tuple[pd.Series, list]:
    sp = next(s for s in cfg.splits if s.name == name)
    lo = _utc(sp.start).normalize()
    hi = _utc(sp.end).normalize() + pd.Timedelta(days=1)
    if name != "holdout":
        # Never let a named non-holdout slice leak into holdout.
        hi = min(hi, holdout_start(cfg))
    if equity is None or equity.empty:
        return pd.Series(dtype=float), []
    ts = pd.to_datetime(equity["timestamp"], utc=True)
    mask = (ts >= lo) & (ts < hi)
    series = equity.loc[mask, col].astype(float)
    series.index = pd.DatetimeIndex(ts[mask])
    kept = [t for t in trades if lo <= _entry_ts(t) < hi]
    return series, kept


def cell_metrics(equity: pd.DataFrame, trades, cfg: Config) -> dict:
    """Sharpe / max DD / trades on design+validate. Holdout unused."""
    sel_eq, sel_tr = slice_selection(equity, trades, cfg)
    d_eq, d_tr = slice_named_split(equity, trades, cfg, "design")
    v_eq, v_tr = slice_named_split(equity, trades, cfg, "validate")
    return {
        "sharpe": sharpe(sel_eq, PERIODS_PER_YEAR),
        "max_dd": max_drawdown(sel_eq),
        "trade_count": len(sel_tr),
        "sharpe_design": sharpe(d_eq, PERIODS_PER_YEAR),
        "max_dd_design": max_drawdown(d_eq),
        "trade_count_design": len(d_tr),
        "sharpe_validate": sharpe(v_eq, PERIODS_PER_YEAR),
        "max_dd_validate": max_drawdown(v_eq),
        "trade_count_validate": len(v_tr),
        "holdout_used": False,
    }


def _similar(a: dict, b: dict) -> bool:
    sa, sb = a.get("sharpe"), b.get("sharpe")
    da, db = a.get("max_dd"), b.get("max_dd")
    if not (np.isfinite(sa) and np.isfinite(sb) and np.isfinite(da) and np.isfinite(db)):
        return False
    return abs(float(sa) - float(sb)) <= SHARPE_ABS_TOL and abs(float(da) - float(db)) <= MAX_DD_ABS_TOL


def _neighbors(i: int, j: int) -> list[tuple[int, int]]:
    out = []
    for di, dj in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        ni, nj = i + di, j + dj
        if 0 <= ni < len(SMA_GRID) and 0 <= nj < len(LOOKBACK_GRID):
            out.append((ni, nj))
    return out


def mark_plateau(rows: list[dict]) -> tuple[list[dict], dict]:
    """Mark neighboring similar cells. Never assigns a winner."""
    by_key = {(int(r["sma"]), int(r["lookback"])): r for r in rows}
    on_plateau: set[tuple[int, int]] = set()
    components: list[list[tuple[int, int]]] = []
    seen: set[tuple[int, int]] = set()
    for i, sma in enumerate(SMA_GRID):
        for j, lb in enumerate(LOOKBACK_GRID):
            key = (sma, lb)
            if key in seen or key not in by_key:
                continue
            stack = [key]
            comp = []
            seen.add(key)
            while stack:
                cur = stack.pop()
                comp.append(cur)
                ci, cj = SMA_GRID.index(cur[0]), LOOKBACK_GRID.index(cur[1])
                for ni, nj in _neighbors(ci, cj):
                    nkey = (SMA_GRID[ni], LOOKBACK_GRID[nj])
                    if nkey in seen or nkey not in by_key:
                        continue
                    if _similar(by_key[cur], by_key[nkey]):
                        seen.add(nkey)
                        stack.append(nkey)
            if len(comp) >= 2:
                components.append(comp)

    plateaus = [c for c in components if len(c) >= 3]
    pairs = [c for c in components if len(c) == 2]
    for comp in plateaus:
        on_plateau.update(comp)

    sharpes = [
        (k, by_key[k]["sharpe"])
        for k in by_key
        if np.isfinite(by_key[k].get("sharpe", float("nan")))
    ]
    sharpes.sort(key=lambda x: x[1], reverse=True)
    isolated_best = False
    if sharpes:
        best_key, best_s = sharpes[0]
        second = sharpes[1][1] if len(sharpes) > 1 else float("-inf")
        isolated_best = (best_key not in on_plateau) and (best_s - second > ISOLATED_SHARPE_GAP)

    if plateaus:
        kind = "plateau"
        conclusion = (
            "Plateau: neighboring cells have similar Sharpe and max DD on "
            "design+validate. No winner is selected. Locked v0.1 params stay "
            "SMA 200 / lookback 20."
        )
    elif isolated_best:
        kind = "high_overfitting_risk"
        conclusion = (
            "High overfitting risk: a single isolated cell looks better than "
            "its neighbors. No winner is selected. Locked v0.1 params stay "
            "SMA 200 / lookback 20."
        )
    elif pairs:
        kind = "no_plateau"
        conclusion = (
            "Only a 2-cell pair is similar; not marked as a plateau. No "
            "winner is selected. Locked v0.1 params stay SMA 200 / lookback 20."
        )
    else:
        kind = "high_overfitting_risk"
        conclusion = (
            "High overfitting risk: no neighboring cells look similar. "
            "No winner is selected. Locked v0.1 params stay SMA 200 / lookback 20."
        )

    out_rows = []
    for r in rows:
        key = (int(r["sma"]), int(r["lookback"]))
        rec = dict(r)
        rec["on_plateau"] = key in on_plateau
        rec["locked_v0_default"] = key == (200, 20)
        rec["selected_winner"] = False
        rec["holdout_used"] = False
        out_rows.append(rec)

    summary = {
        "conclusion_kind": kind,
        "conclusion": conclusion,
        "n_cells": len(rows),
        "n_plateau_cells": len(on_plateau),
        "plateau_cells": ";".join(f"sma{s}_lb{lb}" for s, lb in sorted(on_plateau)),
        "selected_winner": "",
        "params_changed": False,
        "holdout_used": False,
    }
    return out_rows, summary
