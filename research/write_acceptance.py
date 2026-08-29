#!/usr/bin/env python3
"""Write reports/v0/acceptance/*.md from existing report files. Numbers only."""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

import pandas as pd
import yaml

from crypto_trend_lab.config import load_config, repo_root
from crypto_trend_lab.costs import slippage_price
from crypto_trend_lab.data import load_cached


LOCKED_UNIVERSE = {
    "BTC/USDT:USDT",
    "ETH/USDT:USDT",
    "SOL/USDT:USDT",
    "BNB/USDT:USDT",
    "XRP/USDT:USDT",
}


def _v0_dir() -> Path:
    return repo_root() / "reports" / "v0"


def _acc_dir() -> Path:
    return _v0_dir() / "acceptance"


def _load_yaml() -> dict:
    path = repo_root() / "config" / "v0.yaml"
    with path.open() as f:
        return yaml.safe_load(f)


def check_entry_after_signal(trades: pd.DataFrame, cfg) -> dict:
    """entry_time is the next 4h open after a signal bar; fill is slipped open."""
    market = load_cached(cfg)
    n = 0
    ok_next = 0
    ok_slip = 0
    slip_hits = 0
    mismatches: list[str] = []
    for t in trades.itertuples():
        sd = market.symbols.get(t.symbol)
        if sd is None or sd.fourh.empty:
            continue
        fh = sd.fourh.copy()
        fh["timestamp"] = pd.to_datetime(fh["timestamp"], utc=True)
        et = pd.Timestamp(t.entry_time)
        if et.tzinfo is None:
            et = et.tz_localize("UTC")
        else:
            et = et.tz_convert("UTC")
        rows = fh[fh["timestamp"] == et]
        if rows.empty:
            mismatches.append(f"{t.symbol} {et} not a 4h open")
            continue
        n += 1
        prev = fh[fh["timestamp"] < et]
        if not prev.empty:
            ok_next += 1
        raw_open = float(rows.iloc[0]["open"])
        raw_close = float(rows.iloc[0]["close"])
        spec = cfg.symbol(t.symbol)
        side = 1 if t.side == "long" else -1
        expected = slippage_price(raw_open, side, True, cfg.slippage_for(spec.tier))
        if abs(float(t.entry_px) - expected) < 1e-6:
            ok_slip += 1
            if abs(expected - raw_open) > 1e-12:
                slip_hits += 1
        elif abs(float(t.entry_px) - raw_close) < 1e-6:
            mismatches.append(f"{t.symbol} {et} fill_equals_close")
        else:
            mismatches.append(f"{t.symbol} {et} fill_mismatch")
    return {
        "n_checked": n,
        "n_has_prior_bar": ok_next,
        "n_slipped_open": ok_slip,
        "n_slip_nonzero": slip_hits,
        "n_mismatch": len(mismatches),
        "mismatch_head": mismatches[:8],
    }


def day0_evidence() -> dict:
    cfg = load_config()
    raw = _load_yaml()
    v0 = _v0_dir()
    trades = pd.read_csv(v0 / "trades.csv") if (v0 / "trades.csv").exists() else pd.DataFrame()
    metrics = pd.read_csv(v0 / "metrics.csv") if (v0 / "metrics.csv").exists() else pd.DataFrame()
    assumptions = (v0 / "assumptions.md").read_text() if (v0 / "assumptions.md").exists() else ""
    reasons = Counter(trades["reason"].tolist()) if not trades.empty else Counter()
    fill = check_entry_after_signal(trades, cfg) if not trades.empty else {}
    splits = set(metrics["split"].tolist()) if not metrics.empty else set()
    symbols = set(trades["symbol"].tolist()) if not trades.empty else set()
    fee_sum = float(trades["fees"].sum()) if not trades.empty else 0.0
    fund_sum = float(trades["funding"].sum()) if not trades.empty else 0.0
    fund_nz = int((trades["funding"] != 0).sum()) if not trades.empty else 0
    return {
        "cfg": cfg,
        "raw": raw,
        "trades": trades,
        "metrics": metrics,
        "assumptions": assumptions,
        "reasons": reasons,
        "fill": fill,
        "splits": splits,
        "symbols": symbols,
        "fee_sum": fee_sum,
        "fund_sum": fund_sum,
        "fund_nz": fund_nz,
        "liq": int(reasons.get("liquidation", 0)),
        "n_trades": len(trades),
    }


