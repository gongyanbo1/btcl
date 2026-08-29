# crypto-trend-lab v0.1 — project spec

Runnable research lab only. Not a live trading system. Not an optimizer.
No machine learning. No extra indicators. No parameter search.
One shared parameter set for the whole market. No per-coin params.

If a modeling choice is underspecified, the conservative market-standard
choice is used and recorded in `reports/v0/assumptions.md`.

## Locked rules (all must remain true)

1. Ship a runnable v0.1 only. No optimization, no machine learning, no extra indicators.
2. Signal is confirmed on bar close; fill is at the NEXT bar's open. Tests must prove there is no look-ahead / future function. Changing future candles must not change past signals.
3. Costs: taker fee, slippage, and historical funding rates. Core slippage 0.05%, satellite slippage 0.10%.
4. Position size is inverted from risk (risk / stop distance). Leverage cap 3x. Isolated margin. Never use reserve capital to cover losses.
5. Data splits are hardcoded: design 2019-2021, validate 2022-2024, holdout 2025 to present. Holdout metrics MAY be computed. Nothing may be tuned using holdout.
6. Universe is locked: core = BTC, ETH; satellite = SOL, BNB, XRP. Do not add any other coins.
7. Strategy is locked:
   - Daily 200SMA sets direction (long if close > SMA and SMA slope over 5 days is up; short if close < SMA and slope is down; otherwise ranging / no new entries).
   - Entry on 4h 20-period close breakout (Donchian: close breaks prior 20-bar high/low, not including the current bar).
   - Stop = 1.5 * ATR(14) on the 4h series.
   - Exit when the daily filter flips (including into ranging).
   - Written stop/exit is initial 1.5 ATR stop plus filter-flip flatten only.
     `trail_atr_mult: 0` means off (text-faithful v0.1). A non-zero value
     is an extra vs the written rules and is not the default.
   - Satellites MUST be in the same direction as the BTC daily filter. When BTC is ranging, satellites may NOT open new positions.
8. Portfolio risk:
   - Risk per symbol 0.7% of trend budget equity
   - Same-direction cluster cap 1.5%
   - Max 3 open positions, max 2 same direction
   - FORBIDDEN: opening 5 coins at 1% each
   - One shared parameter set for the whole market. No per-coin params.
9. No new entry on a symbol if it has fewer than 200 daily bars, or if 30-day perpetual quote volume is below $200M.
10. Output reports under `reports/v0/`: csv, png, and `assumptions.md`.
11. Provide pytest. Tests MUST prove that mutating future klines does not change past signals.
12. Data: pull OKX USDT-margined perpetual swaps via ccxt for 1d, 4h, and funding. If the network is unavailable, use CSV placeholders and fail loudly — NEVER fabricate prices. Venue is a data-source assumption, not a strategy change. OKX public funding history is ~3 months; gaps may be filled from the public Binance USDT-M `data.binance.vision` monthly fundingRate archive (`config/v0.yaml` `data.funding_gapfill`). Locked config file is `config/v0.yaml` (the playbook's `settings.yaml`).
13. Do not promise annualized returns. Reports list numbers and assumptions only.

## Capital

- Starting equity: 100000
- Reserve 55% is locked and MUST NOT be used to cover losses or size positions
- This v0 strategy trades only the trend budget (30% = 30000 at start)
- Swing budget (15%) is unused in v0.1 — leave it idle
- Risk is computed against the trend budget (starting equity * trend_budget_pct), not against full 100k
- Daily loss halt 3% and weekly loss halt 7% of the trend budget: stop opening new trades for the rest of that day/week if hit
- If a stop would require >3x leverage to hit the risk target, cap notional at 3x and accept smaller risk
- Isolated margin
- Liquidation buffer 0.5% — if price would breach liq (approx 1/leverage - buffer), flatten as a forced exit and record it

## Signals (no look-ahead)

- Daily filter at date D uses only daily bars with timestamp <= D close
- SMA(200) of close. Slope = SMA[D] - SMA[D - 5]
  - `long_regime`: close > sma AND slope > 0
  - `short_regime`: close < sma AND slope < 0
  - else: ranging
- 4h breakout at bar t uses ONLY the prior `breakout_lookback` completed 4h bars (t-lookback ... t-1), not bar t's high/low
  - Long if close[t] > max(high[t-lookback:t])
  - Short if close[t] < min(low[t-lookback:t])
- Signal known at t close; fill at t+1 open
- ATR(14) at t uses bars through t inclusive
- Stop distance = 1.5 * ATR[t] from fill price
- When daily filter flips, flatten at next 4h open

## Broker / backtest

- Bar-by-bar on the 4h clock
- Apply funding on each funding timestamp to open positions using historical funding rates
- Fill price = next open * (1 ± slippage) depending on side, plus taker fee on notional
- Record trades with: symbol, side, entry_time, exit_time, entry_px, exit_px, qty, fees, funding, pnl, reason, split
- Enforce position/risk caps before sending an order. Skip if it would breach caps

## Reports (`reports/v0/`)

For design, validate, and holdout separately (and combined, clearly labeled):

- `equity_curve.csv` / `equity_curve.png`
- `trades.csv`
- `metrics.csv` (cagr, max_dd, trade_count, win_rate, profit_factor, avg_trade — numbers only)
- `per_symbol_contribution.csv`
- `assumptions.md` listing every modeling choice

NEVER write sentences like "this will make X% a year".

## Walk-forward (segment 2)

`research/run_wf.py` evaluates the locked v0.1 parameter set on a rolling
schedule: train 24 months, test 6 months, step 6 months. No grid. No
selection in test windows. Holdout is not used to pick anything. Outputs
live under `reports/v0/wf/`.

## Grid (segment 3)

`research/run_grid.py` evaluates SMA ∈ {150, 200, 250} × lookback ∈
{15, 20, 30} (9 cells, market-wide). Metrics: Sharpe, max DD, trade
count on design+validate only. Mark a plateau if neighbors are similar;
do not crown a winner. Holdout is not used to pick anything. Outputs
live under `reports/v0/grid/`.

## Implementation order

config → data → costs/sizing → signals/broker/backtest → metrics/report → run_v0 → tests → walkforward stub
