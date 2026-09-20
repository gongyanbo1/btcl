# v0.1 this-month replay — 2026-09

This folder is a **replay** of the locked v0.1 paper backtest on historical
OKX USDT-M bars. It is **not** a live trading account, not a broker statement,
and not a return promise.

## Data as-of

- Generated (UTC): 2026-09-20T06:01:26.097097+00:00
- Month window (UTC): 2026-09-01T00:00:00+00:00 through 2026-09-20T04:00:00+00:00
- Latest available OKX bar in this fetch: 2026-09-20T04:00:00+00:00
- Venue: OKX USDT-margined perpetual swaps via ccxt (`BTC/USDT:USDT`, …).
  Native ids `*-USDT-SWAP`. Prices were downloaded, never invented.
- Cache: `data/raw/` 1d + 4h + funding, extended from existing history.
- Warm-up: each symbol has ≥ 200 daily bars before the month
  start so SMA200 / ATR(14) / Donchian 20 are defined.
- Funding: OKX public history (~3 months) plus Binance USDT-M
  `data.binance.vision` monthly gap-fill. OKX wins on overlap. Missing
  timestamps are treated as 0. Rates are not invented.

## Locked parameters (unchanged — config/v0.yaml)

- Universe: BTC ETH SOL BNB XRP (OKX USDT swaps). Core BTC/ETH; satellite SOL/BNB/XRP.
- Daily SMA 200 + slope 5; 4h Donchian 20 close breakout
  (prior 20 bars only).
- Stop 1.5 × ATR(14) on 4h. Trail OFF (`trail_atr_mult=0.0`).
- Signal on close; fill next open. Taker 0.0005; core slip 0.0005; satellite slip 0.001.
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



## Runtime notes

- Funding gap-fill source=binance_vision (data.binance.vision monthly fundingRate zips). OKX rows win on the same timestamp. Venue mismatch is a data-source assumption, not a strategy change. Rates are not invented.
- BTC/USDT:USDT: okx_funding_n=284 vision_n=7305 merged_n=7363
- ETH/USDT:USDT: okx_funding_n=284 vision_n=7305 merged_n=7363
- SOL/USDT:USDT: okx_funding_n=284 vision_n=6610 merged_n=6668
- BNB/USDT:USDT: okx_funding_n=284 vision_n=7184 merged_n=7242
- XRP/USDT:USDT: okx_funding_n=284 vision_n=7289 merged_n=7347
- month_window=2026-09-01T00:00:00+00:00 .. 2026-09-20T04:00:00+00:00 (latest_available_bar=2026-09-20T04:00:00+00:00)
- data_asof_utc=2026-09-20T06:01:26.097097+00:00
- market_source=cache
- This is a locked-config replay on historical OKX bars, not a live account.
- start_equity is trend-sleeve equity at the last 4h mark before the month (else first in-month point). end_equity is the last in-month mark. pnl = end_equity - start_equity (mark-to-market, includes open positions).
- fees/funding on trades.csv are full-trade totals for any trade that entered or exited in the month (carry-in trades include pre-month cashflows). summary.pnl is the month equity path, not the sum of those trade pnls.
