# Step 4 — holdout opened once (2025–now)

Opened after Day 0 (re-accepted), Step 1 VALIDATE_OK (post-simplify),
Step 2 WFE_poor, Step 3 no_usable_plateau.
Locked params only. SMA 200 / lookback 20 / ATR 1.5 stop / no trail.
Nothing was changed after seeing these numbers. Not a return promise.

## Holdout table (reports/v0/metrics.csv and trades.csv)

- trade_count=55
- max_dd=-0.2682
- win_rate=0.1455
- profit_factor=1.3395
- avg_trade=223.59
- fees=1576.40
- funding=-2929.71
- pnl=12297.23
- CAGR is in the file and is not used to retune.

Sleeve path on holdout bars: first trend_equity=117453.53,
last=123193.59, min=97629.63, max=133415.21.
Reserve stayed 55000. Liquidation count=0.

Per-symbol holdout pnl: BNB +9578 (n=5), BTC +6096 (n=19),
ETH -7718 (n=12), SOL -4146 (n=6), XRP +8487 (n=13).
Core traded. Not a one-coin holdout.

Reasons: stop 45, filter_flip 9, end_of_data 1.

## Playbook three-way

1. Pass → paper trade
2. Barely → paper trade, half risk
3. Fail → stop, open v1 research, scrap this param set

Holdout itself did not blow the sleeve and fees did not eat the
holdout gross. Win rate is low (trend-like), not the 80% red flag.
That is not a Pass: Step 2 has OOS losses in trend years, usable WFE
< 0.5, validate DD is in the cut-risk band (37%), and Step 3 has no
usable plateau.

## Verdict

**Barely**

Paper trade only, half risk. Do not go live.
Do not change 200 to 187. Do not re-grid. Do not pick params on holdout.

If the next research round starts, it is v1 with a new written spec,
not a holdout-fitted SMA.
