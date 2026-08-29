"""Write reports/v0/. Numbers and assumptions only."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from crypto_trend_lab.backtest import BacktestResult
from crypto_trend_lab.config import Config, repo_root
from crypto_trend_lab.metrics import metrics_for_split, per_symbol_contribution

ASSUMPTIONS = """# v0.1 assumptions (modeling choices, not promises)

These are the conservative defaults used where the locked spec left a
degree of freedom. Nothing below is a return forecast.

## Data

- Source: OKX USDT-margined perpetual swaps via ccxt (`okx`, defaultType=swap).
  Venue change is a data-source assumption, not a strategy change. Public
  symbols stay `BTC/USDT:USDT` etc.; native ids are `*-USDT-SWAP`.
- Cached under `data/raw/` as CSV. If download fails, reports are written
  for empty/skipped splits and this file records the failure. Prices are
  never fabricated.
- ccxt unified OHLCV has no quote-volume field. `quote_volume` is
  approximated as `volume * close` (ccxt volume treated as base units;
  OKX contractSize is not applied). Used for the 30-day eligibility sum.
- Candle timestamps are period open, UTC. Daily close_time = open + 1d.
  4h close_time = open + 4h.
- A 4h bar uses the last daily bar whose close_time <= that 4h close_time
  (`merge_asof` backward). The 20:00–00:00 4h bar therefore sees that
  day's completed daily filter; earlier 4h bars see the previous day.
- Missing historical funding at a timestamp is treated as 0 (no invented rate).
- Funding is applied on a 4h open when a cached historical rate exists at
  that timestamp (typically 00:00/08:00/16:00 UTC).
- Funding sources (data, not strategy): (1) OKX public
  `funding-rate-history` via ccxt (this fetch: from 2026-05-25, ~3 months);
  (2) gap-fill from Binance USDT-M public monthly `fundingRate` zips at
  `data.binance.vision` (`config/v0.yaml` key `data.funding_gapfill:
  binance_vision`). OKX wins on the same timestamp. Rates are not
  invented. 404 months (pre-listing) are skipped.
- Cost *numbers* stay taker 5bps / core slip 5bps / satellite slip 10bps;
  they are not OKX or Binance VIP schedules.
- OKX swap listTimes observed: BTC/ETH/XRP 2019-11-12, SOL 2021-01-22,
  BNB 2022-12-23. Daily history in this fetch starts 2020-01-01 for
  BTC/ETH/XRP (no 2019 klines returned).

## Signals

- Daily 200SMA and 5-day SMA slope use closes through D inclusive.
- Donchian 20 uses prior completed 4h highs/lows only (`shift(1).rolling(20)`).
- ATR(14) is Wilder (ewm alpha=1/14, min_periods=14), bars through t inclusive.
- Signal is known at 4h close; orders queue for the next 4h open.
- Core symbols use their own daily filter.
- Satellites require BTC daily filter in the same direction AND their own
  daily filter in that direction. When BTC is ranging, no new satellite
  entries. Satellites flatten if BTC or own filter leaves the position side.

## Execution / broker

- Fill at next open * (1 ± slippage). Buy side (long entry / short cover)
  pays up; sell side pays down.
- Taker fee on fill notional, charged at entry and exit.
- Isolated margin. Prefer 1x when trend cash covers notional; otherwise
  leverage up to 3x. If 3x still cannot host the risk-inverted size, notional
  is capped and risk is smaller than 0.7%.
- `account.risk_per_trade` (1%) is present in the locked YAML and is unused.
  v0.1 sizes with `risk_per_symbol` = 0.7% of current trend-sleeve equity.
- Risk base is mark-to-market trend-sleeve equity (cash + isolated margin +
  unrealized), not the full 100k and not the reserve.
- Reserve (55%) and swing (15%) never change. Losses cannot pull from reserve.
- Same-direction cluster cap 1.5% of current trend equity. Max 3 positions,
  max 2 same direction. Caps checked at fill time, processing order
  BTC, ETH, SOL, BNB, XRP.
- Daily halt: UTC day, 3% of trend equity at day start. Weekly halt: ISO
  week (Monday UTC), 7% of trend equity at week start. Halts block new
  entries only; existing positions still stop / flatten.
- Liquidation approx: distance = 1/leverage - 0.5% buffer. Forced flatten
  only if the bar *opens* through that price (gap). A continuous path is
  assumed to hit the stop first.
- Stop fill: if the bar opens through the stop, fill at that open (then
  slippage); else fill at the stop price (then slippage).
- ATR trail is **off** when `trail_atr_mult <= 0`. That is the
  text-faithful v0.1 default (spec-compliance fix, not a tuned value).
  A positive multiplier would ratchet the stop to `close ∓ mult * ATR`
  after each 4h close; diagnosis showed that extra caused fee/churn
  death. See `reports/v0/diagnosis/`.
- Intrabar stop uses the initial 1.5 ATR stop in force at the bar open.
  Same-bar as entry can still stop out. Filter-flip exits fill at the
  next 4h open.
- Open positions at end of available data flatten at the last close
  (`reason=end_of_data`). No extra candle is invented.
- Min notional $10; smaller sizes are skipped.
- Equity curve is sampled at each 4h close on the union clock.
- Split tag on a trade is the split of the entry timestamp. Combined
  metrics use the continuous path; per-split CAGR/max_dd slice the curve.
  Capital is not reset at split boundaries.
- Holdout numbers may appear. They were not used to choose parameters.
- Walk-forward segment 2 (fixed locked params, no grid) writes
  `reports/v0/wf/`. Holdout is unused for selection and for WFE.
