"""Signal on close; fill at the next bar's open (plus slippage)."""

from __future__ import annotations

import pandas as pd

from crypto_trend_lab.backtest import run_backtest
from crypto_trend_lab.costs import slippage_price
from crypto_trend_lab.signals import donchian_breakout
from tests.helpers import (
    fake_cfg,
    fourh_from_daily,
    market_from,
    symbol_data,
    trending_daily,
)


def test_fill_is_next_open():
    cfg = fake_cfg()
    daily = trending_daily(periods=260, start_price=10000.0, drift=0.004, volume=80_000.0)
    fourh = fourh_from_daily(daily, breakout_last=True, side=1)

    bo = donchian_breakout(fourh, lookback=cfg.breakout_lookback)
    assert bo["long_breakout"].fillna(False).any(), "fixture must contain a long breakout"

    market = market_from(
        {
            "BTC/USDT:USDT": symbol_data("BTC/USDT:USDT", "core", daily, fourh),
        }
    )
    result = run_backtest(market, cfg)
    btc_trades = [t for t in result.portfolio.trades if t.symbol == "BTC/USDT:USDT"]
    assert btc_trades, "expected at least one BTC fill from the breakout fixture"
    trade = btc_trades[0]
    fourh = fourh.copy()
    fourh["timestamp"] = pd.to_datetime(fourh["timestamp"], utc=True)
    fill_rows = fourh[fourh["timestamp"] == pd.Timestamp(trade.entry_time)]
    assert len(fill_rows) == 1
    fill_row = fill_rows.iloc[0]
    expected = slippage_price(float(fill_row["open"]), +1, True, cfg.slippage_core)
    assert abs(trade.entry_px - expected) < 1e-8
    prev = fourh[fourh["timestamp"] < fill_row["timestamp"]].iloc[-1]
    prev_bo = donchian_breakout(fourh, lookback=cfg.breakout_lookback)
    prev_flag = bool(prev_bo.loc[prev.name, "long_breakout"])
    assert prev_flag, "fill bar must be the 4h open after a close breakout"
