"""Risk-inverted sizing with a 3x leverage cap. Isolated margin only."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SizeResult:
    qty: float
    notional: float
    margin: float
    leverage: float
    risk_amount: float
    stop_price: float
    stop_distance: float


MIN_NOTIONAL = 10.0


def liquidation_price(entry_px: float, side: int, leverage: float, buffer: float) -> float | None:
    """Approx isolated liq: distance = 1/leverage - buffer.

    Returns None when the distance is non-positive (over-collateralized enough
    that this approximation says price cannot liquidate the isolated margin).
    """
    if leverage <= 0:
        return None
    dist = (1.0 / leverage) - buffer
    if dist <= 0:
        return None
    if side > 0:
        px = entry_px * (1.0 - dist)
        return px if px > 0 else 0.0
    return entry_px * (1.0 + dist)


def compute_size(
    entry_price: float,
    stop_distance: float,
    side: int,
    risk_amount: float,
    available_cash: float,
    max_leverage: float,
) -> SizeResult | None:
    """qty = risk / stop_distance; cap notional at max_leverage * available_cash.

    Prefer 1x when cash covers notional. Use leverage only when needed, never
    above max_leverage. If the cap binds, accept smaller risk.
    """
    if (
        entry_price <= 0
        or stop_distance <= 0
        or risk_amount <= 0
        or available_cash <= 0
        or max_leverage <= 0
    ):
        return None

    qty = risk_amount / stop_distance
    notional = qty * entry_price
    max_notional = available_cash * max_leverage
    if notional > max_notional:
        notional = max_notional
        qty = notional / entry_price

    if notional < MIN_NOTIONAL or qty <= 0:
        return None

    if notional <= available_cash:
        margin = notional
        leverage = notional / margin
    else:
        margin = notional / max_leverage
        if margin > available_cash + 1e-9:
            notional = available_cash * max_leverage
            qty = notional / entry_price
            margin = available_cash
        leverage = notional / margin if margin > 0 else max_leverage

    actual_risk = qty * stop_distance
    stop_price = entry_price - side * stop_distance
    if stop_price <= 0:
        return None
    return SizeResult(
        qty=float(qty),
        notional=float(notional),
        margin=float(margin),
        leverage=float(leverage),
        risk_amount=float(actual_risk),
        stop_price=float(stop_price),
        stop_distance=float(stop_distance),
    )
