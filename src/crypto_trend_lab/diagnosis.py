"""Compare trail 0.25 vs no-trail on design+validate. Diagnosis only."""

from __future__ import annotations

import copy
from collections import Counter
from pathlib import Path

import pandas as pd

from crypto_trend_lab.backtest import BacktestResult, run_backtest
from crypto_trend_lab.config import Config, repo_root
from crypto_trend_lab.data import MarketData
from crypto_trend_lab.grid import slice_selection


def with_trail_mult(cfg: Config, mult: float) -> Config:
    raw = copy.deepcopy(cfg.raw)
    raw["strategy"]["trail_atr_mult"] = float(mult)
    return Config(raw=raw, symbols=cfg.symbols, splits=cfg.splits)


def _hold_hours(trade) -> float:
    dt = pd.Timestamp(trade.exit_time) - pd.Timestamp(trade.entry_time)
    return float(dt.total_seconds() / 3600.0)


def summarize_trades(trades, variant: str) -> dict:
    n = len(trades)
    holds = [_hold_hours(t) for t in trades] if trades else []
    reasons = Counter(t.reason for t in trades)
    return {
        "variant": variant,
        "trade_count": n,
        "avg_hold_hours": float(sum(holds) / n) if n else float("nan"),
        "median_hold_hours": float(pd.Series(holds).median()) if holds else float("nan"),
        "fee_sum": float(sum(t.fees for t in trades)),
        "funding_sum": float(sum(t.funding for t in trades)),
        "pnl_sum": float(sum(t.pnl for t in trades)),
        "reason_stop": int(reasons.get("stop", 0)),
        "reason_trail": int(reasons.get("trail", 0)),
        "reason_filter_flip": int(reasons.get("filter_flip", 0)),
        "reason_liquidation": int(reasons.get("liquidation", 0)),
        "reason_end_of_data": int(reasons.get("end_of_data", 0)),
        "reason_other": int(n - sum(reasons.get(k, 0) for k in (
            "stop", "trail", "filter_flip", "liquidation", "end_of_data"
        ))),
        "holdout_used": False,
    }


def run_pair(market: MarketData, cfg: Config) -> tuple[dict, dict, BacktestResult, BacktestResult]:
    trail_cfg = with_trail_mult(cfg, 0.25)
    none_cfg = with_trail_mult(cfg, 0.0)
    trail_res = run_backtest(market, trail_cfg)
    none_res = run_backtest(market, none_cfg)
    trail_eq = pd.DataFrame(trail_res.portfolio.equity_points)
    none_eq = pd.DataFrame(none_res.portfolio.equity_points)
    _, trail_tr = slice_selection(trail_eq, trail_res.portfolio.trades, cfg)
    _, none_tr = slice_selection(none_eq, none_res.portfolio.trades, cfg)
    return (
        summarize_trades(trail_tr, "trail_0.25"),
        summarize_trades(none_tr, "no_trail"),
        trail_res,
        none_res,
    )


def default_diagnosis_dir() -> Path:
    return repo_root() / "reports" / "v0" / "diagnosis"
