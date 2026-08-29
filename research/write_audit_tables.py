#!/usr/bin/env python3
"""Write by_symbol + counterfactual summaries. Default universe unchanged."""

from __future__ import annotations

import math
import sys
from pathlib import Path

import pandas as pd

from crypto_trend_lab.backtest import run_backtest
from crypto_trend_lab.broker import Trade
from crypto_trend_lab.config import SHORT_NAME, load_config, repo_root
from crypto_trend_lab.data import MarketData, load_or_fetch
from crypto_trend_lab.metrics import metrics_for_split

SPLITS = ("design", "validate", "holdout", "combined")
SHORT_ORDER = ("BTC", "ETH", "SOL", "BNB", "XRP")
FULL_BY_SHORT = {v: k for k, v in SHORT_NAME.items()}


def _restrict(market: MarketData, names: tuple[str, ...]) -> MarketData:
    return MarketData(
        symbols={k: v for k, v in market.symbols.items() if k in names},
        source=market.source,
        warnings=list(market.warnings),
    )


def _hold_hours(t: Trade) -> float:
    dt = pd.Timestamp(t.exit_time) - pd.Timestamp(t.entry_time)
    return float(dt.total_seconds() / 3600.0)


def _equity(result) -> pd.DataFrame:
    if not result.portfolio.equity_points:
        return pd.DataFrame()
    return pd.DataFrame(result.portfolio.equity_points)


def summary_rows(result) -> pd.DataFrame:
    eq = _equity(result)
    trades = result.portfolio.trades
    rows = []
    for split in SPLITS:
        m = metrics_for_split(eq, trades, split)
        if split == "combined":
            sl = trades
        else:
            sl = [t for t in trades if t.split == split]
        pf = m["profit_factor"]
        if isinstance(pf, float) and not math.isfinite(pf):
            pf = float("nan")
        rows.append(
            {
                "split": split,
                "cagr": m["cagr"],
                "max_dd": m["max_dd"],
                "trade_count": int(m["trade_count"]),
                "win_rate": m["win_rate"],
                "profit_factor": pf,
                "avg_trade": m["avg_trade"],
                "fees": float(sum(t.fees for t in sl)),
                "funding": float(sum(t.funding for t in sl)),
                "pnl": float(sum(t.pnl for t in sl)),
            }
        )
    return pd.DataFrame(rows)


def by_symbol_rows(trades: list[Trade]) -> pd.DataFrame:
    rows = []
    for short in SHORT_ORDER:
        name = FULL_BY_SHORT[short]
        for split in SPLITS:
            if split == "combined":
                sl = [t for t in trades if t.symbol == name]
            else:
                sl = [t for t in trades if t.symbol == name and t.split == split]
            n = len(sl)
            holds = [_hold_hours(t) for t in sl]
            wins = sum(1 for t in sl if t.pnl > 0)
            rows.append(
                {
                    "symbol": short,
                    "split": split,
                    "trade_count": n,
                    "win_rate": (wins / n) if n else float("nan"),
                    "pnl": float(sum(t.pnl for t in sl)),
                    "fees": float(sum(t.fees for t in sl)),
                    "funding": float(sum(t.funding for t in sl)),
                    "avg_hold_hours": (sum(holds) / n) if n else float("nan"),
                    "stop_count": sum(1 for t in sl if t.reason == "stop"),
                    "filter_flip_count": sum(1 for t in sl if t.reason == "filter_flip"),
                }
            )
    return pd.DataFrame(rows)


def main() -> int:
    cfg = load_config()
    names = tuple(s.name for s in cfg.symbols)
    print(f"default universe unchanged: {names}", file=sys.stderr)
    market = load_or_fetch(cfg, fetch=False)
    if not market.has_ohlcv():
        print("ERROR: no OHLCV cache. Refusing to fabricate prices.", file=sys.stderr)
        return 1

    out = repo_root() / "reports" / "v0"
    out.mkdir(parents=True, exist_ok=True)

    full = run_backtest(market, cfg)
    by_symbol_rows(full.portfolio.trades).to_csv(out / "by_symbol.csv", index=False)
    summary_rows(full).to_csv(out / "summary.csv", index=False)

    btc = run_backtest(_restrict(market, ("BTC/USDT:USDT",)), cfg)
    summary_rows(btc).to_csv(out / "summary_btc_only.csv", index=False)

    core = run_backtest(_restrict(market, ("BTC/USDT:USDT", "ETH/USDT:USDT")), cfg)
    summary_rows(core).to_csv(out / "summary_btc_eth.csv", index=False)

    print(f"wrote {out / 'by_symbol.csv'}", file=sys.stderr)
    print(f"wrote {out / 'summary.csv'} (column template; default universe)", file=sys.stderr)
    print(f"wrote {out / 'summary_btc_only.csv'} (counterfactual)", file=sys.stderr)
    print(f"wrote {out / 'summary_btc_eth.csv'} (counterfactual)", file=sys.stderr)
    print(f"full_trades={len(full.portfolio.trades)}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
