#!/usr/bin/env python3
"""Run trail 0.25 vs no-trail diagnosis on design+validate. No param search."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from crypto_trend_lab.config import load_config, repo_root
from crypto_trend_lab.data import load_or_fetch
from crypto_trend_lab.diagnosis import run_pair
from crypto_trend_lab.diagnosis_report import pointer_for_v0_assumptions, write_diagnosis


def _append_pointer() -> None:
    path = repo_root() / "reports" / "v0" / "assumptions.md"
    pointer = pointer_for_v0_assumptions()
    if not path.exists():
        return
    text = path.read_text()
    if "reports/v0/diagnosis/" in text:
        return
    path.write_text(text.rstrip() + "\n" + pointer + "\n")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Diagnose ATR trail vs text-faithful no-trail")
    p.add_argument("--config", type=Path, default=None)
    p.add_argument("--no-fetch", action="store_true")
    p.add_argument("--out", type=Path, default=None)
    args = p.parse_args(argv)

    cfg = load_config(args.config)
    print("diagnosis: trail_0.25 vs no_trail; window=design+validate; holdout unused",
          file=sys.stderr)
    market = load_or_fetch(cfg, fetch=not args.no_fetch)
    if not market.has_ohlcv():
        print("ERROR: no OHLCV cache. Refusing to fabricate prices.", file=sys.stderr)
        return 1
    trail_row, none_row, _, _ = run_pair(market, cfg)
    out = write_diagnosis(
        trail_row,
        none_row,
        extra_notes=[f"source={market.source}"],
        out_dir=args.out,
    )
    _append_pointer()
    print(f"wrote diagnosis to {out}", file=sys.stderr)
    print(
        f"trail_n={trail_row['trade_count']} no_trail_n={none_row['trade_count']} "
        f"trail_fees={trail_row['fee_sum']:.2f} no_trail_fees={none_row['fee_sum']:.2f}",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
