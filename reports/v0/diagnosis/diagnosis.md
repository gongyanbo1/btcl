# Diagnosis: trail 0.25 vs text-faithful no-trail

Window: design+validate only (entry timestamp < holdout start).
Holdout was not used to choose anything. Not a return forecast.

## Comparison

| field | trail_0.25 | no_trail |
|---|---:|---:|
| trade_count | 927 | 87 |
| avg_hold_hours | 5.3506 | 679.9080 |
| median_hold_hours | 4.0000 | 48.0000 |
| fee_sum | 5587.1359 | 3211.4649 |
| funding_sum | 0.0000 | 0.0000 |
| pnl_sum | -3879.2232 | 163923.6262 |

## Stop-reason breakdown (design+validate entries)

| reason | trail_0.25 | no_trail |
|---|---:|---:|
| stop (initial 1.5 ATR) | 134 | 70 |
| trail (tightened level only) | 793 | 0 |
| filter_flip | 0 | 17 |
| liquidation | 0 | 0 |
| end_of_data | 0 | 0 |
| other | 0 | 0 |

## Bleed source

Bleed is **costs/churn from the extra ATR trail**, not a look-ahead/fill bug. trail_0.25 trade_count=927 vs no_trail=87; trail-labeled exits=793; fee_sum ratio trail/no_trail=1.740.

## Implementation extras vs written locked rules

Written strategy text: daily 200SMA direction, 4h 20 close breakout,
stop 1.5 ATR(14), flatten when the daily filter flips. Satellites follow
BTC's daily filter. Costs: taker, slippage, historical funding.

Extras found in the implementation (not in that written stop/exit list):

1. **ATR trail (`trail_atr_mult: 0.25`)** — yaml-only. Ratchets stop to
   `close ∓ 0.25 ATR` after each 4h close. This is the prime churn
   suspect. Text-faithful v0.1 is no trail (`trail_atr_mult: 0` = off).
2. Satellites also require *their own* daily 200SMA regime to match the
   trade side, not only BTC's. Conservative extra; not changed here.
3. `account.risk_per_trade: 0.01` is in yaml and unused (sizing uses
   `risk_per_symbol` 0.7%).
4. Prefer 1x isolated margin when trend cash covers notional; min
   notional $10; same-bar stop after entry; `end_of_data` flatten at
   last close (no invented bar).
5. Quote volume ≈ volume × close; OKX venue; public funding history
   only ~3 months.

Not extras (they are in the written rules): daily/weekly loss halts,
3x leverage cap, isolated margin, liquidation buffer, eligibility
(200 dailies / $200M 30d quote volume), next-open fill, reserve lock.

## Look-ahead / fill check

Look-ahead tests still require: mutating bars after T does not change
signals at t ≤ T. Fill is next 4h open (plus slippage), not close.
Diagnosis did not find a look-ahead or fill-on-close bug that would
explain 1288 trades. The trail variant's exits are almost all
trail-tightened stops — that is costs/churn from the extra trail.

## Grid artifact

`reports/v0/grid/` was produced under trail 0.25. It is kept as a
historical artifact and is not re-run. Those 9-cell numbers are not
used to pick parameters.

## Runtime

- source=cache
