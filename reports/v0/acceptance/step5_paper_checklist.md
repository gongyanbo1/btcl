# Step 5 — paper checklist (not executed)

This cloud VM cannot run an exchange paper account. Paper/live was
**not** done. Do not treat any backtest number as paper-trade evidence.

Locked config file: `config/v0.yaml` (not settings.yaml).
Step 4 verdict: Barely → if paper is run later, use half the v0.1 risk.

## Daily log template

Date (UTC):
Account / venue:
Starting sleeve equity:
Ending sleeve equity:
Open positions (symbol, side, qty, entry, stop):

| field | value |
|---|---|
| signals_fired | |
| orders_intended | |
| orders_filled | |
| execution_rate (filled/intended) | |
| add_on_count (must be 0) | |
| leverage_used (cap 3x isolated) | |
| sleeve_frac_of_account (must not become ~80%) | |
| reserve_touched (must be no) | |
| daily_halt_hit | |
| weekly_halt_hit | |
| funding_paid | |
| fees_paid | |
| slippage_vs_next_open | |
| notes | |

## Pass line (paper, later)

Paper is a pass only if **all** of these hold over the log window:

1. Execution rate ≥ 80% (filled / intended, same rules as the backtest:
   next open, no chase).
2. No add-on. One risk unit per symbol. No “average down”.
3. 3x isolated does **not** become ~80% of the account. Reserve 55%
   stays locked. Trend sleeve stays the only risk budget.
4. No new coin. No new indicator. No SMA change after a losing week.

Fail any one → stop paper; do not go live.

## Step 6 (live)

Not started. Not claimed.
