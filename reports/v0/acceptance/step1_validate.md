# Step 1 — validate only (2022-2024). Holdout covered.

Holdout numbers are not used here. Not a return forecast.
Locked config: config/v0.yaml. trail_atr_mult=0
verdict=VALIDATE_OK

## Validate table (from reports/v0/metrics.csv)

- trade_count=61.0  max_dd=-0.3701231463562043  win_rate=0.1475409836065573  profit_factor=2.0117260495955955  avg_trade=657.3865881310877
- CAGR is present in the file and is ignored for this decision.

## Keep / discard signals

Keep:
- enough trades (validate n>30)
- validate max DD -0.3701 is between 30% and 40% → cut risk if proceeding (playbook: >30% cut risk, >40% do not use). Not a do-not-use.
- 2022 did not blow the sleeve (min trend_equity=71131.85862820243)
- win rate 0.1475 (not the 80% red flag)
- fees did not eat most of gross profit

Discard:
- (none)

## 2022 sleeve path

- first trend_equity in 2022=77943.82092875463
- min trend_equity in 2022=71131.85862820243
- blew_2022=False

## Fees vs gross

- fees=1653.183354
- funding=-16421.549265
- pnl=40100.581876
- gross_approx (pnl - funding + fees)=58175.314494
- fee_fraction_of_gross=0.02841726543750138
- fees_ate_profit=False

## Per-symbol (validate entries)

- BNB/USDT:USDT: n=2 pnl=-868.6218 fees=53.2228
- BTC/USDT:USDT: n=16 pnl=20023.1002 fees=465.7552
- ETH/USDT:USDT: n=27 pnl=-14097.2202 fees=795.5547
- SOL/USDT:USDT: n=10 pnl=39217.8457 fees=235.8803
- XRP/USDT:USDT: n=6 pnl=-4174.5220 fees=102.7702
- core_n=43 core_pnl=5925.8799 sat_n=18 sat_pnl=34174.7019
- Observation (not the discard rule): SOL validate pnl is large vs core.
  Core still traded (n=43), so this is not “core barely traded”.
  Not used to delete coins.

## 2024 monthly pnl (validate entries)

- 2024-06: -1021.0349
- 2024-07: -5797.3369
- 2024-08: -73.8582
- 2024-09: -3588.5943
- 2024-10: -4276.1945
- 2024-11: -2236.5293
- 2024-12: -2636.9475

## Decision table

VALIDATE_OK for this read (holdout still covered). Proceed to walk-forward. Do not go live from this step.

Holdout remains covered.
