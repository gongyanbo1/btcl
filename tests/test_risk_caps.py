"""Position and cluster caps: no 4th slot, no 3rd same-direction, cluster <= 1.5%."""

from __future__ import annotations

import pandas as pd

from crypto_trend_lab.broker import Portfolio
from crypto_trend_lab.sizing import SizeResult, compute_size
from tests.helpers import fake_cfg


def _open(port: Portfolio, symbol: str, side: int, risk: float, trend_eq: float) -> bool:
    ok, why = port.can_open(symbol, side, risk, trend_eq)
    if not ok:
        return False
    size = SizeResult(
        qty=1.0,
        notional=1000.0,
        margin=1000.0,
        leverage=1.0,
        risk_amount=risk,
        stop_price=90.0,
        stop_distance=10.0,
    )
    port.open_position(
        symbol,
        "core",
        side,
        size,
        fill_px=100.0,
        fee=0.5,
        ts=pd.Timestamp("2021-06-01", tz="UTC"),
        atr=10.0,
    )
    return True


def test_risk_caps_no_fourth_position():
    cfg = fake_cfg()
    port = Portfolio(cfg)
    eq = cfg.initial_trend()
    risk = cfg.risk_per_symbol * eq
    # Two long + one short = 3 positions (respects max_same_direction=2).
    assert _open(port, "BTC/USDT:USDT", +1, risk, eq)
    assert _open(port, "ETH/USDT:USDT", +1, risk, eq)
    assert _open(port, "SOL/USDT:USDT", -1, risk, eq)
    ok, why = port.can_open("BNB/USDT:USDT", -1, risk, eq)
    assert ok is False
    assert why == "max_open_positions"
    assert len(port.positions) == 3


def test_risk_caps_no_third_same_direction():
    cfg = fake_cfg()
    port = Portfolio(cfg)
    eq = cfg.initial_trend()
    # Tiny risk so cluster cap is not the binding constraint.
    risk = 0.001 * eq
    assert _open(port, "BTC/USDT:USDT", +1, risk, eq)
    assert _open(port, "ETH/USDT:USDT", +1, risk, eq)
    ok, why = port.can_open("SOL/USDT:USDT", +1, risk, eq)
    assert ok is False
    assert why == "max_same_direction"


def test_risk_caps_cluster_limit():
    cfg = fake_cfg()
    port = Portfolio(cfg)
    eq = cfg.initial_trend()
    # Booked risk 0.9% + new 0.7% = 1.6% > 1.5%. The first size is injected
    # (as if trend equity was higher at that fill) so the cluster check is
    # the binding constraint rather than risk_per_symbol.
    size = SizeResult(
        qty=1.0,
        notional=1000.0,
        margin=1000.0,
        leverage=1.0,
        risk_amount=0.009 * eq,
        stop_price=90.0,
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
    ok, why = port.can_open("ETH/USDT:USDT", +1, 0.007 * eq, eq)
    assert ok is False
    assert why == "cluster_cap"


def test_risk_caps_five_coins_at_one_pct_forbidden():
    """Locked rule: never open 5 coins at 1% each."""
    cfg = fake_cfg()
    port = Portfolio(cfg)
    eq = cfg.initial_trend()
    risk = 0.01 * eq
    opened = 0
    for sym in (
        "BTC/USDT:USDT",
        "ETH/USDT:USDT",
        "SOL/USDT:USDT",
        "BNB/USDT:USDT",
        "XRP/USDT:USDT",
    ):
        if _open(port, sym, +1, risk, eq):
            opened += 1
    assert opened <= 2
    assert len(port.positions) <= cfg.max_open_positions


def test_leverage_cap_reduces_risk():
    size = compute_size(
        entry_price=100.0,
        stop_distance=1.0,  # 1% stop → desired notional = risk / 0.01
        side=1,
        risk_amount=1000.0,  # wants 100_000 notional
        available_cash=10_000.0,
        max_leverage=3.0,
    )
    assert size is not None
    assert size.notional <= 10_000.0 * 3.0 + 1e-9
    assert size.leverage <= 3.0 + 1e-9
    assert size.risk_amount < 1000.0
