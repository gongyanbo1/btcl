# Acceptance walk (Day 0 → Step 4)

Numbers and assumptions only. Not a return forecast. Not a live system.
Locked config file: `config/v0.yaml` (the playbook said `settings.yaml`;
that file does not exist).

Universe: BTC, ETH (core); SOL, BNB, XRP (satellite). No other coins.

## Order

| step | file | verdict |
|---|---|---|
| Day 0 skeleton (trail 0.25) | day0_skeleton_trail025.md | PASS |
| Step 1 skeleton (validate, trail on) | step1_validate_skeleton_trail025.md | SIMPLIFY |
| Day 0 re-accept (trail off) | day0.md | PASS |
| Step 1 re-accept (validate, trail off) | step1_validate.md | VALIDATE_OK (cut risk: DD 37%) |
| Step 2 walk-forward | step2_wf.md | WFE_poor; do not go live |
| Step 3 grid | step3_grid.md | no_usable_plateau; no winner |
| Step 4 holdout once | step4_holdout.md | **Barely** |
| Step 5 paper | step5_paper_checklist.md | not executed |

## What changed (engine / spec), not a search

1. Day 0 funding was structurally zero on design+validate because OKX
   public history is ~3 months. Gap-fill is Binance USDT-M public
   monthly zips (`data.binance.vision`). OKX wins on overlap. Rates
   are not invented. Venue mismatch is a data-source assumption.
2. Step 1 on the skeleton: fees ate profit (584 validate trades, fee/
   gross ≈ 1.85, 1102/1288 exits labeled `trail`). Allowed
   simplification: `trail_atr_mult: 0` (off). Written stop/exit is
   1.5 ATR + filter-flip only. Not a tuned parameter.
3. No coins added. No indicators added. SMA/lookback grid not re-run.
   Holdout not used to choose.

## Do not do next

- Do not change 200 to 187.
- Do not crown a grid cell.
- Do not go live. Step 4 is Barely → paper only, half risk, and
  paper was not run here.
