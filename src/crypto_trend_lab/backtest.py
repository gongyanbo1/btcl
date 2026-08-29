"""Bar-by-bar 4h backtest. Signal on close, fill on next open."""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from crypto_trend_lab.broker import PendingOrder, Portfolio, stop_raw_price, stop_reason
from crypto_trend_lab.config import PROCESS_ORDER, Config
from crypto_trend_lab.costs import make_fill
from crypto_trend_lab.data import MarketData
from crypto_trend_lab.eligibility import is_eligible
from crypto_trend_lab.signals import (
    REGIME_RANGING,
    compute_symbol_signals,
    desired_entry_side,
    regime_matches_side,
)
from crypto_trend_lab.sizing import compute_size


@dataclass
class PreparedSymbol:
    name: str
    tier: str
    daily: pd.DataFrame
    fourh: pd.DataFrame
    funding: pd.DataFrame
    fourh_by_ts: dict


@dataclass
class BacktestResult:
    portfolio: Portfolio
    warnings: list[str] = field(default_factory=list)
    prepared: dict[str, PreparedSymbol] = field(default_factory=dict)


def split_for(ts: pd.Timestamp, cfg: Config) -> str:
    t = pd.Timestamp(ts)
    if t.tzinfo is None:
        t = t.tz_localize("UTC")
    else:
        t = t.tz_convert("UTC")
    d = pd.Timestamp(year=t.year, month=t.month, day=t.day)
    for sp in cfg.splits:
        start = pd.Timestamp(sp.start)
        end = pd.Timestamp(sp.end)
        if start <= d <= end:
            return sp.name
    return "out_of_split"


def _index_funding(df: pd.DataFrame) -> dict[pd.Timestamp, float]:
    if df is None or df.empty:
        return {}
    out: dict[pd.Timestamp, float] = {}
    for _, row in df.iterrows():
        ts = pd.Timestamp(row["timestamp"])
        if ts.tzinfo is None:
            ts = ts.tz_localize("UTC")
        else:
            ts = ts.tz_convert("UTC")
        out[ts] = float(row["funding_rate"])
    return out


def prepare_market(market: MarketData, cfg: Config) -> dict[str, PreparedSymbol]:
    prepared: dict[str, PreparedSymbol] = {}
    for spec in cfg.symbols:
        sd = market.symbols.get(spec.name)
        if sd is None or sd.fourh.empty:
            continue
        daily, fourh = compute_symbol_signals(
            sd.daily,
            sd.fourh,
            sma_period=cfg.daily_sma,
            slope_lookback=cfg.sma_slope_lookback,
            breakout_lookback=cfg.breakout_lookback,
            atr_period=cfg.atr_period,
        )
        fourh = fourh.copy()
        fourh["timestamp"] = pd.to_datetime(fourh["timestamp"], utc=True)
        fourh = fourh.sort_values("timestamp").reset_index(drop=True)
        by_ts = {pd.Timestamp(r["timestamp"]): r for _, r in fourh.iterrows()}
        prepared[spec.name] = PreparedSymbol(
            name=spec.name,
            tier=spec.tier,
            daily=daily,
            fourh=fourh,
            funding=sd.funding,
            fourh_by_ts=by_ts,
        )
    return prepared


def _marks_at(prepared: dict[str, PreparedSymbol], ts: pd.Timestamp, field: str) -> dict[str, float]:
    marks: dict[str, float] = {}
    for name, ps in prepared.items():
        row = ps.fourh_by_ts.get(ts)
        if row is not None:
            marks[name] = float(row[field])
    return marks


