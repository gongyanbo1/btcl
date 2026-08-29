"""<200 daily bars or low 30d quote volume blocks new entries."""

from __future__ import annotations

import pandas as pd

from crypto_trend_lab.backtest import run_backtest
from crypto_trend_lab.eligibility import is_eligible
from tests.helpers import (
    fake_cfg,
    fourh_from_daily,
    market_from,
    symbol_data,
    trending_daily,
)


def test_eligibility_blocks_short_history():
    daily = trending_daily(periods=50, volume=80_000.0)
    asof = daily["timestamp"].iloc[-1] + pd.Timedelta(days=1)
    ok, why = is_eligible(daily, asof, min_daily_bars=200, min_30d_quote_volume_usd=1.0)
    assert ok is False
    assert "min_daily_bars" in why


def test_eligibility_blocks_low_volume():
    daily = trending_daily(periods=260, volume=1.0)  # quote vol ~ price * 1
    asof = daily["timestamp"].iloc[-1] + pd.Timedelta(days=1)
    ok, why = is_eligible(
        daily,
        asof,
        min_daily_bars=200,
        min_30d_quote_volume_usd=200_000_000,
    )
    assert ok is False
    assert "min_30d_quote_volume" in why


def test_eligibility_passes_when_both_met():
    daily = trending_daily(periods=260, volume=80_000.0)
    asof = daily["timestamp"].iloc[-1] + pd.Timedelta(days=1)
    ok, why = is_eligible(
        daily,
        asof,
        min_daily_bars=200,
        min_30d_quote_volume_usd=200_000_000,
    )
    assert ok is True
    assert why == "ok"


def test_eligibility_blocks_new_entries_in_backtest():
    cfg = fake_cfg()
    # SMA200 can fire, but 30d quote volume is far below $200M.
    daily = trending_daily(periods=260, start_price=10000.0, drift=0.004, volume=1.0)
    fourh = fourh_from_daily(daily, breakout_last=True, side=1)
    market = market_from(
        {"BTC/USDT:USDT": symbol_data("BTC/USDT:USDT", "core", daily, fourh)}
    )
    result = run_backtest(market, cfg)
    assert result.portfolio.trades == []
    assert any("min_30d_quote_volume" in s for s in result.portfolio.skip_log)
