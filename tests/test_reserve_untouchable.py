"""Reserve 55% never funds losses or position margin."""

from __future__ import annotations

import pandas as pd

from crypto_trend_lab.broker import Portfolio
from crypto_trend_lab.sizing import SizeResult
from tests.helpers import fake_cfg


def test_reserve_untouchable():
    cfg = fake_cfg()
    port = Portfolio(cfg)
    reserved = cfg.initial_reserve()
    swing = cfg.initial_swing()
    assert port.reserve_equity == reserved
    assert abs(reserved - 55_000.0) < 1e-9
    assert abs(swing - 15_000.0) < 1e-9
    assert abs(port.cash - 30_000.0) < 1e-9

    size = SizeResult(
        qty=10.0,
        notional=10_000.0,
        margin=10_000.0,
        leverage=1.0,
        risk_amount=210.0,
        stop_price=900.0,
        stop_distance=100.0,
    )
    port.open_position(
        "BTC/USDT:USDT",
        "core",
        +1,
        size,
        fill_px=1000.0,
        fee=5.0,
        ts=pd.Timestamp("2021-01-01", tz="UTC"),
        atr=100.0,
    )
    # Realize a large loss on the trend sleeve.
    port.close_position(
        "BTC/USDT:USDT",
        exit_px=100.0,
        fee=5.0,
        ts=pd.Timestamp("2021-01-02", tz="UTC"),
        reason="stop",
        split="design",
    )
    assert port.reserve_equity == reserved
    assert port.swing_equity == swing
    # Trend cash moved; reserve did not cover the loss.
    assert port.cash < 30_000.0
    assert port.reserve + port.swing == reserved + swing
    marks = {}
    assert port.account_equity(marks) == port.reserve + port.swing + port.trend_equity(marks)
    assert abs(port.reserve - 55_000.0) < 1e-6


def test_cannot_size_from_reserve():
    cfg = fake_cfg()
    port = Portfolio(cfg)
    # Drain trend cash.
    port.cash = 0.0
    from crypto_trend_lab.sizing import compute_size

    size = compute_size(
        entry_price=100.0,
        stop_distance=5.0,
        side=1,
        risk_amount=210.0,
        available_cash=port.available_cash(),
        max_leverage=cfg.max_leverage,
    )
    assert size is None
    assert port.reserve_equity == cfg.initial_reserve()
