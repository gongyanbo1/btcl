#!/usr/bin/env python3
"""Segment 3: locked 9-cell SMA × lookback grid. No holdout selection. No winner."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

from crypto_trend_lab.backtest import run_backtest
from crypto_trend_lab.config import load_config, repo_root
from crypto_trend_lab.data import load_or_fetch
from crypto_trend_lab.grid import (
    LOOKBACK_GRID,
    SMA_GRID,
    cell_metrics,
    locked_cells,
    mark_plateau,
    with_grid_params,
)
from crypto_trend_lab.grid_report import pointer_for_v0_assumptions, write_grid_reports


def _equity_frame(result) -> pd.DataFrame:
    if not result.portfolio.equity_points:
        return pd.DataFrame(columns=["timestamp", "split", "trend_equity"])
    return pd.DataFrame(result.portfolio.equity_points)


def _append_v0_pointer() -> None:
    path = repo_root() / "reports" / "v0" / "assumptions.md"
    pointer = pointer_for_v0_assumptions()
    if not path.exists():
        return
    text = path.read_text()
    if "reports/v0/grid/" in text:
        return
    path.write_text(text.rstrip() + "\n" + pointer + "\n")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Locked 9-cell SMA/lookback grid (no winner)")
    p.add_argument("--config", type=Path, default=None)
    p.add_argument("--no-fetch", action="store_true")
    p.add_argument("--out", type=Path, default=None)
    args = p.parse_args(argv)

    cfg = load_config(args.config)
    cells = locked_cells()
    print(
        f"grid segment 3: SMA={list(SMA_GRID)} lookback={list(LOOKBACK_GRID)} "
        f"n={len(cells)} selection=design+validate holdout_used=false winner=none",
        file=sys.stderr,
    )
    if len(cells) != 9:
        raise RuntimeError("locked grid must be 9 cells")

    market = load_or_fetch(cfg, fetch=not args.no_fetch)
    if not market.has_ohlcv():
        print(
            "ERROR: no usable OHLCV cache. Refusing to fabricate prices.",
            file=sys.stderr,
        )
        write_grid_reports([], {"conclusion": "NO_MARKET_DATA", "conclusion_kind": "skipped",
                               "n_cells": 0, "holdout_used": False, "selected_winner": ""},
                           extra_notes=["NO_MARKET_DATA"], out_dir=args.out)
        return 1

    rows = []
    for cell in cells:
        cell_cfg = with_grid_params(cfg, cell.sma, cell.lookback)
        print(f"[grid] {cell.label} ...", file=sys.stderr)
        result = run_backtest(market, cell_cfg)
        equity = _equity_frame(result)
        metrics = cell_metrics(equity, result.portfolio.trades, cfg)
        rows.append({"sma": cell.sma, "lookback": cell.lookback, **metrics})

    rows, summary = mark_plateau(rows)
    out = write_grid_reports(rows, summary, extra_notes=[f"source={market.source}"], out_dir=args.out)
    _append_v0_pointer()
    print(f"wrote grid reports to {out}", file=sys.stderr)
    print(f"conclusion_kind={summary['conclusion_kind']} winner=none", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
