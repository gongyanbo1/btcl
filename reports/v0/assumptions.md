# v0.1 assumptions (modeling choices, not promises)

These are the conservative defaults used where the locked spec left a
degree of freedom. Nothing below is a return forecast.

## Data

- Source: Binance USDT-M perps via ccxt (`binanceusdm` / `binance` swap).
- Cached under `data/raw/` as CSV. If download fails, reports are written
  for empty/skipped splits and this file records the failure. Prices are
  never fabricated.
- ccxt unified OHLCV has no quote-volume field. `quote_volume` is
  approximated as `volume * close` for the 30-day eligibility sum.
- Candle timestamps are period open, UTC. Daily close_time = open + 1d.
  4h close_time = open + 4h.
- A 4h bar uses the last daily bar whose close_time <= that 4h close_time
  (`merge_asof` backward). The 20:00–00:00 4h bar therefore sees that
  day's completed daily filter; earlier 4h bars see the previous day.
- Missing historical funding at a timestamp is treated as 0 (no invented rate).
- Funding is applied at 00:00/08:00/16:00 UTC on open positions, using the
  cached rate at that timestamp when present, marked on the 4h open.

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

## Runtime notes

- CACHE MISSING or incomplete for: BTC/USDT:USDT, ETH/USDT:USDT, SOL/USDT:USDT, BNB/USDT:USDT, XRP/USDT:USDT
- EXCHANGE UNAVAILABLE — no fabricated prices written. ExchangeNotAvailable: binanceusdm GET https://fapi.binance.com/fapi/v1/exchangeInfo 451  {
  "code": 0,
  "msg": "Service unavailable from a restricted location according to 'b. Eligibility' in https://www.binance.com/en/terms. Please contact customer service if you believe you received this message in error."
}
If this is HTTP 451, Binance is blocking this location. Re-run `python -m crypto_trend_lab.fetch` from an allowed network. See data/README.md.
- LIVE DOWNLOAD FAILED. Using whatever real cache exists. NO FABRICATED PRICES. Reports on missing symbols/splits will be skipped.
- No symbol 4h data available. Backtest produced no trades.
- trade_count=0
- skip_log_n=0
- final_reserve=55000.00 (locked, initial=55000.00)
- final_swing=15000.00 (idle)
- final_trend_equity=n/a (no bars)
