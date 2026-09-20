"""Slice a locked v0.1 backtest to one calendar month. No param changes."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from crypto_trend_lab.backtest import BacktestResult
from crypto_trend_lab.broker import Trade
from crypto_trend_lab.config import SHORT_NAME, Config
from crypto_trend_lab.data import MarketData
from crypto_trend_lab.metrics import max_drawdown

LOCKED_SHORT_ORDER = ("BTC", "ETH", "SOL", "BNB", "XRP")
TRADE_COLS = [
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
    "status",
]
EQUITY_COLS = [
    "timestamp",
    "split",
    "trend_equity",
    "reserve_equity",
    "swing_equity",
    "account_equity",
    "open_positions",
]


class MonthDataError(RuntimeError):
    """Raised when September (or the requested month) cannot be replayed from real bars."""


def as_utc(ts) -> pd.Timestamp:
    t = pd.Timestamp(ts)
    if t.tzinfo is None:
        return t.tz_localize("UTC")
    return t.tz_convert("UTC")


def month_bounds(year: int, month: int) -> tuple[pd.Timestamp, pd.Timestamp]:
    start = pd.Timestamp(year=year, month=month, day=1, tz="UTC")
    if month == 12:
        end_exclusive = pd.Timestamp(year=year + 1, month=1, day=1, tz="UTC")
    else:
        end_exclusive = pd.Timestamp(year=year, month=month + 1, day=1, tz="UTC")
    return start, end_exclusive


def latest_available_bar(market: MarketData) -> pd.Timestamp | None:
    last: pd.Timestamp | None = None
    for sd in market.symbols.values():
        for frame in (sd.daily, sd.fourh):
            if frame is None or frame.empty:
                continue
            ts = as_utc(frame["timestamp"].max())
            if last is None or ts > last:
                last = ts
    return last


def require_month_coverage(
    market: MarketData,
    start: pd.Timestamp,
    now: pd.Timestamp,
    min_daily_warmup: int,
) -> pd.Timestamp:
    """Fail loudly if Sep (or requested month) bars / SMA warmup are missing."""
    if not market.has_ohlcv():
        raise MonthDataError(
            "NO USABLE OHLCV. Refusing to invent prices. Fetch OKX 1d+4h+funding first."
        )
    last = latest_available_bar(market)
    if last is None:
        raise MonthDataError("NO BAR TIMESTAMPS. Refusing to invent prices.")
    if last < start:
        raise MonthDataError(
            f"Latest cached bar is {last.isoformat()} — before month start "
            f"{start.isoformat()}. Fetch failed to deliver this-month OKX data. "
            "No fabricated prices."
        )
    for name, sd in market.symbols.items():
        if sd.daily is None or sd.daily.empty or sd.fourh is None or sd.fourh.empty:
            raise MonthDataError(
                f"{name}: empty OHLCV after fetch. Refusing to invent prices."
            )
        daily_before = sd.daily[pd.to_datetime(sd.daily["timestamp"], utc=True) < start]
        if len(daily_before) < min_daily_warmup:
            raise MonthDataError(
                f"{name}: only {len(daily_before)} daily bars before {start.date()} "
                f"(need {min_daily_warmup} for SMA{min_daily_warmup}). "
                "Warm-up cache is incomplete. Not inventing history."
            )
        fourh_in = sd.fourh[pd.to_datetime(sd.fourh["timestamp"], utc=True) >= start]
        if fourh_in.empty:
            raise MonthDataError(
                f"{name}: no 4h bars on/after {start.isoformat()}. "
                "This-month window is empty. Not inventing prices."
            )
    window_end = min(last, as_utc(now))
    return window_end


def _equity_frame(result: BacktestResult) -> pd.DataFrame:
    if not result.portfolio.equity_points:
        return pd.DataFrame(columns=EQUITY_COLS)
    df = pd.DataFrame(result.portfolio.equity_points)
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
    return df.sort_values("timestamp").reset_index(drop=True)


def slice_equity(equity: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
    if equity.empty:
        return pd.DataFrame(columns=EQUITY_COLS)
    mask = (equity["timestamp"] >= start) & (equity["timestamp"] <= end)
    return equity.loc[mask].copy().reset_index(drop=True)


def start_equity_at(equity: pd.DataFrame, start: pd.Timestamp) -> float | None:
    """Trend sleeve at month open: last point strictly before start, else first in-month."""
    if equity.empty:
        return None
    prior = equity[equity["timestamp"] < start]
    if not prior.empty:
        return float(prior.iloc[-1]["trend_equity"])
    in_month = equity[equity["timestamp"] >= start]
    if in_month.empty:
        return None
    return float(in_month.iloc[0]["trend_equity"])


def trade_overlaps_window(trade: Trade, start: pd.Timestamp, end: pd.Timestamp) -> bool:
    entry = as_utc(trade.entry_time)
    exit_ = as_utc(trade.exit_time)
    entered = start <= entry <= end
    exited = start <= exit_ <= end
    return entered or exited


def is_still_open(trade: Trade, last_bar: pd.Timestamp) -> bool:
    """end_of_data flatten on the last available bar is an open mark, not a live exit."""
    if trade.reason != "end_of_data":
        return False
    return as_utc(trade.exit_time) >= last_bar


@dataclass
class MonthSlice:
    year: int
    month: int
    start: pd.Timestamp
    end: pd.Timestamp
    data_asof: pd.Timestamp
    equity: pd.DataFrame
    trades: pd.DataFrame
    summary: pd.DataFrame
    by_symbol: pd.DataFrame
    start_equity: float
    end_equity: float
    notes: list[str]


def build_month_slice(
    result: BacktestResult,
    market: MarketData,
    cfg: Config,
    year: int,
    month: int,
    now: pd.Timestamp,
) -> MonthSlice:
    start, _excl = month_bounds(year, month)
    window_end = require_month_coverage(market, start, now, cfg.min_daily_bars)
    last_bar = latest_available_bar(market)
    assert last_bar is not None

    equity_all = _equity_frame(result)
    if equity_all.empty:
        raise MonthDataError(
            "Backtest produced no equity path. Cannot report this month. "
            "Prices were not invented."
        )
    month_eq = slice_equity(equity_all, start, window_end)
    if month_eq.empty:
        raise MonthDataError(
            f"No equity points in [{start.isoformat()} .. {window_end.isoformat()}]. "
            "Not inventing a flat curve from missing bars."
        )

    start_eq = start_equity_at(equity_all, start)
    if start_eq is None:
        start_eq = float(month_eq.iloc[0]["trend_equity"])
    end_eq = float(month_eq.iloc[-1]["trend_equity"])
    pnl = end_eq - start_eq
    dd = max_drawdown(month_eq.set_index("timestamp")["trend_equity"].astype(float))

    overlapping = [
        t for t in result.portfolio.trades if trade_overlaps_window(t, start, window_end)
    ]
    trade_rows = []
    for t in overlapping:
        open_now = is_still_open(t, last_bar)
        trade_rows.append(
            {
                "symbol": t.symbol,
                "side": t.side,
                "entry_time": as_utc(t.entry_time).isoformat(),
                "exit_time": as_utc(t.exit_time).isoformat(),
                "entry_px": t.entry_px,
                "exit_px": t.exit_px,
                "qty": t.qty,
                "fees": t.fees,
                "funding": t.funding,
                "pnl": t.pnl,
                "reason": "open" if open_now else t.reason,
                "split": t.split,
                "status": "open" if open_now else "closed",
            }
        )
    trades_df = pd.DataFrame(trade_rows, columns=TRADE_COLS)

    closed = [r for r in trade_rows if r["status"] == "closed"]
    closed_n = len(closed)
    wins = sum(1 for r in closed if r["pnl"] > 0)
    win_rate = (wins / closed_n) if closed_n else float("nan")
    fees = float(sum(r["fees"] for r in trade_rows))
    funding = float(sum(r["funding"] for r in trade_rows))

    summary = pd.DataFrame(
        [
            {
                "month": f"{year:04d}-{month:02d}",
                "window_start_utc": start.isoformat(),
                "window_end_utc": window_end.isoformat(),
                "pnl": pnl,
                "fees": fees,
                "funding": funding,
                "trade_count": len(trade_rows),
                "win_rate": win_rate,
                "max_dd_in_month": dd,
                "start_equity": start_eq,
                "end_equity": end_eq,
            }
        ]
    )

    by_rows = []
    for short in LOCKED_SHORT_ORDER:
        full = next(k for k, v in SHORT_NAME.items() if v == short)
        sl = [r for r in trade_rows if r["symbol"] == full]
        cl = [r for r in sl if r["status"] == "closed"]
        n_cl = len(cl)
        by_rows.append(
            {
                "symbol": short,
                "trade_count": len(sl),
                "open_count": sum(1 for r in sl if r["status"] == "open"),
                "win_rate": (sum(1 for r in cl if r["pnl"] > 0) / n_cl) if n_cl else float("nan"),
                "pnl": float(sum(r["pnl"] for r in sl)),
                "fees": float(sum(r["fees"] for r in sl)),
                "funding": float(sum(r["funding"] for r in sl)),
                "stop_count": sum(1 for r in sl if r["reason"] == "stop"),
                "filter_flip_count": sum(1 for r in sl if r["reason"] == "filter_flip"),
            }
        )
    by_symbol = pd.DataFrame(by_rows)

    notes = list(result.warnings)
    notes.append(
        f"month_window={start.isoformat()} .. {window_end.isoformat()} "
        f"(latest_available_bar={last_bar.isoformat()})"
    )
    notes.append(f"data_asof_utc={now.isoformat()}")
    notes.append(f"market_source={market.source}")
    notes.append(
        "This is a locked-config replay on historical OKX bars, not a live account."
    )
    notes.append(
        "start_equity is trend-sleeve equity at the last 4h mark before the month "
        "(else first in-month point). end_equity is the last in-month mark. "
        "pnl = end_equity - start_equity (mark-to-market, includes open positions)."
    )
    notes.append(
        "fees/funding on trades.csv are full-trade totals for any trade that "
        "entered or exited in the month (carry-in trades include pre-month cashflows). "
        "summary.pnl is the month equity path, not the sum of those trade pnls."
    )
    if not trade_rows:
        notes.append(
            "ZERO signals/trades entered or exited in this month. "
            "Equity path is still written (flat is a valid result)."
        )
    return MonthSlice(
        year=year,
        month=month,
        start=start,
        end=window_end,
        data_asof=as_utc(now),
        equity=month_eq,
        trades=trades_df,
        summary=summary,
        by_symbol=by_symbol,
        start_equity=start_eq,
        end_equity=end_eq,
        notes=notes,
    )


def _plot_month_equity(equity: pd.DataFrame, path: Path, title: str) -> None:
    fig, ax = plt.subplots(figsize=(10, 4))
    if equity.empty:
        ax.set_title(f"{title}: no data")
    else:
        ax.plot(
            pd.to_datetime(equity["timestamp"]),
            equity["trend_equity"],
            color="black",
            lw=1.0,
        )
        ax.set_title(title)
    ax.set_xlabel("time (UTC)")
    ax.set_ylabel("trend_equity")
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=120)
    plt.close(fig)


ASSUMPTIONS = """# v0.1 this-month replay — {month_label}

