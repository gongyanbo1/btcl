"""CLI: download OKX USDT-margined perps. Fail loudly. Never fabricate prices."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from crypto_trend_lab.config import load_config
from crypto_trend_lab.data import DataUnavailableError, fetch_and_cache


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Fetch OKX USDT-M swap data for v0.1")
    p.add_argument("--config", type=Path, default=None)
    args = p.parse_args(argv)
    cfg = load_config(args.config)
    try:
        market = fetch_and_cache(cfg)
    except DataUnavailableError as exc:
        print(str(exc), file=sys.stderr)
        print(
            "FETCH FAILED. No fabricated prices were written. See data/README.md.",
            file=sys.stderr,
        )
        return 1
    for name, sd in market.symbols.items():
        print(
            f"{name}: daily={len(sd.daily)} fourh={len(sd.fourh)} funding={len(sd.funding)}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
