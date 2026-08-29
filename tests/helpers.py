"""FAKE in-memory fixtures. Not market data. Not for reports."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import yaml

from crypto_trend_lab.config import Config, SymbolSpec, Split, load_config
from crypto_trend_lab.data import MarketData, SymbolData


def fake_cfg() -> Config:
    """Locked YAML, loaded from the repo so tests use the real parameter set."""
    return load_config()


def cfg_from_dict(raw: dict) -> Config:
    symbols = tuple(SymbolSpec(name=r["name"], tier=r["tier"]) for r in raw["data"]["symbols"])
    splits = tuple(
        Split(name=n, start=b["start"], end=b["end"]) for n, b in raw["splits"].items()
    )
    return Config(raw=raw, symbols=symbols, splits=splits)


def load_raw_yaml() -> dict:
    path = Path(__file__).resolve().parents[1] / "config" / "v0.yaml"
    with path.open() as f:
        return yaml.safe_load(f)


def ohlcv_frame(
    start: str,
    periods: int,
    freq: str,
    price: float = 100.0,
    drift: float = 0.0,
    range_frac: float = 0.01,
    volume: float = 1_000_000.0,
) -> pd.DataFrame:
    """Deterministic synthetic OHLCV. Labeled fake by module docstring."""
    idx = pd.date_range(start, periods=periods, freq=freq, tz="UTC")
    rows = []
    px = float(price)
    for i, ts in enumerate(idx):
        o = px
        c = px * (1.0 + drift)
        h = max(o, c) * (1.0 + range_frac)
        l = min(o, c) * (1.0 - range_frac)
        qv = volume * c
        rows.append(
            {
                "timestamp": ts,
                "open": o,
                "high": h,
                "low": l,
                "close": c,
                "volume": volume,
                "quote_volume": qv,
            }
        )
        px = c
    return pd.DataFrame(rows)


def make_breakout_4h(
    n: int = 40,
    start: str = "2021-01-01",
    base: float = 100.0,
    breakout_at: int | None = None,
    side: int = 1,
) -> pd.DataFrame:
    """Flat range then a close breakout at `breakout_at` (default n-2)."""
    if breakout_at is None:
        breakout_at = n - 2
    idx = pd.date_range(start, periods=n, freq="4h", tz="UTC")
    rows = []
    for i, ts in enumerate(idx):
        o = base
        h = base * 1.01
        l = base * 0.99
        c = base
        if i == breakout_at:
            if side > 0:
                c = base * 1.03
                h = c * 1.001
            else:
                c = base * 0.97
                l = c * 0.999
        rows.append(
            {
                "timestamp": ts,
                "open": o if i != breakout_at + 1 else (base * 1.02 if side > 0 else base * 0.98),
                "high": h,
                "low": l,
                "close": c,
                "volume": 1_000_000.0,
                "quote_volume": 1_000_000.0 * c,
            }
        )
    return pd.DataFrame(rows)


def trending_daily(
    start: str = "2019-01-01",
    periods: int = 260,
    start_price: float = 10000.0,
    drift: float = 0.004,
    volume: float = 50_000.0,
) -> pd.DataFrame:
    """Slow uptrend so SMA200 is defined and sloped up after bar 204."""
    return ohlcv_frame(start, periods, "1D", price=start_price, drift=drift, volume=volume)


def ranging_daily(
    start: str = "2019-01-01",
    periods: int = 260,
    start_price: float = 10000.0,
    volume: float = 50_000.0,
) -> pd.DataFrame:
    """Constant price: close == SMA and slope == 0 → ranging / no new entries."""
    return ohlcv_frame(start, periods, "1D", price=start_price, drift=0.0, volume=volume)


def fourh_from_daily(daily: pd.DataFrame, breakout_last: bool = True, side: int = 1) -> pd.DataFrame:
    """Six 4h bars per daily bar. Optional breakout on the last completed 4h of the series."""
    rows = []
    for _, d in daily.iterrows():
        day = pd.Timestamp(d["timestamp"])
        if day.tzinfo is None:
            day = day.tz_localize("UTC")
        base = float(d["close"])
        for h in (0, 4, 8, 12, 16, 20):
            ts = day + pd.Timedelta(hours=h)
            rows.append(
                {
                    "timestamp": ts,
                    "open": base,
                    "high": base * 1.005,
                    "low": base * 0.995,
                    "close": base,
                    "volume": float(d["volume"]) / 6.0,
                    "quote_volume": float(d["quote_volume"]) / 6.0,
                }
            )
    df = pd.DataFrame(rows)
    if breakout_last and len(df) > 25:
        i = len(df) - 2
        base = float(df.loc[i, "close"])
        if side > 0:
            df.loc[i, "close"] = base * 1.03
            df.loc[i, "high"] = base * 1.031
            df.loc[i + 1, "open"] = base * 1.02
        else:
            df.loc[i, "close"] = base * 0.97
            df.loc[i, "low"] = base * 0.969
            df.loc[i + 1, "open"] = base * 0.98
    return df


def symbol_data(name: str, tier: str, daily: pd.DataFrame, fourh: pd.DataFrame) -> SymbolData:
    return SymbolData(
        symbol=name,
        tier=tier,
        daily=daily,
        fourh=fourh,
        funding=pd.DataFrame(columns=["timestamp", "funding_rate"]),
    )


def market_from(pairs: dict[str, SymbolData]) -> MarketData:
    return MarketData(symbols=pairs, source="FAKE_FIXTURE")
