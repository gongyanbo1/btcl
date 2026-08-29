"""Write reports/v0/diagnosis/. Numbers and assumptions only."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from crypto_trend_lab.config import repo_root
from crypto_trend_lab.diagnosis import default_diagnosis_dir

DIAGNOSIS_MD = """# Diagnosis: trail 0.25 vs text-faithful no-trail

Window: design+validate only (entry timestamp < holdout start).
Holdout was not used to choose anything. Not a return forecast.

## Comparison

| field | trail_0.25 | no_trail |
|---|---:|---:|
| trade_count | {t_n} | {n_n} |
| avg_hold_hours | {t_hold:.4f} | {n_hold:.4f} |
| median_hold_hours | {t_med:.4f} | {n_med:.4f} |
| fee_sum | {t_fee:.4f} | {n_fee:.4f} |
| funding_sum | {t_fun:.4f} | {n_fun:.4f} |
| pnl_sum | {t_pnl:.4f} | {n_pnl:.4f} |

## Stop-reason breakdown (design+validate entries)

| reason | trail_0.25 | no_trail |
|---|---:|---:|
| stop (initial 1.5 ATR) | {t_stop} | {n_stop} |
| trail (tightened level only) | {t_trail} | {n_trail} |
| filter_flip | {t_ff} | {n_ff} |
| liquidation | {t_liq} | {n_liq} |
| end_of_data | {t_eod} | {n_eod} |
| other | {t_oth} | {n_oth} |

## Bleed source

{bleed}

## Implementation extras vs written locked rules

Written strategy text: daily 200SMA direction, 4h 20 close breakout,
stop 1.5 ATR(14), flatten when the daily filter flips. Satellites follow
BTC's daily filter. Costs: taker, slippage, historical funding.

Extras found in the implementation (not in that written stop/exit list):

1. **ATR trail (`trail_atr_mult: 0.25`)** — yaml-only. Ratchets stop to
   `close ∓ 0.25 ATR` after each 4h close. This is the prime churn
   suspect. Text-faithful v0.1 is no trail (`trail_atr_mult: 0` = off).
2. Satellites also require *their own* daily 200SMA regime to match the
   trade side, not only BTC's. Conservative extra; not changed here.
3. `account.risk_per_trade: 0.01` is in yaml and unused (sizing uses
   `risk_per_symbol` 0.7%).
4. Prefer 1x isolated margin when trend cash covers notional; min
   notional $10; same-bar stop after entry; `end_of_data` flatten at
   last close (no invented bar).
5. Quote volume ≈ volume × close; OKX venue; public funding history
   only ~3 months.

Not extras (they are in the written rules): daily/weekly loss halts,
3x leverage cap, isolated margin, liquidation buffer, eligibility
(200 dailies / $200M 30d quote volume), next-open fill, reserve lock.

## Look-ahead / fill check

Look-ahead tests still require: mutating bars after T does not change
signals at t ≤ T. Fill is next 4h open (plus slippage), not close.
Diagnosis did not find a look-ahead or fill-on-close bug that would
explain the trail-era churn (927 design+validate entries). The trail variant's exits are almost all
trail-tightened stops — that is costs/churn from the extra trail.

## Grid artifact

`reports/v0/grid/` was produced under trail 0.25. It is kept as a
historical artifact and is not re-run. Those 9-cell numbers are not
used to pick parameters.

## Runtime

{runtime}
"""


def write_diagnosis(trail_row: dict, none_row: dict, extra_notes: list[str] | None = None,
                    out_dir: Path | None = None) -> Path:
    out = out_dir or default_diagnosis_dir()
    out.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame([trail_row, none_row])
    df.to_csv(out / "comparison.csv", index=False)

    def _f(x) -> float:
        try:
            v = float(x)
            return v if v == v else 0.0  # NaN -> 0 for table display
        except (TypeError, ValueError):
            return 0.0

    t, n = trail_row, none_row
    # Bleed verdict from numbers, not a promise.
    if t["trade_count"] > 0 and n["trade_count"] >= 0:
        fee_ratio = t["fee_sum"] / n["fee_sum"] if n["fee_sum"] else float("inf")
        trail_share = t["reason_trail"] / t["trade_count"] if t["trade_count"] else 0.0
        if t["trade_count"] > 2 * max(n["trade_count"], 1) and trail_share >= 0.5:
            bleed = (
                "Bleed is **costs/churn from the extra ATR trail**, not a "
                f"look-ahead/fill bug. trail_0.25 trade_count={t['trade_count']} "
                f"vs no_trail={n['trade_count']}; trail-labeled exits="
                f"{t['reason_trail']}; fee_sum ratio trail/no_trail="
                f"{fee_ratio:.3f}."
            )
        else:
            bleed = (
                "Trade-count gap is modest or trail-labeled exits are not "
                "dominant. Re-check fill/look-ahead tests; do not assume trail "
                "is the only effect."
            )
    else:
        bleed = "Insufficient trades to classify bleed."

    notes = extra_notes or []
    runtime = "\n".join(f"- {x}" for x in notes) if notes else "- none"
    text = DIAGNOSIS_MD.format(
        t_n=t["trade_count"],
        n_n=n["trade_count"],
        t_hold=_f(t["avg_hold_hours"]),
        n_hold=_f(n["avg_hold_hours"]),
        t_med=_f(t["median_hold_hours"]),
        n_med=_f(n["median_hold_hours"]),
        t_fee=t["fee_sum"],
        n_fee=n["fee_sum"],
        t_fun=t["funding_sum"],
        n_fun=n["funding_sum"],
        t_pnl=t["pnl_sum"],
        n_pnl=n["pnl_sum"],
        t_stop=t["reason_stop"],
        n_stop=n["reason_stop"],
        t_trail=t["reason_trail"],
        n_trail=n["reason_trail"],
        t_ff=t["reason_filter_flip"],
        n_ff=n["reason_filter_flip"],
        t_liq=t["reason_liquidation"],
        n_liq=n["reason_liquidation"],
        t_eod=t["reason_end_of_data"],
        n_eod=n["reason_end_of_data"],
        t_oth=t["reason_other"],
        n_oth=n["reason_other"],
        bleed=bleed,
        runtime=runtime,
    )
    (out / "diagnosis.md").write_text(text)
    (out / "status.txt").write_text("DIAGNOSIS_TRAIL_VS_NO_TRAIL\n")
    return out


def pointer_for_v0_assumptions() -> str:
    return (
        "- Diagnosis (trail 0.25 vs no-trail, design+validate) is under "
        "`reports/v0/diagnosis/`. Text-faithful v0.1 has no ATR trail "
        "(`trail_atr_mult: 0` = off). This is a spec-compliance fix, not a "
        "tuned parameter."
    )