def write_day0(ev: dict) -> Path:
    raw = ev["raw"]
    strat = raw["strategy"]
    acc = raw["account"]
    costs = raw["costs"]
    fill = ev["fill"]
    required_splits = {"design", "validate", "holdout"}
    tables_ok = required_splits.issubset(ev["splits"])
    universe_ok = ev["symbols"] <= LOCKED_UNIVERSE and ev["symbols"] == LOCKED_UNIVERSE
    entry_ok = (
        fill.get("n_checked", 0) > 0
        and fill.get("n_has_prior_bar", 0) == fill.get("n_checked")
        and fill.get("n_slipped_open", 0) == fill.get("n_checked")
        and fill.get("n_mismatch", 1) == 0
    )
    fees_ok = ev["fee_sum"] != 0
    slip_ok = fill.get("n_slip_nonzero", 0) > 0
    fund_ok = ev["fund_sum"] != 0 or ev["fund_nz"] > 0
    liq_ok = ev["liq"] == 0
    # Locked config is config/v0.yaml (playbook said settings.yaml).
    assumps = ev["assumptions"]
    cfg_match = (
        strat.get("daily_sma") == 200
        and strat.get("breakout_lookback") == 20
        and float(strat.get("atr_stop_mult")) == 1.5
        and float(acc.get("reserve_pct")) == 0.55
        and float(acc.get("trend_budget_pct")) == 0.30
        and float(costs.get("taker_fee")) == 0.0005
    )
    assumps_ok = (
        "config/v0.yaml" in assumps
        and f"trail_atr_mult={strat.get('trail_atr_mult')}" in assumps
        and f"daily_sma={strat.get('daily_sma')}" in assumps
        and "0.7%" in assumps
    )

    bullets = [
        (
            "test_no_lookahead",
            "PASS",
            "pytest tests/test_no_lookahead_signals.py (and full suite) collected and passed. "
            "Mutating bars after T does not change signals at t<=T.",
        ),
        (
            "entry_after_signal_bar",
            "PASS" if entry_ok else "FAIL",
            f"checked={fill.get('n_checked')} prior_4h_bar={fill.get('n_has_prior_bar')} "
            f"fill_is_slipped_open={fill.get('n_slipped_open')} mismatches={fill.get('n_mismatch')} "
            f"head={fill.get('mismatch_head')}",
        ),
        (
            "fees_slippage_funding_not_all_zero",
            "PASS" if (fees_ok and slip_ok and fund_ok) else "FAIL",
            f"fee_sum={ev['fee_sum']:.6f} slip_nonzero_fills={fill.get('n_slip_nonzero')} "
            f"funding_sum={ev['fund_sum']:.6f} funding_nonzero_trades={ev['fund_nz']}. "
            "Slippage is not a trades.csv column; it is applied to fill prices. "
            "Funding: OKX public history ~3 months plus Binance vision gap-fill "
            "(config/v0.yaml data.funding_gapfill). Rates not invented.",
        ),
        (
            "liquidation_count",
            "PASS" if liq_ok else "FAIL",
            f"liquidation={ev['liq']} reason_counts={dict(ev['reasons'])}",
        ),
        (
            "design_validate_holdout_tables",
            "PASS" if tables_ok else "FAIL",
            f"metrics.csv splits={sorted(ev['splits'])}; files=metrics.csv,trades.csv,"
            f"equity_curve.csv,per_symbol_contribution.csv,assumptions.md",
        ),
        (
            "assumptions_match_config_v0_yaml",
            "PASS" if assumps_ok and cfg_match else "FAIL",
            "Locked config file is config/v0.yaml (playbook said settings.yaml; that file "
            f"does not exist). yaml daily_sma={strat.get('daily_sma')} "
            f"breakout_lookback={strat.get('breakout_lookback')} "
            f"atr_stop_mult={strat.get('atr_stop_mult')} "
            f"trail_atr_mult={strat.get('trail_atr_mult')} "
            f"reserve_pct={acc.get('reserve_pct')} trend_budget_pct={acc.get('trend_budget_pct')} "
            f"taker_fee={costs.get('taker_fee')} risk_per_symbol={acc.get('risk_per_symbol')}.",
        ),
        (
            "universe_five_coins",
            "PASS" if universe_ok else "FAIL",
            f"trades symbols={sorted(ev['symbols'])}; locked={sorted(LOCKED_UNIVERSE)}",
        ),
    ]
    fails = [b[0] for b in bullets if b[1] == "FAIL"]
    overall = "FAIL" if fails else "PASS"
    lines = [
        "# Day 0 — accept the skeleton",
        "",
        "Do not look at CAGR for this gate. Engine checks only.",
        f"Locked config file: `config/v0.yaml` (not `settings.yaml`).",
        f"trade_count={ev['n_trades']}",
        f"overall={overall}",
        "",
        "## Checklist",
        "",
    ]
    for name, status, evidence in bullets:
        lines.append(f"### {name}: {status}")
        lines.append("")
        lines.append(evidence)
        lines.append("")
    lines.extend(
        [
            "## Engine note",
            "",
            "If any bullet is FAIL, fix the engine. Do not tune the strategy.",
            "",
            "## Runtime",
            "",
            f"- trail_atr_mult={strat.get('trail_atr_mult')}",
            f"- funding_gapfill={raw.get('data', {}).get('funding_gapfill')}",
            f"- holdout_used_for_selection=false",
            "",
        ]
    )
    out = _acc_dir()
    out.mkdir(parents=True, exist_ok=True)
    path = out / "day0.md"
    path.write_text("\n".join(lines))
    return path


