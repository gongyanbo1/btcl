# Grid segment 3 (locked 9 cells)

Not a forecast. Not an optimizer that changes production params.
Market-wide only: one (SMA, lookback) pair for all five coins.

## Grid (locked)

- SMA = [150, 200, 250]
- lookback = [15, 20, 30]
- 9 cells. No extra indicators. No per-coin params.

## Evaluation window

- Sharpe, max DD, and trade count for *selection/summary* use
  design+validate together (timestamps < holdout start).
- Design and validate are also reported separately for inspection.
- Holdout is not computed for this grid and is not used to pick anything.

## Metrics

- Sharpe: annualized, rf=0, simple returns of 4h trend-equity
  (`mean/std * sqrt(365.25*6)`). Sample std, ddof=1.
- max DD: peak-to-trough of the same sliced trend-equity path.
- trade_count: trades with entry in the evaluation window.

## Plateau rule

- 4-neighbor adjacency on the 3×3 board
- Similar if |ΔSharpe| ≤ 0.20 and |Δmax DD| ≤ 0.03
- A plateau is a connected similar component of size ≥ 3
- Isolated Sharpe gap > 0.25 vs the next cell → high overfitting risk
- `selected_winner` is always empty. Locked v0.1 stays SMA 200 / lookback 20.

## Runtime

- source=cache
- n_cells=9
- conclusion_kind=plateau
- selected_winner=(none)
- holdout_used=False
- historical: cells were run with trail_atr_mult=0.25. Not re-run. All 9 Sharpes are negative. No usable plateau for locking params. Locked v0.1 stays SMA 200 / lookback 20 from the written spec, not from this grid.
