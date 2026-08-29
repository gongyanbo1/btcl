# v0.1 assumptions (modeling choices, not promises)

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
- Funding is applied on a 4h open when a historical OKX rate exists at that
  timestamp (typically 00:00/08:00/16:00 UTC). ccxt maps OKX `realizedRate`
  into `fundingRate`. Cost *numbers* stay taker 5bps / core slip 5bps /
  satellite slip 10bps; they are not OKX VIP schedule.
- OKX public `funding-rate-history` only returned ~3 months of rates
  (from 2026-05-25 in this fetch). Older timestamps get funding 0. Rates
  are not invented. OKX swap listTimes observed: BTC/ETH/XRP 2019-11-12,
  SOL 2021-01-22, BNB 2022-12-23. Daily history in this fetch starts
  2020-01-01 for BTC/ETH/XRP (no 2019 klines returned).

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
- ATR trail: after each 4h close, ratchet the stop toward price to
  `close ∓ trail_atr_mult * ATR` and never loosen. Initial stop remains
  `fill ± 1.5 * ATR`. The 0.25 multiplier can tighten the stop quickly;
  it is the locked config value, not a tuned one.
- Intrabar stop uses the stop in force at the bar open (trail updates at
  the prior close). Same-bar as entry can still stop out.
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

## Runtime notes

- trade_count=1288
- skip_log_n=349
- final_reserve=55000.00 (locked, initial=55000.00)
- final_swing=15000.00 (idle)
- final_trend_equity=20990.50113812062
- Grid segment 3 (SMA ∈ {150,200,250} × lookback ∈ {15,20,30}) writes `reports/v0/grid/`. Evaluation is design+validate only. Holdout is not used. No winner is selected.
