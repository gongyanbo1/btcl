"""Satellites may not open when BTC daily filter is ranging."""

from __future__ import annotations

from crypto_trend_lab.backtest import run_backtest
from crypto_trend_lab.signals import REGIME_LONG, REGIME_RANGING, desired_entry_side
from tests.helpers import (
    fake_cfg,
    fourh_from_daily,
    market_from,
    ranging_daily,
    symbol_data,
    trending_daily,
)


def test_desired_entry_satellite_blocked_when_btc_ranging():
    side = desired_entry_side(
        daily_regime_value=REGIME_LONG,
        long_breakout=True,
        short_breakout=False,
        tier="satellite",
        btc_regime=REGIME_RANGING,
        satellite_requires_btc=True,
    )
    assert side is None


def test_desired_entry_satellite_allowed_when_btc_long():
    side = desired_entry_side(
        daily_regime_value=REGIME_LONG,
        long_breakout=True,
        short_breakout=False,
        tier="satellite",
        btc_regime=REGIME_LONG,
        satellite_requires_btc=True,
    )
    assert side == 1


def test_satellite_blocked_when_btc_ranging():
    cfg = fake_cfg()
    btc_daily = ranging_daily(periods=260, start_price=10000.0, volume=80_000.0)
    sat_daily = trending_daily(periods=260, start_price=100.0, drift=0.005, volume=80_000.0)
    btc_4h = fourh_from_daily(btc_daily, breakout_last=True, side=1)
    sat_4h = fourh_from_daily(sat_daily, breakout_last=True, side=1)

    market = market_from(
        {
            "BTC/USDT:USDT": symbol_data("BTC/USDT:USDT", "core", btc_daily, btc_4h),
            "SOL/USDT:USDT": symbol_data("SOL/USDT:USDT", "satellite", sat_daily, sat_4h),
        }
    )
    result = run_backtest(market, cfg)
    sol = [t for t in result.portfolio.trades if t.symbol == "SOL/USDT:USDT"]
    assert sol == []
    assert "SOL/USDT:USDT" not in result.portfolio.positions
