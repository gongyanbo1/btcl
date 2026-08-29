"""Orchestrate v0.1: config → data → backtest → reports."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from crypto_trend_lab.backtest import run_backtest
from crypto_trend_lab.config import load_config
from crypto_trend_lab.data import load_or_fetch
from crypto_trend_lab.report import write_reports


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Run crypto-trend-lab v0.1 backtest")
    p.add_argument("--config", type=Path, default=None, help="YAML config path")
    p.add_argument("--no-fetch", action="store_true", help="Do not hit the network")
    p.add_argument("--out", type=Path, default=None, help="Report directory")
    args = p.parse_args(argv)

    cfg = load_config(args.config)
    print("loaded config v0_sma200_donchian20", file=sys.stderr)
    print(
        "universe: " + ", ".join(f"{s.short}({s.tier})" for s in cfg.symbols),
        file=sys.stderr,
    )

    market = load_or_fetch(cfg, fetch=not args.no_fetch)
    if not market.has_ohlcv():
        print(
            "ERROR: no usable OHLCV cache and download did not populate data. "
            "Refusing to fabricate prices. Writing skipped reports. See data/README.md.",
            file=sys.stderr,
        )
    else:
        print(f"data source={market.source}", file=sys.stderr)
        for name, sd in market.symbols.items():
            print(
                f"  {name}: daily={len(sd.daily)} fourh={len(sd.fourh)} funding={len(sd.funding)}",
                file=sys.stderr,
            )

    result = run_backtest(market, cfg)
    out = write_reports(result, cfg, out_dir=args.out)
    print(f"wrote reports to {out}", file=sys.stderr)
    print(f"trades={len(result.portfolio.trades)}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