- Grid segment 3 (SMA ∈ {{150,200,250}} × lookback ∈ {{15,20,30}}) writes
  `reports/v0/grid/`. Design+validate only. No winner. Holdout unused.
  Historical artifact under trail 0.25. All 9 Sharpes negative: no
  usable plateau. Locked SMA 200 / lookback 20 is the written spec,
  not a selected cell.
- Diagnosis (trail 0.25 vs no-trail, design+validate) is under
  `reports/v0/diagnosis/`. Text-faithful v0.1 has no ATR trail.

## Runtime notes

{runtime_notes}
"""


def default_report_dir() -> Path:
    return repo_root() / "reports" / "v0"


def _trades_frame(result: BacktestResult) -> pd.DataFrame:
    rows = []
    for t in result.portfolio.trades:
        rows.append(
            {
                "symbol": t.symbol,
                "side": t.side,
                "entry_time": t.entry_time,
                "exit_time": t.exit_time,
                "entry_px": t.entry_px,
                "exit_px": t.exit_px,
                "qty": t.qty,
                "fees": t.fees,
                "funding": t.funding,
                "pnl": t.pnl,
                "reason": t.reason,
                "split": t.split,
            }
        )
    if not rows:
        return pd.DataFrame(
            columns=[
                "symbol",
                "side",
                "entry_time",
                "exit_time",
                "entry_px",
                "exit_px",
                "qty",
                "fees",
                "funding",
                "pnl",
                "reason",
                "split",
            ]
        )
    return pd.DataFrame(rows)


def _equity_frame(result: BacktestResult) -> pd.DataFrame:
    if not result.portfolio.equity_points:
        return pd.DataFrame(
            columns=[
                "timestamp",
                "split",
                "trend_equity",
                "reserve_equity",
                "swing_equity",
                "account_equity",
                "open_positions",
            ]
        )
    return pd.DataFrame(result.portfolio.equity_points)


def _metrics_frame(equity: pd.DataFrame, result: BacktestResult, cfg: Config) -> pd.DataFrame:
    names = [s.name for s in cfg.splits] + ["combined"]
    rows = []
    for name in names:
        m = metrics_for_split(equity, result.portfolio.trades, name)
        rows.append({"split": name, **m})
    return pd.DataFrame(rows)


def _plot_equity(equity: pd.DataFrame, path: Path) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(11, 7), sharey=False)
    panels = [
        ("design", axes[0, 0]),
        ("validate", axes[0, 1]),
        ("holdout", axes[1, 0]),
        ("combined", axes[1, 1]),
    ]
    for name, ax in panels:
        if equity.empty:
            ax.set_title(f"{name}: no data")
            ax.set_xlabel("time")
            ax.set_ylabel("trend_equity")
            continue
        if name == "combined":
            sl = equity
        else:
            sl = equity[equity["split"] == name]
        if sl.empty:
            ax.set_title(f"{name}: no data")
        else:
            ax.plot(pd.to_datetime(sl["timestamp"]), sl["trend_equity"], color="black", lw=1.0)
            ax.set_title(name)
        ax.set_xlabel("time")
        ax.set_ylabel("trend_equity")
        ax.grid(True, alpha=0.3)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=120)
    plt.close(fig)


def write_reports(
    result: BacktestResult,
    cfg: Config,
    out_dir: Path | None = None,
    extra_notes: list[str] | None = None,
) -> Path:
    out = out_dir or default_report_dir()
    out.mkdir(parents=True, exist_ok=True)

    trades = _trades_frame(result)
    equity = _equity_frame(result)
    metrics = _metrics_frame(equity, result, cfg)
    contrib = per_symbol_contribution(result.portfolio.trades)

    trades.to_csv(out / "trades.csv", index=False)
    equity.to_csv(out / "equity_curve.csv", index=False)
    metrics.to_csv(out / "metrics.csv", index=False)
    contrib.to_csv(out / "per_symbol_contribution.csv", index=False)
    _plot_equity(equity, out / "equity_curve.png")

    notes = list(result.warnings)
    if extra_notes:
        notes.extend(extra_notes)
    notes.append("config_file=config/v0.yaml (playbook settings.yaml → this file)")
    notes.append(f"trail_atr_mult={cfg.trail_atr_mult} (0 means off)")
    notes.append(f"daily_sma={cfg.daily_sma} breakout_lookback={cfg.breakout_lookback} atr_stop_mult={cfg.atr_stop_mult}")
    notes.append(f"trade_count={len(result.portfolio.trades)}")
    notes.append(f"skip_log_n={len(result.portfolio.skip_log)}")
    notes.append(
        f"final_reserve={result.portfolio.reserve:.2f} "
        f"(locked, initial={cfg.initial_reserve():.2f})"
    )
    notes.append(f"final_swing={result.portfolio.swing:.2f} (idle)")
    if result.portfolio.equity_points:
        last = result.portfolio.equity_points[-1]
        notes.append(f"final_trend_equity={last['trend_equity']}")
    else:
        notes.append("final_trend_equity=n/a (no bars)")
    runtime = "\n".join(f"- {n}" for n in notes) if notes else "- none"
    (out / "assumptions.md").write_text(ASSUMPTIONS.format(runtime_notes=runtime))
    if result.portfolio.trades or (not equity.empty):
        (out / "status.txt").write_text("RAN_WITH_OHLCV\n")
    else:
        (out / "status.txt").write_text(
            "NO_MARKET_DATA — splits skipped; prices were not fabricated.\n"
        )
    return out