def run_backtest(market: MarketData, cfg: Config) -> BacktestResult:
    prepared = prepare_market(market, cfg)
    port = Portfolio(cfg)
    warnings = list(market.warnings)

    if not prepared:
        warnings.append("No symbol 4h data available. Backtest produced no trades.")
        return BacktestResult(portfolio=port, warnings=warnings, prepared=prepared)

    clock: set[pd.Timestamp] = set()
    for ps in prepared.values():
        clock.update(ps.fourh["timestamp"].tolist())
    times = sorted(pd.Timestamp(t) for t in clock)

    funding_maps = {name: _index_funding(ps.funding) for name, ps in prepared.items()}
    pending: dict[str, PendingOrder] = {}
    prev_regime: dict[str, str] = {}
    btc_name = "BTC/USDT:USDT"

    def btc_regime_at(ts: pd.Timestamp) -> str:
        ps = prepared.get(btc_name)
        if ps is None:
            return REGIME_RANGING
        row = ps.fourh_by_ts.get(ts)
        if row is None:
            return REGIME_RANGING
        val = row.get("daily_regime", REGIME_RANGING)
        if pd.isna(val):
            return REGIME_RANGING
        return str(val)

    for ts in times:
        open_marks = _marks_at(prepared, ts, "open")
        close_marks = _marks_at(prepared, ts, "close")
        split = split_for(ts, cfg)
        port.update_halts(ts, open_marks if open_marks else close_marks)

        # 1) Fills at open: exits first, then entries in locked symbol order.
        for name in PROCESS_ORDER:
            order = pending.pop(name, None)
            if order is None or order.kind != "exit":
                if order is not None:
                    pending[name] = order
                continue
            ps = prepared.get(name)
            if ps is None or ts not in ps.fourh_by_ts:
                pending[name] = order
                continue
            if name not in port.positions:
                continue
            row = ps.fourh_by_ts[ts]
            pos = port.positions[name]
            fill = make_fill(
                float(row["open"]),
                pos.qty,
                pos.side,
                False,
                cfg.slippage_for(pos.tier),
                cfg.taker_fee,
            )
            port.close_position(name, fill.price, fill.fee, ts, order.reason, split)

        for name in PROCESS_ORDER:
            order = pending.pop(name, None)
            if order is None:
                continue
            if order.kind != "entry":
                pending[name] = order
                continue
            ps = prepared.get(name)
            if ps is None or ts not in ps.fourh_by_ts:
                continue
            if name in port.positions:
                continue
            row = ps.fourh_by_ts[ts]
            atr = order.atr
            if atr is None or not pd.notna(atr) or atr <= 0:
                port.skip_log.append(f"{ts} {name} skip: no_atr")
                continue
            raw_open = float(row["open"])
            # Provisional fill price to size against (slippage on the open).
            slip = cfg.slippage_for(ps.tier)
            dummy_fill = make_fill(raw_open, 1.0, order.side, True, slip, cfg.taker_fee)
            stop_dist = cfg.atr_stop_mult * float(atr)
            trend_eq = port.trend_equity(open_marks)
            target_risk = cfg.risk_per_symbol * max(trend_eq, 0.0)
            size = compute_size(
                dummy_fill.price,
                stop_dist,
                order.side,
                target_risk,
                port.available_cash(),
                cfg.max_leverage,
            )
            if size is None:
                port.skip_log.append(f"{ts} {name} skip: size_none")
                continue
            ok, why = port.can_open(name, order.side, size.risk_amount, trend_eq)
            if not ok:
                port.skip_log.append(f"{ts} {name} skip: {why}")
                continue
            real_fill = make_fill(
                raw_open, size.qty, order.side, True, slip, cfg.taker_fee
            )
            # Recompute stop from actual fill price.
            size = size.__class__(
                qty=size.qty,
                notional=real_fill.notional,
                margin=size.margin,
                leverage=size.leverage,
                risk_amount=size.qty * stop_dist,
                stop_price=real_fill.price - order.side * stop_dist,
                stop_distance=stop_dist,
            )
            if size.stop_price <= 0:
                port.skip_log.append(f"{ts} {name} skip: invalid_stop")
                continue
            port.open_position(
                name,
                ps.tier,
                order.side,
                size,
                real_fill.price,
                real_fill.fee,
                ts,
                float(atr),
            )

        # 2) Funding: apply a historical rate only when one exists at this 4h open.
        if cfg.funding_enabled:
            for name in list(port.positions):
                ps = prepared.get(name)
                if ps is None or ts not in ps.fourh_by_ts:
                    continue
                rate = funding_maps[name].get(ts)
                if rate is None:
                    continue
                mark = float(ps.fourh_by_ts[ts]["open"])
                port.apply_funding(name, rate, mark)

        # 3) Intrabar stop / liquidation (uses this bar's OHLC, stop from prior close).
        for name in PROCESS_ORDER:
            if name not in port.positions:
                continue
            ps = prepared.get(name)
            if ps is None or ts not in ps.fourh_by_ts:
                continue
            row = ps.fourh_by_ts[ts]
            pos = port.positions[name]
            raw = stop_raw_price(float(row["open"]), float(row["high"]), float(row["low"]), pos)
            if raw is None:
                continue
            reason = stop_reason(
                pos,
                raw,
                float(row["open"]),
                bar_high=float(row["high"]),
                bar_low=float(row["low"]),
            )
            fill = make_fill(
                raw, pos.qty, pos.side, False, cfg.slippage_for(pos.tier), cfg.taker_fee
            )
            port.close_position(name, fill.price, fill.fee, ts, reason, split)

        # 4) Close: trail update, then signals for next open.
        btc_reg = btc_regime_at(ts)
        for name in PROCESS_ORDER:
            ps = prepared.get(name)
            if ps is None or ts not in ps.fourh_by_ts:
                continue
            row = ps.fourh_by_ts[ts]
            atr = row.get("atr")
            if name in port.positions and pd.notna(atr) and cfg.trail_atr_mult > 0:
                port.trail_stop(name, float(row["close"]), float(atr))

            regime = str(row.get("daily_regime") or REGIME_RANGING)
            if pd.isna(row.get("daily_regime")):
                regime = REGIME_RANGING

            if name in port.positions:
                pos = port.positions[name]
                own_ok = regime_matches_side(regime, pos.side)
                btc_ok = True
                if pos.tier == "satellite" and cfg.satellite_requires_btc_filter:
                    btc_ok = regime_matches_side(btc_reg, pos.side)
                if not own_ok or not btc_ok:
                    pending[name] = PendingOrder(
                        symbol=name,
                        kind="exit",
                        side=pos.side,
                        reason="filter_flip",
                        signal_time=ts,
                    )
                prev_regime[name] = regime
                continue

            long_bo = bool(row.get("long_breakout")) if pd.notna(row.get("long_breakout")) else False
            short_bo = bool(row.get("short_breakout")) if pd.notna(row.get("short_breakout")) else False
            side = desired_entry_side(
                regime,
                long_bo,
                short_bo,
                ps.tier,
                btc_reg,
                cfg.satellite_requires_btc_filter,
            )
            prev_regime[name] = regime
            if side is None:
                continue
            if not pd.notna(atr):
                continue
            # Eligibility uses daily bars with timestamp <= this 4h bar's open
            # (completed dailies already encoded in regime; bar count as-of open).
            ok, why = is_eligible(
                ps.daily,
                ts + pd.Timedelta(hours=4),
                cfg.min_daily_bars,
                cfg.min_30d_quote_volume_usd,
            )
            if not ok:
                port.skip_log.append(f"{ts} {name} skip: {why}")
                continue
            pending[name] = PendingOrder(
                symbol=name,
                kind="entry",
                side=side,
                reason="breakout",
                signal_time=ts,
                atr=float(atr),
            )

        port.record_equity(ts, close_marks if close_marks else open_marks, split)

    # Flatten leftovers at last available open after last bar (no invented px).
    if times:
        last = times[-1]
        last_split = split_for(last, cfg)
        for name in list(port.positions):
            ps = prepared.get(name)
            if ps is None or last not in ps.fourh_by_ts:
                continue
            pos = port.positions[name]
            px = float(ps.fourh_by_ts[last]["close"])
            fill = make_fill(
                px, pos.qty, pos.side, False, cfg.slippage_for(pos.tier), cfg.taker_fee
            )
            port.close_position(name, fill.price, fill.fee, last, "end_of_data", last_split)

    return BacktestResult(portfolio=port, warnings=warnings, prepared=prepared)
