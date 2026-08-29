"""Write reports/v0/wf/. Numbers and assumptions only."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from crypto_trend_lab.config import Config, repo_root
from crypto_trend_lab.walkforward import (
    STEP_MONTHS,
    TEST_MONTHS,
    TRAIN_MONTHS,
    WFWindow,
)

WF_ASSUMPTIONS = """# Walk-forward segment 2 (fixed parameters)

Not a forecast. Not an optimizer. Parameters are the locked v0.1 set
(SMA 200, slope 5, Donchian 20, ATR 14 / 1.5 stop / 0.25 trail). No
grid. No selection in any test window. Holdout is not used to pick
anything.

## Schedule

- Train {train_months} months, test {test_months} months, step {step_months} months
- Rolling (not expanding) train
- Windows are calendar-anchored from the first month-start on or after
  the first available bar (and not before the design start)
- Last test end is strictly before holdout start ({holdout_start}).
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

{runtime}
"""


def default_wf_dir() -> Path:
    return repo_root() / "reports" / "v0" / "wf"


def plot_oos_equity(oos: pd.DataFrame, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(10, 4))
    if oos.empty:
        ax.set_title("concatenated OOS: no data")
    else:
        ax.plot(
            pd.to_datetime(oos["timestamp"], utc=True),
            oos["trend_equity"],
            color="black",
            lw=1.0,
        )
        ax.set_title("concatenated OOS trend_equity")
    ax.set_xlabel("time")
    ax.set_ylabel("trend_equity")
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=120)
    plt.close(fig)


def write_wf_reports(
    *,
    cfg: Config,
    windows: list[WFWindow],
    window_rows: list[dict],
    oos_equity: pd.DataFrame,
    per_symbol: pd.DataFrame,
    wfe_row: dict,
    holdout_row: dict,
    extra_notes: list[str] | None = None,
    out_dir: Path | None = None,
) -> Path:
    out = out_dir or default_wf_dir()
    out.mkdir(parents=True, exist_ok=True)

    win_df = pd.DataFrame(window_rows)
    if win_df.empty:
        win_df = pd.DataFrame(
            columns=[
                "window_id",
                "train_start",
                "train_end",
                "test_start",
                "test_end",
                "is_cagr",
                "oos_cagr",
                "oos_max_dd",
                "oos_trade_count",
                "wfe",
            ]
        )
    win_df.to_csv(out / "windows.csv", index=False)
    per_symbol.to_csv(out / "oos_per_symbol.csv", index=False)
    oos_equity.to_csv(out / "oos_equity_curve.csv", index=False)
    plot_oos_equity(oos_equity, out / "oos_equity_curve.png")
    pd.DataFrame([wfe_row]).to_csv(out / "wfe.csv", index=False)
    pd.DataFrame([holdout_row]).to_csv(out / "holdout_unused.csv", index=False)

    holdout = next(s.start for s in cfg.splits if s.name == "holdout")
    notes = extra_notes or []
    notes.append(f"n_windows={len(windows)}")
    notes.append(f"headline_wfe={wfe_row.get('wfe')}")
    notes.append("params_searched=0")
    runtime = "\n".join(f"- {n}" for n in notes) if notes else "- none"
    (out / "assumptions.md").write_text(
        WF_ASSUMPTIONS.format(
            train_months=TRAIN_MONTHS,
            test_months=TEST_MONTHS,
            step_months=STEP_MONTHS,
            holdout_start=holdout,
            runtime=runtime,
        )
    )
    if oos_equity.empty:
        (out / "status.txt").write_text("NO_MARKET_DATA — WF skipped; prices were not fabricated.\n")
    else:
        (out / "status.txt").write_text("WF_RAN_FIXED_PARAMS\n")
    return out


def pointer_for_v0_assumptions() -> str:
    return (
        "- Walk-forward segment 2 (fixed locked params, no grid) writes "
        "`reports/v0/wf/` (windows.csv, oos_equity_curve.csv/png, "
        "oos_per_symbol.csv, wfe.csv, holdout_unused.csv). Holdout is unused "
        "for selection and for WFE."
    )
