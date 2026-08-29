#!/usr/bin/env python3
"""Walk-forward segment 2: fixed locked v0.1 parameters. No grid."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

from crypto_trend_lab.backtest import run_backtest
from crypto_trend_lab.config import load_config, repo_root
from crypto_trend_lab.data import load_or_fetch
from crypto_trend_lab.metrics import cagr
from crypto_trend_lab.report import write_reports
from crypto_trend_lab.wf_report import pointer_for_v0_assumptions, write_wf_reports
from crypto_trend_lab.walkforward import (
    STEP_MONTHS,
    TEST_MONTHS,
    TRAIN_MONTHS,
    concat_oos_equity,
    headline_wfe,
    holdout_unused_metrics,
    make_windows,
    per_window_symbol_rows,
    wf_bounds,
    window_metrics,
)

_EMPTY_EQ_COLS = [
    "timestamp",
    "split",
    "trend_equity",
    "reserve_equity",
    "swing_equity",
    "account_equity",
    "open_positions",
]


def _equity_frame(result) -> pd.DataFrame:
    if not result.portfolio.equity_points:
        return pd.DataFrame(columns=_EMPTY_EQ_COLS)
    return pd.DataFrame(result.portfolio.equity_points)


def _append_v0_pointer(v0_dir: Path) -> None:
    path = v0_dir / "assumptions.md"
    pointer = pointer_for_v0_assumptions()
    if not path.exists():
        path.write_text("# v0.1 assumptions\n\n## Runtime notes\n\n" + pointer + "\n")
        return
    text = path.read_text()
    if "reports/v0/wf/" in text:
        return
    path.write_text(text.rstrip() + "\n" + pointer + "\n")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        description="Fixed-parameter walk-forward (24m train / 6m test / 6m step)"
    )
    p.add_argument("--config", type=Path, default=None)
    p.add_argument("--no-fetch", action="store_true")
    p.add_argument("--out", type=Path, default=None, help="WF report directory")
    args = p.parse_args(argv)

    cfg = load_config(args.config)
    print(
        f"walk-forward segment 2: train={TRAIN_MONTHS}m test={TEST_MONTHS}m "
        f"step={STEP_MONTHS}m params=LOCKED (no grid)",
        file=sys.stderr,
    )

    market = load_or_fetch(cfg, fetch=not args.no_fetch)
    if not market.has_ohlcv():
        print(
            "ERROR: no usable OHLCV cache and download did not populate data. "
            "Refusing to fabricate prices. See data/README.md.",
            file=sys.stderr,
        )
        write_wf_reports(
            cfg=cfg,
            windows=[],
            window_rows=[],
            oos_equity=pd.DataFrame(columns=["timestamp", "window_id", "trend_equity"]),
            per_symbol=per_window_symbol_rows([], []),
            wfe_row=headline_wfe([]),
            holdout_row={
                "slice": "holdout_unused",
                "used_for_selection": False,
                "used_for_wfe": False,
            },
            extra_notes=["NO_MARKET_DATA"],
            out_dir=args.out,
        )
        return 1

    result = run_backtest(market, cfg)
    v0_dir = repo_root() / "reports" / "v0"
    write_reports(result, cfg, out_dir=v0_dir)

    equity = _equity_frame(result)
    trades = result.portfolio.trades
    if equity.empty:
        print("ERROR: backtest produced no equity points. No fabricated prices.", file=sys.stderr)
        return 1

    first_bar = equity["timestamp"].iloc[0]
    anchor, limit_excl = wf_bounds(cfg, first_bar)
    windows = make_windows(anchor, limit_excl)
    print(
        f"WF anchor={anchor.date()} limit_excl={limit_excl.date()} n_windows={len(windows)}",
        file=sys.stderr,
    )
    for w in windows:
        if w.test_end_excl > limit_excl:
            raise RuntimeError("WF window leaked into holdout")

    rows = [window_metrics(equity, trades, w) for w in windows]
    oos = concat_oos_equity(equity, windows)
    symbols = per_window_symbol_rows(trades, windows)
    wfe = headline_wfe(rows)
    if not oos.empty and len(oos) >= 2:
        concat_cagr = cagr(oos.set_index("timestamp")["trend_equity"].astype(float))
        wfe["concat_oos_cagr"] = concat_cagr
        mean_is = wfe.get("mean_is_cagr")
        if mean_is not in (None, 0) and pd_finite(mean_is) and pd_finite(concat_cagr) and mean_is != 0:
            wfe["wfe_concat_oos_over_mean_is"] = float(concat_cagr) / float(mean_is)
        else:
            wfe["wfe_concat_oos_over_mean_is"] = float("nan")
    else:
        wfe["concat_oos_cagr"] = float("nan")
        wfe["wfe_concat_oos_over_mean_is"] = float("nan")

    holdout_row = holdout_unused_metrics(equity, trades, cfg)
    out = write_wf_reports(
        cfg=cfg,
        windows=windows,
        window_rows=rows,
        oos_equity=oos,
        per_symbol=symbols,
        wfe_row=wfe,
        holdout_row=holdout_row,
        extra_notes=[
            f"anchor={anchor}",
            f"limit_excl={limit_excl}",
            f"source={market.source}",
        ],
        out_dir=args.out,
    )
    _append_v0_pointer(v0_dir)
    print(f"wrote WF reports to {out}", file=sys.stderr)
    print(f"headline_wfe={wfe.get('wfe')} windows={len(windows)}", file=sys.stderr)
    return 0


def pd_finite(x) -> bool:
    import math

    try:
        return math.isfinite(float(x))
    except (TypeError, ValueError):
        return False


if __name__ == "__main__":
    raise SystemExit(main())
