# Walk-forward segment 2 (fixed parameters)

Not a forecast. Not an optimizer. Parameters are the locked v0.1 set
(SMA 200, slope 5, Donchian 20, ATR 14 / 1.5 stop / 0.25 trail). No
grid. No selection in any test window. Holdout is not used to pick
anything.

## Schedule

- Train 24 months, test 6 months, step 6 months
- Rolling (not expanding) train
- Windows are calendar-anchored from the first month-start on or after
  the first available bar (and not before the design start)
- Last test end is strictly before holdout start (2025-01-01).
  Validate end is the last date a test window may cover.

## Evaluation

- One continuous backtest with the locked parameter set; windows slice
  that path. Capital is not reset at window boundaries (path-dependent
  isolated-margin sleeve).
- IS CAGR / max DD use the train-period trend-equity slice
- OOS CAGR / max DD use the test-period trend-equity slice
- OOS trade count and per-coin contribution use trades whose *entry*
  timestamp falls in the test interval (same rule as split tagging)
- A trade opened in train and closed in test still moves the OOS equity
  path but is not counted as an OOS entry

## Concatenated OOS curve

- Step equals test length, so OOS tests are contiguous and
  non-overlapping
- `oos_equity_curve.csv` / `.png` are the continuous trend-equity path
  from the first test start through the last test end

## WFE

- Per-window WFE_i = OOS_CAGR / IS_CAGR when both are finite and IS_CAGR != 0
- Headline WFE = mean of finite WFE_i (Pardo-style ratio of annualized
  returns). Sign of IS CAGR makes the ratio hard to read; raw CAGRs are
  in `windows.csv`
- Also stored: mean IS CAGR, mean OOS CAGR, n_windows, n_wfe_defined
- WFE is an efficiency *number*, not a promise

## Holdout

- `holdout_unused.csv` repeats holdout slice metrics
- `used_for_selection=false`, `used_for_wfe=false`

## Runtime

- anchor=2020-01-01 00:00:00+00:00
- limit_excl=2025-01-01 00:00:00+00:00
- source=cache
- n_windows=6
- headline_wfe=1.3697156369172683
- params_searched=0
