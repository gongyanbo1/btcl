"""Taker fee, slippage, and funding cashflows."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass(frozen=True)
class Fill:
    price: float
    fee: float
    notional: float


def slippage_price(raw_price: float, side: int, is_open: bool, slip: float) -> float:
    """Apply slippage to a raw price.

    side: +1 long position, -1 short position.
    is_open: True for entry, False for exit.
    Buying the base (long entry / short exit) pays up; selling pays down.
    """
    buying = (side > 0 and is_open) or (side < 0 and not is_open)
    if buying:
        return raw_price * (1.0 + slip)
    return raw_price * (1.0 - slip)


def taker_fee(notional: float, fee_rate: float) -> float:
    return abs(notional) * fee_rate


def make_fill(raw_price: float, qty: float, side: int, is_open: bool, slip: float, fee_rate: float) -> Fill:
    px = slippage_price(raw_price, side, is_open, slip)
    notional = abs(qty) * px
    return Fill(price=px, fee=taker_fee(notional, fee_rate), notional=notional)


def funding_cashflow(side: int, notional: float, funding_rate: float) -> float:
    """Cash received (positive) or paid (negative).

    When funding_rate > 0, longs pay shorts. Cashflow = -side * notional * rate.
    """
    return -float(side) * abs(notional) * float(funding_rate)


def is_funding_timestamp(ts: pd.Timestamp) -> bool:
    t = pd.Timestamp(ts)
    if t.tzinfo is None:
        t = t.tz_localize("UTC")
    else:
        t = t.tz_convert("UTC")
    return t.hour in (0, 8, 16) and t.minute == 0 and t.second == 0
