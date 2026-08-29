"""Isolated-margin paper broker: positions, caps, reserve lock, funding."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from crypto_trend_lab.config import Config
from crypto_trend_lab.costs import funding_cashflow, make_fill
from crypto_trend_lab.sizing import SizeResult, liquidation_price


@dataclass
class Position:
    symbol: str
    tier: str
    side: int
    qty: float
    entry_px: float
    entry_time: pd.Timestamp
    stop: float
    margin: float
    leverage: float
    risk_amount: float
    liq_price: float | None
    fees: float = 0.0
    funding: float = 0.0
    atr_at_entry: float = 0.0
    initial_stop: float = 0.0


@dataclass
class Trade:
    symbol: str
    side: str
    entry_time: pd.Timestamp
    exit_time: pd.Timestamp
    entry_px: float
    exit_px: float
    qty: float
    fees: float
    funding: float
    pnl: float
    reason: str
    split: str


@dataclass
class PendingOrder:
    symbol: str
    kind: str  # entry | exit
    side: int
    reason: str
    signal_time: pd.Timestamp
    atr: float | None = None


class Portfolio:
    """Trend-sleeve only. Reserve and swing cash never move."""

    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.reserve = cfg.initial_reserve()
        self.swing = cfg.initial_swing()
        self.cash = cfg.initial_trend()
        self.positions: dict[str, Position] = {}
        self.trades: list[Trade] = []
        self.skip_log: list[str] = []
        self.day_start_equity: float | None = None
        self.week_start_equity: float | None = None
        self.day_key: str | None = None
        self.week_key: str | None = None
        self.new_entries_halted_day = False
        self.new_entries_halted_week = False
        self.equity_points: list[dict] = []

    @property
    def reserve_equity(self) -> float:
        return self.reserve

    @property
    def swing_equity(self) -> float:
        return self.swing

    def unrealized(self, marks: dict[str, float]) -> float:
        total = 0.0
        for sym, pos in self.positions.items():
            px = marks.get(sym, pos.entry_px)
            total += pos.side * pos.qty * (px - pos.entry_px)
        return total

    def allocated_margin(self) -> float:
        return sum(p.margin for p in self.positions.values())

    def trend_equity(self, marks: dict[str, float]) -> float:
        return self.cash + self.allocated_margin() + self.unrealized(marks)

    def account_equity(self, marks: dict[str, float]) -> float:
        return self.reserve + self.swing + self.trend_equity(marks)

    def available_cash(self) -> float:
        return max(self.cash, 0.0)

    def same_direction(self, side: int) -> list[Position]:
        return [p for p in self.positions.values() if p.side == side]

    def can_open(
        self,
        symbol: str,
        side: int,
        risk_amount: float,
        trend_eq: float,
    ) -> tuple[bool, str]:
        if symbol in self.positions:
            return False, "already_open"
        if self.new_entries_halted_day:
            return False, "daily_loss_halt"
        if self.new_entries_halted_week:
            return False, "weekly_loss_halt"
        if len(self.positions) >= self.cfg.max_open_positions:
            return False, "max_open_positions"
        same = self.same_direction(side)
        if len(same) >= self.cfg.max_same_direction:
            return False, "max_same_direction"
        cap_eq = max(trend_eq, 0.0)
        if risk_amount > self.cfg.risk_per_symbol * cap_eq + 1e-9:
            return False, "symbol_risk_cap"
        cluster = sum(p.risk_amount for p in same) + risk_amount
        if cluster > self.cfg.risk_cluster_cap * cap_eq + 1e-9:
            return False, "cluster_cap"
        return True, "ok"

    def update_halts(self, ts: pd.Timestamp, marks: dict[str, float]) -> None:
        t = pd.Timestamp(ts)
        if t.tzinfo is None:
            t = t.tz_localize("UTC")
        else:
            t = t.tz_convert("UTC")
        day_key = t.strftime("%Y-%m-%d")
        iso = t.isocalendar()
        week_key = f"{iso.year}-W{iso.week:02d}"
        eq = self.trend_equity(marks)
        if day_key != self.day_key:
            self.day_key = day_key
            self.day_start_equity = eq
            self.new_entries_halted_day = False
        if week_key != self.week_key:
            self.week_key = week_key
            self.week_start_equity = eq
            self.new_entries_halted_week = False
        if self.day_start_equity is not None:
            dd = self.day_start_equity - eq
            if dd >= self.cfg.daily_loss_halt * self.day_start_equity:
                self.new_entries_halted_day = True
        if self.week_start_equity is not None:
            wd = self.week_start_equity - eq
            if wd >= self.cfg.weekly_loss_halt * self.week_start_equity:
                self.new_entries_halted_week = True

    def open_position(
        self,
        spec_name: str,
        tier: str,
        side: int,
        size: SizeResult,
        fill_px: float,
        fee: float,
        ts: pd.Timestamp,
        atr: float,
    ) -> Position | None:
        if fee + size.margin > self.cash + 1e-9:
            self.skip_log.append(f"{ts} {spec_name} skip: insufficient_cash")
            return None
        liq = liquidation_price(fill_px, side, size.leverage, self.cfg.liquidation_buffer)
        pos = Position(
            symbol=spec_name,
            tier=tier,
            side=side,
            qty=size.qty,
            entry_px=fill_px,
            entry_time=ts,
            stop=size.stop_price,
            margin=size.margin,
            leverage=size.leverage,
            risk_amount=size.risk_amount,
            liq_price=liq,
            fees=fee,
            atr_at_entry=atr,
            initial_stop=size.stop_price,
        )
        self.cash -= size.margin + fee
        self.positions[spec_name] = pos
        return pos

    def close_position(
        self,
        symbol: str,
        exit_px: float,
        fee: float,
        ts: pd.Timestamp,
        reason: str,
        split: str,
    ) -> Trade | None:
        pos = self.positions.pop(symbol, None)
        if pos is None:
            return None
        pnl_move = pos.side * pos.qty * (exit_px - pos.entry_px)
        self.cash += pos.margin + pnl_move - fee
        total_fees = pos.fees + fee
        trade = Trade(
            symbol=symbol,
            side="long" if pos.side > 0 else "short",
            entry_time=pos.entry_time,
            exit_time=ts,
            entry_px=pos.entry_px,
            exit_px=exit_px,
            qty=pos.qty,
            fees=total_fees,
            funding=pos.funding,
            pnl=pnl_move - total_fees + pos.funding,
            reason=reason,
            split=split,
        )
        self.trades.append(trade)
        return trade

    def apply_funding(self, symbol: str, rate: float, mark: float) -> float:
        pos = self.positions.get(symbol)
        if pos is None:
            return 0.0
        notional = pos.qty * mark
        cf = funding_cashflow(pos.side, notional, rate)
        self.cash += cf
        pos.funding += cf
        return cf

    def trail_stop(self, symbol: str, close: float, atr: float) -> None:
        """Ratchet stop toward price. No-op when trail_atr_mult <= 0 (off)."""
        pos = self.positions.get(symbol)
        if pos is None or not pd.notna(atr) or atr <= 0:
            return
        if self.cfg.trail_atr_mult <= 0:
            return
        offset = self.cfg.trail_atr_mult * atr
        if pos.side > 0:
            candidate = close - offset
            if candidate > pos.stop:
                pos.stop = candidate
        else:
            candidate = close + offset
            if candidate < pos.stop:
                pos.stop = candidate

    def record_equity(self, ts: pd.Timestamp, marks: dict[str, float], split: str) -> None:
        self.equity_points.append(
            {
                "timestamp": ts,
                "split": split,
                "trend_equity": self.trend_equity(marks),
                "reserve_equity": self.reserve_equity,
                "swing_equity": self.swing_equity,
                "account_equity": self.account_equity(marks),
                "open_positions": len(self.positions),
            }
        )


def fill_from_open(open_px: float, side: int, is_open: bool, slip: float, fee_rate: float, qty: float):
    return make_fill(open_px, qty, side, is_open, slip, fee_rate)


def stop_raw_price(bar_open: float, bar_high: float, bar_low: float, pos: Position) -> float | None:
    """Return raw stop/liq fill price if hit this bar, else None.

    Liquidation only if the open gaps through liq. Otherwise a continuous
    path hits the stop first.
    """
    if pos.side > 0:
        if pos.liq_price is not None and bar_open <= pos.liq_price:
            return bar_open
        if bar_open <= pos.stop:
            return bar_open
        if bar_low <= pos.stop:
            return pos.stop
        return None
    if pos.liq_price is not None and bar_open >= pos.liq_price:
        return bar_open
    if bar_open >= pos.stop:
        return bar_open
    if bar_high >= pos.stop:
        return pos.stop
    return None


def stop_reason(
    pos: Position,
    raw_px: float,
    bar_open: float,
    bar_high: float | None = None,
    bar_low: float | None = None,
) -> str:
    """Classify stop vs trail vs liquidation.

    If the bar would have hit the *initial* 1.5 ATR stop, label `stop`.
    If only a tightened trail level was hit, label `trail`.
    """
    if pos.side > 0:
        if pos.liq_price is not None and bar_open <= pos.liq_price:
            return "liquidation"
        init = pos.initial_stop if pos.initial_stop else pos.stop
        low = bar_low if bar_low is not None else raw_px
        if bar_open <= init or low <= init:
            return "stop"
        return "trail"
    if pos.liq_price is not None and bar_open >= pos.liq_price:
        return "liquidation"
    init = pos.initial_stop if pos.initial_stop else pos.stop
    high = bar_high if bar_high is not None else raw_px
    if bar_open >= init or high >= init:
        return "stop"
    return "trail"
