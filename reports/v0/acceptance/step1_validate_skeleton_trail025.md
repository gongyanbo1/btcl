# Step 1 — validate only (2022-2024). Holdout covered.

Holdout numbers are not used here. Not a return forecast.
Locked config: config/v0.yaml. trail_atr_mult=0.25
verdict=SIMPLIFY

## Validate table (from reports/v0/metrics.csv)

- trade_count=584.0  max_dd=-0.1399619192025072  win_rate=0.3835616438356164  profit_factor=0.9266142672894688  avg_trade=-3.5468928144688974
- CAGR is present in the file and is ignored for this decision.

## Keep / discard signals

Keep:
- enough trades (validate n>30)
- max DD sleepable at -0.1400 (cut-risk line is >30%, do-not-use is >40%)
- 2022 did not blow the sleeve (min trend_equity=24992.90869311301)
- win rate 0.3836 in 30–50% band

Discard:
- fees ate profit: fees=3549.4562 gross≈1920.1089 pnl=-2071.3854 fee/gross=1.8485702038762195

## 2022 sleeve path

- first trend_equity in 2022=26816.87390132956
- min trend_equity in 2022=24992.90869311301
- blew_2022=False

## Fees vs gross

- fees=3549.456169
- funding=-442.038172
- pnl=-2071.385404
- gross_approx (pnl - funding + fees)=1920.108937
- fee_fraction_of_gross=1.8485702038762195
- fees_ate_profit=True

## Per-symbol (validate entries)

- BNB/USDT:USDT: n=45 pnl=-602.5692 fees=284.2705
- BTC/USDT:USDT: n=159 pnl=2417.9891 fees=1277.9194
- ETH/USDT:USDT: n=161 pnl=-2198.6605 fees=1027.4221
- SOL/USDT:USDT: n=146 pnl=-541.5964 fees=582.5373
- XRP/USDT:USDT: n=73 pnl=-1146.5485 fees=377.3069
- core_n=320 core_pnl=219.3286 sat_n=264 sat_pnl=-2290.7140

## 2024 monthly pnl (validate entries)

- 2024-01: 444.9909
- 2024-02: 545.1426
- 2024-03: -206.1374
- 2024-04: -317.2008
- 2024-05: -580.7046
- 2024-06: -90.6376
- 2024-07: 194.5765
- 2024-08: 164.1478
- 2024-09: -234.0848
- 2024-10: 29.6791
- 2024-11: 335.3937
- 2024-12: -353.0707

## Decision table

SIMPLIFY — validate fees ate profit and/or DD too large. Allowed simplification: disable the extra ATR trail (current trail_atr_mult=0.25) so stop/exit is 1.5 ATR + filter-flip only. Then re-run Day 0 + Step 1. No new indicators. No grid search.

Holdout remains covered.