This folder is a **replay** of the locked v0.1 paper backtest on historical
OKX USDT-M bars. It is **not** a live trading account, not a broker statement,
and not a return promise.

## Data as-of

- Generated (UTC): {data_asof}
- Month window (UTC): {window_start} through {window_end}
- Latest available OKX bar in this fetch: {latest_bar}
- Venue: OKX USDT-margined perpetual swaps via ccxt (`BTC/USDT:USDT`, …).
  Native ids `*-USDT-SWAP`. Prices were downloaded, never invented.
- Cache: `data/raw/` 1d + 4h + funding, extended from existing history.
- Warm-up: each symbol has ≥ {min_daily_bars} daily bars before the month
  start so SMA{min_daily_bars} / ATR(14) / Donchian 20 are defined.
- Funding: OKX public history (~3 months) plus Binance USDT-M
  `data.binance.vision` monthly gap-fill. OKX wins on overlap. Missing
  timestamps are treated as 0. Rates are not invented.

## Locked parameters (unchanged — config/v0.yaml)

- Universe: BTC ETH SOL BNB XRP (OKX USDT swaps). Core BTC/ETH; satellite SOL/BNB/XRP.
- Daily SMA {daily_sma} + slope {sma_slope}; 4h Donchian {breakout} close breakout
  (prior {breakout} bars only).
