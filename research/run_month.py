#!/usr/bin/env python3
"""Replay locked v0.1 on one calendar month. No parameter changes."""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from crypto_trend_lab.backtest import run_backtest
from crypto_trend_lab.config import load_config, repo_root
from crypto_trend_lab.data import DataUnavailableError, fetch_and_cache, load_or_fetch
from crypto_trend_lab.month_report import (
    MonthDataError,
    as_utc,
    latest_available_bar,
    build_month_slice,
    write_month_reports,
)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Locked v0.1 this-month replay (no tuning)")
    p.add_argument("--config", type=Path, default=None)
    p.add_argument("--year", type=int, default=2026)
    p.add_argument("--month", type=int, default=9)
    p.add_argument("--no-fetch", action="store_true", help="Use cache only; do not hit OKX")
    p.add_argument("--out", type=Path, default=None)
    args = p.parse_args(argv)

    if args.month < 1 or args.month > 12:
        print("ERROR: --month must be 1..12", file=sys.stderr)
        return 2

    cfg = load_config(args.config)
    print(
        "locked v0.1 month replay — no param changes, no extra indicators",
        file=sys.stderr,
    )
    print(
        "universe: " + ", ".join(f"{s.short}({s.tier})" for s in cfg.symbols),
        file=sys.stderr,
    )
    print(
        f"sma={cfg.daily_sma} slope={cfg.sma_slope_lookback} "
        f"donchian={cfg.breakout_lookback} atr_stop={cfg.atr_stop_mult} "
        f"trail={cfg.trail_atr_mult}",
        file=sys.stderr,
    )

    if not args.no_fetch:
        try:
            print("fetching OKX 1d + 4h + funding (fail loud, never invent)...", file=sys.stderr)
            fetch_and_cache(cfg)
        except DataUnavailableError as exc:
            print(str(exc), file=sys.stderr)
            print(
                "FETCH FAILED. No fabricated prices were written. "
                "This-month report not produced.",
                file=sys.stderr,
            )
            return 1

    # Cache is now complete; still gap-fill funding (Binance vision) when fetching.
    market = load_or_fetch(cfg, fetch=not args.no_fetch)
    if not market.has_ohlcv():
        print(
            "ERROR: no usable OHLCV cache after fetch. Refusing to invent prices.",
            file=sys.stderr,
        )
        return 1

    now = pd.Timestamp(datetime.now(timezone.utc))
    try:
        result = run_backtest(market, cfg)
        sl = build_month_slice(result, market, cfg, args.year, args.month, now)
    except MonthDataError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    out = args.out or (
        repo_root() / "reports" / "v0" / f"month_{args.year:04d}_{args.month:02d}"
    )
    last = latest_available_bar(market)
    assert last is not None
    write_month_reports(sl, cfg, out, last)
    print(f"wrote reports to {out}", file=sys.stderr)
    print(f"data_asof={as_utc(now).isoformat()}", file=sys.stderr)
    print(f"window={sl.start.isoformat()} .. {sl.end.isoformat()}", file=sys.stderr)
    print(f"trade_count={len(sl.trades)}", file=sys.stderr)
    print(
        f"start_equity={sl.start_equity} end_equity={sl.end_equity} "
        f"pnl={sl.end_equity - sl.start_equity}",
        file=sys.stderr,
    )
    if sl.trades.empty:
        print("ZERO trades entered or exited in this month.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