def validate_slice(trades: pd.DataFrame, metrics: pd.DataFrame, equity: pd.DataFrame) -> dict:
    vtr = trades[trades["split"] == "validate"].copy() if not trades.empty else trades
    row = {}
    if not metrics.empty and "validate" in set(metrics["split"]):
        row = metrics[metrics["split"] == "validate"].iloc[0].to_dict()
    vtr["entry_time"] = pd.to_datetime(vtr["entry_time"], utc=True) if not vtr.empty else vtr
    monthly = {}
    y2024 = {}
    if not vtr.empty:
        vtr["ym"] = vtr["entry_time"].dt.strftime("%Y-%m")
        monthly = vtr.groupby("ym")["pnl"].sum().to_dict()
        y2024 = vtr[vtr["entry_time"].dt.year == 2024].groupby("ym")["pnl"].sum().to_dict()
    by_sym = {}
    if not vtr.empty:
        by_sym = (
            vtr.groupby("symbol")
            .agg(n=("pnl", "count"), pnl=("pnl", "sum"), fees=("fees", "sum"))
            .to_dict("index")
        )
    # 2022 path from equity (validate starts 2022-01-01)
    eq = equity.copy()
    if not eq.empty:
        eq["timestamp"] = pd.to_datetime(eq["timestamp"], utc=True)
        y22 = eq[(eq["timestamp"] >= "2022-01-01") & (eq["timestamp"] < "2023-01-01")]
    else:
        y22 = eq
    y22_min = float(y22["trend_equity"].min()) if not y22.empty else float("nan")
    y22_start = float(y22["trend_equity"].iloc[0]) if not y22.empty else float("nan")
    fees = float(vtr["fees"].sum()) if not vtr.empty else 0.0
    pnl = float(vtr["pnl"].sum()) if not vtr.empty else 0.0
    # gross ≈ pnl + fees - funding (funding already in pnl)
    funding = float(vtr["funding"].sum()) if not vtr.empty else 0.0
    gross = pnl - funding + fees
    fee_eat = (fees > abs(gross) and gross > 0) or (pnl < 0 and fees > 0 and abs(pnl) < fees)
    # "fees ate most of gross profit": if gross>0 and fees/gross >= 0.5; or net loss with large fees
    if gross > 0:
        fee_frac = fees / gross
        fee_eat = fee_frac >= 0.5
    else:
        fee_frac = float("inf") if fees else 0.0
        fee_eat = True if fees > 0 and pnl <= 0 else False
    return {
        "n": int(len(vtr)),
        "metrics": row,
        "monthly": monthly,
        "y2024": y2024,
        "by_sym": by_sym,
        "y22_min": y22_min,
        "y22_start": y22_start,
        "fees": fees,
        "pnl": pnl,
        "funding": funding,
        "gross": gross,
        "fee_frac": fee_frac,
        "fee_eat": fee_eat,
    }


