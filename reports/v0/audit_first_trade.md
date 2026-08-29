# Audit: BTC/USDT:USDT long 2020-07-26 12:00 UTC

Source: cached OKX 4h OHLCV (`data/raw/BTCUSDTUSDT_4h.csv`) plus
`compute_symbol_signals` / `make_fill` / `stop_raw_price` in the frozen
v0.1 engine. Config: `config/v0.yaml` (daily_sma=200, breakout_lookback=20,
atr_period=14, atr_stop_mult=1.5, trail_atr_mult=0, core slippage=0.0005).
Not a parameter change. Not a return forecast.

## Trade in trades.csv

- symbol: BTC/USDT:USDT
- side: long
- entry_time: 2020-07-26 12:00:00+00:00
- exit_time: 2020-07-26 12:00:00+00:00
- entry_px: 9980.988
- exit_px: 9816.370013423777
- reason: stop
- split: design

## Signal 4h bar (close)

- timestamp: 2020-07-26 08:00:00+00:00
- open: 9716.5
- high: 10233.1
- low: 9701.3
- close: 9976.0
- daily_regime: long
- long_breakout: True (close 9976.0 > prior_20 high 9737.0; current bar
  excluded from the Donchian window)
- ATR(14) Wilder through this bar inclusive: 106.47156416623147

The 12:00 bar is **not** a long breakout (close 9961.8 < prior high 10233.1).

## Fill (next 4h open)

- fill bar timestamp: 2020-07-26 12:00:00+00:00
- open used for the fill: 9976.0
- that fill bar high: 9985.8
- that fill bar low: 9800.0
- that fill bar close: 9961.8
- long entry slippage: raw_open * (1 + 0.0005)
- fill price: 9976.0 * 1.0005 = 9980.988
  (matches trades.csv entry_px)

## Stop (1.5 ATR from fill)

- ATR bar: the **signal** bar (2020-07-26 08:00), stored on the pending
  entry; not the fill bar’s ATR (112.1378810115006)
- formula: stop = fill_price − 1.5 × ATR[signal]
- 1.5 × 106.47156416623147 = 159.7073462493472
- stop = 9980.988 − 159.7073462493472 = 9821.280653750651
- fill-bar open 9976.0 is above the stop (no gap-through)
- fill-bar low 9800.0 ≤ 9821.280653750651 → intrabar stop hit
- exit raw = stop; sell slippage: stop * (1 − 0.0005)
- exit_px = 9821.280653750651 * 0.9995 = 9816.370013423777
  (matches trades.csv)

Same-bar stop after entry is the engine’s documented path: entries fill
at this bar’s open, then step 3 checks this bar’s high/low against the
initial stop.

## Verdict

next-open fill, stopped inside the same 4h bar (legal)

Engine unchanged. Fill timing is signal-on-close / fill-next-open.
This is not look-ahead.
