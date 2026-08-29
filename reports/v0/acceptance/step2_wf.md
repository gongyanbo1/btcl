# Step 2 — walk-forward (fixed locked params, no grid)

Not a forecast. Holdout unused for selection and for WFE.
Locked config: `config/v0.yaml`. trail_atr_mult=0 (off, after Step 1 SIMPLIFY).
Schedule: train 24m / test 6m / step 6m. Windows end before 2025-01-01.

## Per-window (from reports/v0/wf/windows.csv)

| window | test | IS_CAGR | OOS_CAGR | OOS_maxDD | OOS_trades | WFE_i = OOS/IS | note |
|---:|---|---:|---:|---:|---:|---:|---|
| 1 | 2022 H1 | 0.6090 | 0.2744 | -0.0955 | 9 | 0.4506 | chop/crash year; path did not blow |
| 2 | 2022 H2 | 0.7124 | 0.0666 | -0.0393 | 0 | 0.0935 | chop; 0 new OOS entries |
| 3 | 2023 H1 | 0.2087 | -0.1385 | -0.1557 | 20 | -0.6635 | recovery/trend year; OOS loss → rule problem |
| 4 | 2023 H2 | 0.0911 | 0.8831 | -0.1438 | 6 | 9.6909 | ratio inflated by small IS |
| 5 | 2024 H1 | 0.2186 | 0.3412 | -0.2882 | 1 | 1.5612 | one OOS entry |
| 6 | 2024 H2 | 0.2370 | -0.2456 | -0.1619 | 25 | -1.0363 | trend year; OOS loss → rule problem |

All IS CAGRs are positive and finite, so each WFE_i is defined.
The ratio is still **meaningless as a stability score** when |IS| is
small (window 4: IS 0.09 → WFE 9.69). Sign-flip windows (3, 6) are
defined and negative.

## Headline WFE

- mean(OOS_CAGR/IS_CAGR) = 1.6828 (6/6 windows defined)
- That mean is dominated by window 4 (9.69). Do not read 1.68 as “stable”.
- mean IS CAGR = 0.3461
- mean OOS CAGR = 0.1969
- concat OOS CAGR / mean IS CAGR = 0.4222
- params_searched = 0

Playbook bands on a *usable* WFE:
- ≥ 0.7 somewhat stable
- 0.5–0.7 paper only, cut size in half
- < 0.5 do not go live; simplify or stop

Usable summaries here are concat/mean-IS = 0.42 and two trend-year
OOS losses. That is **< 0.5**.

## Year-type judgment

- Crash/chop year (2022): OOS did not blow. Allowed by the playbook.
- Trend/recovery years (2023 H1, 2024 H2): OOS crashed. Rule problem.

## Verdict

WFE_poor. Do not go live from walk-forward.
Playbook: validate OK but WF poor → do not go live.
No further simplification in this round (trail already off; no new
indicators; no grid search).

holdout_used=false