- Stop {atr_stop} × ATR({atr_period}) on 4h. Trail OFF (`trail_atr_mult={trail}`).
- Signal on close; fill next open. Taker {taker}; core slip {slip_core}; satellite slip {slip_sat}.
- Risk 0.7%/symbol of trend-sleeve equity; cluster 1.5%; max 3 positions / 2 same direction.
- Leverage cap 3x, isolated. Reserve 55% and swing 15% idle / untouchable.
- Satellites require BTC daily filter in the same direction.
- Starting account equity 100000; this month's start/end equity are the
  **continuous** trend-sleeve marks (capital is not reset on 2026-09-01).

## What the CSVs mean

- `summary.csv`: one row for the month. `pnl` = end_equity − start_equity on
  the trend sleeve. `max_dd_in_month` is drawdown of the in-month equity path
  only. `fees` / `funding` / `trade_count` use trades that entered **or**
  exited in the window (including still-open marks).
- `trades.csv`: those overlapping trades. Still-open positions (engine
  `end_of_data` flatten at the last bar) are `status=open`, `reason=open`.
- `by_symbol.csv`: same overlap, one row per locked coin (zeros if no trade).
- `equity_curve.csv` / `.png`: 4h trend-sleeve path inside the month window.

{zero_note}

## Runtime notes

