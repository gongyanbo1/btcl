"""Write reports/v0/grid/. Numbers and assumptions only. No winner."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from crypto_trend_lab.config import repo_root
from crypto_trend_lab.grid import LOOKBACK_GRID, SMA_GRID

GRID_ASSUMPTIONS = """# Grid segment 3 (locked 9 cells)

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

{runtime}
"""


def default_grid_dir() -> Path:
    return repo_root() / "reports" / "v0" / "grid"


def _heatmap(df: pd.DataFrame, path: Path) -> None:
    mat = np.full((len(SMA_GRID), len(LOOKBACK_GRID)), np.nan)
    for _, r in df.iterrows():
        i = SMA_GRID.index(int(r["sma"]))
        j = LOOKBACK_GRID.index(int(r["lookback"]))
        mat[i, j] = r["sharpe"]
    fig, ax = plt.subplots(figsize=(6.5, 4.5))
    im = ax.imshow(mat, cmap="gray", aspect="auto")
    ax.set_xticks(range(len(LOOKBACK_GRID)))
    ax.set_xticklabels([str(x) for x in LOOKBACK_GRID])
    ax.set_yticks(range(len(SMA_GRID)))
    ax.set_yticklabels([str(x) for x in SMA_GRID])
    ax.set_xlabel("lookback")
    ax.set_ylabel("SMA")
    ax.set_title("design+validate Sharpe (not a ranking)")
    for i in range(len(SMA_GRID)):
        for j in range(len(LOOKBACK_GRID)):
            val = mat[i, j]
            txt = "nan" if not np.isfinite(val) else f"{val:.2f}"
            ax.text(j, i, txt, ha="center", va="center", color="red", fontsize=9)
    fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _markdown_table(df: pd.DataFrame) -> str:
    cols = ["sma", "lookback", "sharpe", "max_dd", "trade_count", "on_plateau", "locked_v0_default"]
    lines = [
        "| sma | lookback | sharpe | max_dd | trade_count | on_plateau | v0_default |",
        "|---:|---:|---:|---:|---:|---|---|",
    ]
    for _, r in df.iterrows():
        lines.append(
            f"| {int(r['sma'])} | {int(r['lookback'])} | {r['sharpe']:.4f} | "
            f"{r['max_dd']:.4f} | {int(r['trade_count'])} | {bool(r['on_plateau'])} | "
            f"{bool(r['locked_v0_default'])} |"
        )
    return "\n".join(lines) + "\n"


def write_grid_reports(
    rows: list[dict],
    summary: dict,
    extra_notes: list[str] | None = None,
    out_dir: Path | None = None,
) -> Path:
    out = out_dir or default_grid_dir()
    out.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame(rows)
    if df.empty:
        df = pd.DataFrame(
            columns=[
                "sma",
                "lookback",
                "sharpe",
                "max_dd",
                "trade_count",
                "on_plateau",
                "locked_v0_default",
                "selected_winner",
                "holdout_used",
            ]
        )
    df.to_csv(out / "cells.csv", index=False)
    (out / "table.md").write_text(_markdown_table(df) if not df.empty else "no cells\n")
    pd.DataFrame([summary]).to_csv(out / "summary.csv", index=False)
    (out / "conclusion.md").write_text(
        "# Grid conclusion\n\n"
        + summary.get("conclusion", "")
        + "\n\nselected_winner: (none)\n"
        + f"conclusion_kind: {summary.get('conclusion_kind')}\n"
        + f"holdout_used: {summary.get('holdout_used')}\n"
    )
    if not df.empty:
        _heatmap(df, out / "sharpe_heatmap.png")
    notes = extra_notes or []
    notes.append(f"n_cells={summary.get('n_cells')}")
    notes.append(f"conclusion_kind={summary.get('conclusion_kind')}")
    notes.append("selected_winner=(none)")
    notes.append(f"holdout_used={summary.get('holdout_used')}")
    runtime = "\n".join(f"- {n}" for n in notes)
    (out / "assumptions.md").write_text(GRID_ASSUMPTIONS.format(runtime=runtime))
    if df.empty:
        (out / "status.txt").write_text("NO_MARKET_DATA — grid skipped; prices were not fabricated.\n")
    else:
        (out / "status.txt").write_text("GRID_RAN_9_CELLS_NO_WINNER\n")
    return out


def pointer_for_v0_assumptions() -> str:
    return (
        "- Grid segment 3 (SMA ∈ {150,200,250} × lookback ∈ {15,20,30}) writes "
        "`reports/v0/grid/`. Evaluation is design+validate only. Holdout is "
        "not used. No winner is selected."
    )