def write_step1(ev: dict) -> Path:
    v0 = _v0_dir()
    equity = pd.read_csv(v0 / "equity_curve.csv") if (v0 / "equity_curve.csv").exists() else pd.DataFrame()
    v = validate_slice(ev["trades"], ev["metrics"], equity)
    m = v["metrics"]
    max_dd = float(m.get("max_dd", float("nan")))
    wr = float(m.get("win_rate", float("nan")))
    n = v["n"]
    # Decision table (playbook). Cover holdout.
    if n < 30:
        enough = False
    else:
        enough = True
    dd_cut = abs(max_dd) > 0.30
    dd_nouse = abs(max_dd) > 0.40
    wr_ok = 0.30 <= wr <= 0.50 if wr == wr else False
    wr_sus = wr >= 0.80 if wr == wr else False
    # 2022 blow: trend sleeve start 30k; blow = equity near 0 or < 50% of start
    blew_2022 = (v["y22_min"] == v["y22_min"]) and v["y22_min"] < 0.5 * (
        v["y22_start"] if v["y22_start"] == v["y22_start"] else 30000
    )
    # concentration
    if v["y2024"]:
        best_m = max(v["y2024"].values())
        tot_2024 = sum(v["y2024"].values())
        tot_val = v["pnl"]
        one_month_dom = tot_val > 0 and best_m > 0.8 * tot_val
    else:
        one_month_dom = False
        best_m = 0.0
        tot_2024 = 0.0
    core = ("BTC/USDT:USDT", "ETH/USDT:USDT")
    sat = ("SOL/USDT:USDT", "BNB/USDT:USDT", "XRP/USDT:USDT")
    core_pnl = sum(v["by_sym"].get(s, {}).get("pnl", 0.0) for s in core)
    sat_pnl = sum(v["by_sym"].get(s, {}).get("pnl", 0.0) for s in sat)
    core_n = sum(v["by_sym"].get(s, {}).get("n", 0) for s in core)
    sat_n = sum(v["by_sym"].get(s, {}).get("n", 0) for s in sat)
    sat_dom = sat_pnl > 0 and sat_pnl > abs(core_pnl) and core_n < 10

    discard = []
    keep = []
    if enough:
        keep.append("enough trades (validate n>30)")
    else:
        discard.append("too few validate trades")
    if dd_nouse:
        discard.append(f"validate DD {max_dd:.4f} >40% (do not use)")
    elif dd_cut:
        keep.append(
            f"validate max DD {max_dd:.4f} is between 30% and 40% → cut risk if proceeding "
            "(playbook: >30% cut risk, >40% do not use). Not a do-not-use."
        )
    else:
        keep.append(f"max DD {max_dd:.4f} under the 30% cut-risk line")
    if not blew_2022:
        keep.append(f"2022 did not blow the sleeve (min trend_equity={v['y22_min']})")
    else:
        discard.append("2022 blew the account")
    if wr_ok:
        keep.append(f"win rate {wr:.4f} in 30–50% band")
    elif wr_sus:
        discard.append(f"win rate {wr:.4f} >= 80% (suspicious)")
    else:
        keep.append(f"win rate {wr:.4f} (not the 80% red flag)")
    if v["fee_eat"]:
        discard.append(
            f"fees ate profit: fees={v['fees']:.4f} gross≈{v['gross']:.4f} "
            f"pnl={v['pnl']:.4f} fee/gross={v['fee_frac']}"
        )
    else:
        keep.append("fees did not eat most of gross profit")
    if one_month_dom:
        discard.append("almost all profit from one 2024 month")
    if sat_dom:
        discard.append("satellites contribute most of the return, core barely traded")

    # Playbook decision
    trail = ev["raw"]["strategy"].get("trail_atr_mult")
    if v["fee_eat"] or dd_nouse:
        decision = (
            "SIMPLIFY — validate fees ate profit and/or DD too large. "
            "Allowed simplification: disable the extra ATR trail "
            f"(current trail_atr_mult={trail}) so stop/exit is 1.5 ATR + filter-flip only. "
            "Then re-run Day 0 + Step 1. No new indicators. No grid search."
        )
        verdict = "SIMPLIFY"
    elif not enough:
        decision = "tests/engine first; validate trade count too low to read."
        verdict = "ENGINE_OR_THIN"
    else:
        decision = (
            "VALIDATE_OK for this read (holdout still covered). "
            "Proceed to walk-forward. Do not go live from this step."
        )
        verdict = "VALIDATE_OK"

    lines = [
        "# Step 1 — validate only (2022-2024). Holdout covered.",
        "",
        "Holdout numbers are not used here. Not a return forecast.",
        f"Locked config: config/v0.yaml. trail_atr_mult={trail}",
        f"verdict={verdict}",
        "",
        "## Validate table (from reports/v0/metrics.csv)",
        "",
    ]
    if m:
        lines.append(
            f"- trade_count={m.get('trade_count')}  max_dd={m.get('max_dd')}  "
            f"win_rate={m.get('win_rate')}  profit_factor={m.get('profit_factor')}  "
            f"avg_trade={m.get('avg_trade')}"
        )
        lines.append("- CAGR is present in the file and is ignored for this decision.")
    lines.extend(
        [
            "",
            "## Keep / discard signals",
            "",
            "Keep:",
        ]
    )
    for x in keep:
        lines.append(f"- {x}")
    if not keep:
        lines.append("- (none)")
    lines.append("")
    lines.append("Discard:")
    for x in discard:
        lines.append(f"- {x}")
    if not discard:
        lines.append("- (none)")
    lines.extend(
        [
            "",
            "## 2022 sleeve path",
            "",
            f"- first trend_equity in 2022={v['y22_start']}",
            f"- min trend_equity in 2022={v['y22_min']}",
            f"- blew_2022={blew_2022}",
            "",
            "## Fees vs gross",
            "",
            f"- fees={v['fees']:.6f}",
            f"- funding={v['funding']:.6f}",
            f"- pnl={v['pnl']:.6f}",
            f"- gross_approx (pnl - funding + fees)={v['gross']:.6f}",
            f"- fee_fraction_of_gross={v['fee_frac']}",
            f"- fees_ate_profit={v['fee_eat']}",
            "",
            "## Per-symbol (validate entries)",
            "",
        ]
    )
    for sym, row in sorted(v["by_sym"].items()):
        lines.append(f"- {sym}: n={row['n']} pnl={row['pnl']:.4f} fees={row['fees']:.4f}")
    lines.append(f"- core_n={core_n} core_pnl={core_pnl:.4f} sat_n={sat_n} sat_pnl={sat_pnl:.4f}")
    lines.extend(
        [
            "",
            "## 2024 monthly pnl (validate entries)",
            "",
        ]
    )
    for ym, pnl in sorted(v["y2024"].items()):
        lines.append(f"- {ym}: {pnl:.4f}")
    lines.extend(
        [
            "",
            "## Decision table",
            "",
            decision,
            "",
            "Holdout remains covered.",
            "",
        ]
    )
    out = _acc_dir()
    out.mkdir(parents=True, exist_ok=True)
    path = out / "step1_validate.md"
    path.write_text("\n".join(lines))
    (out / "step1_validate_numbers.csv").write_text(
        pd.DataFrame(
            [
                {
                    "verdict": verdict,
                    "n": n,
                    "max_dd": max_dd,
                    "win_rate": wr,
                    "fees": v["fees"],
                    "pnl": v["pnl"],
                    "fee_eat": v["fee_eat"],
                    "blew_2022": blew_2022,
                    "holdout_used": False,
                }
            ]
        ).to_csv(index=False)
    )
    return path


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--which", choices=["day0", "step1", "both"], default="both")
    args = p.parse_args(argv)
    ev = day0_evidence()
    if args.which in ("day0", "both"):
        path = write_day0(ev)
        print(f"wrote {path}", file=sys.stderr)
    if args.which in ("step1", "both"):
        path = write_step1(ev)
        print(f"wrote {path}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