{runtime_notes}
"""


def write_month_reports(
    slice_: MonthSlice,
    cfg: Config,
    out_dir: Path,
    latest_bar: pd.Timestamp,
) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    slice_.summary.to_csv(out_dir / "summary.csv", index=False)
    slice_.trades.to_csv(out_dir / "trades.csv", index=False)
    slice_.by_symbol.to_csv(out_dir / "by_symbol.csv", index=False)
    eq = slice_.equity.copy()
    if not eq.empty:
        eq["timestamp"] = pd.to_datetime(eq["timestamp"], utc=True)
    eq.to_csv(out_dir / "equity_curve.csv", index=False)
    _plot_month_equity(
        slice_.equity,
        out_dir / "equity_curve.png",
        f"v0.1 trend equity {slice_.year:04d}-{slice_.month:02d} (replay)",
    )
    zero_note = ""
    if slice_.trades.empty:
        zero_note = (
            "There were **zero** entries or exits overlapping this month. "
            "The equity path is still written (a flat sleeve is a valid replay)."
        )
    runtime = "\n".join(f"- {n}" for n in slice_.notes) if slice_.notes else "- none"
    text = ASSUMPTIONS.format(
        month_label=f"{slice_.year:04d}-{slice_.month:02d}",
        data_asof=slice_.data_asof.isoformat(),
        window_start=slice_.start.isoformat(),
        window_end=slice_.end.isoformat(),
        latest_bar=as_utc(latest_bar).isoformat(),
        min_daily_bars=cfg.min_daily_bars,
        daily_sma=cfg.daily_sma,
        sma_slope=cfg.sma_slope_lookback,
        breakout=cfg.breakout_lookback,
        atr_stop=cfg.atr_stop_mult,
        atr_period=cfg.atr_period,
        trail=cfg.trail_atr_mult,
        taker=cfg.taker_fee,
        slip_core=cfg.slippage_core,
        slip_sat=cfg.slippage_satellite,
        zero_note=zero_note,
        runtime_notes=runtime,
    )
    (out_dir / "assumptions.md").write_text(text)
    return out_dir
