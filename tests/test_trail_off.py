"""trail_atr_mult <= 0 must not move the stop (text-faithful v0.1)."""

from __future__ import annotations

import pandas as pd

from crypto_trend_lab.broker import Portfolio, stop_reason
from crypto_trend_lab.diagnosis import with_trail_mult
from crypto_trend_lab.sizing import SizeResult
from tests.helpers import fake_cfg


def _open(port: Portfolio, stop: float) -> None:
    size = SizeResult(
        qty=1.0,
        notional=1000.0,
        margin=1000.0,
        leverage=1.0,
        risk_amount=10.0,
        stop_price=stop,
        stop_distance=10.0,
    )
    port.open_position(
        "BTC/USDT:USDT",
        "core",
        +1,
        size,
        fill_px=100.0,
        fee=0.5,
        ts=pd.Timestamp("2021-06-01", tz="UTC"),
        atr=10.0,
    )


def test_trail_zero_does_not_move_stop():
    cfg = with_trail_mult(fake_cfg(), 0.0)
    port = Portfolio(cfg)
    _open(port, stop=90.0)
    port.trail_stop("BTC/USDT:USDT", close=120.0, atr=10.0)
    assert port.positions["BTC/USDT:USDT"].stop == 90.0
    assert port.positions["BTC/USDT:USDT"].initial_stop == 90.0


def test_trail_positive_tightens_stop():
    cfg = with_trail_mult(fake_cfg(), 0.25)
    port = Portfolio(cfg)
    _open(port, stop=90.0)
    port.trail_stop("BTC/USDT:USDT", close=120.0, atr=10.0)
    # 120 - 0.25*10 = 117.5, tighter than 90
    assert port.positions["BTC/USDT:USDT"].stop == 117.5


def test_stop_reason_trail_vs_initial():
    cfg = with_trail_mult(fake_cfg(), 0.25)
    port = Portfolio(cfg)
    _open(port, stop=90.0)
    pos = port.positions["BTC/USDT:USDT"]
    pos.stop = 117.5
    # Bar low 116 hits trail only
    assert stop_reason(pos, 117.5, 120.0, bar_high=121.0, bar_low=116.0) == "trail"
    # Bar low 89 hits initial stop
    assert stop_reason(pos, 89.0, 100.0, bar_high=101.0, bar_low=89.0) == "stop"
