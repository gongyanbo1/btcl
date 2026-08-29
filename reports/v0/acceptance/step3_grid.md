# Step 3 — 9-cell grid (historical). No winner.

Playbook: a usable plateau is required to lock params. One pretty cell
= void. Holdout forbidden for selection.

This grid was already run under `trail_atr_mult: 0.25` and is kept as
a historical artifact. It was **not** re-run after the trail was
disabled. Numbers in `reports/v0/grid/` are that artifact.

## All 9 design+validate Sharpes (from cells.csv)

| sma | lookback | sharpe | on_plateau | locked_v0 |
|---:|---:|---:|---|---|
| 150 | 15 | -0.5910 | True | False |
| 150 | 20 | -0.6098 | True | False |
| 150 | 30 | -0.3683 | False | False |
| 200 | 15 | -0.5150 | True | False |
| 200 | 20 | -0.3479 | False | True |
| 200 | 30 | -0.1128 | False | False |
| 250 | 15 | -0.5401 | False | False |
| 250 | 20 | -0.4344 | False | False |
| 250 | 30 | -0.2485 | False | False |

All 9 Sharpes are negative. The connected “plateau” on sma150/lb15,
sma150/lb20, sma200/lb15 is a cluster of similar *negative* Sharpes.

## Verdict

**no_usable_plateau**. Do not lock a “best” cell.
Locked v0.1 stays SMA 200 / lookback 20 from the **written spec**,
not from this grid.

selected_winner: (none)
holdout_used: false
re_gridded_after_simplify: false
