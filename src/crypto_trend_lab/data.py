"""Fetch and cache Binance USDT-M perps. Never fabricate prices."""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from crypto_trend_lab.config import Config, repo_root

OHLCV_COLS = ("timestamp", "open", "high", "low", "close", "volume", "quote_volume")
FUNDING_COLS = ("timestamp", "funding_rate")

LOCKED_TIMEFRAMES = ("1d", "4h")


class DataUnavailableError(RuntimeError):
    """Raised when live download fails and no real cache is present."""


@dataclass
class SymbolData:
    symbol: str
    tier: str
    daily: pd.DataFrame
    fourh: pd.DataFrame
    funding: pd.DataFrame


@dataclass
class MarketData:
    symbols: dict[str, SymbolData] = field(default_factory=dict)
    source: str = "empty"
    warnings: list[str] = field(default_factory=list)

    def has_ohlcv(self) -> bool:
        return any(
            (not s.daily.empty) or (not s.fourh.empty) for s in self.symbols.values()
        )


def raw_dir(root: Path | None = None) -> Path:
    return (root or repo_root()) / "data" / "raw"


def _empty_ohlcv() -> pd.DataFrame:
    return pd.DataFrame(columns=list(OHLCV_COLS))


def _empty_funding() -> pd.DataFrame:
    return pd.DataFrame(columns=list(FUNDING_COLS))


def normalize_ohlcv(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return _empty_ohlcv()
    out = df.copy()
    out["timestamp"] = pd.to_datetime(out["timestamp"], utc=True)
    for col in ("open", "high", "low", "close", "volume", "quote_volume"):
        if col not in out.columns:
            if col == "quote_volume" and "volume" in out.columns and "close" in out.columns:
                out["quote_volume"] = out["volume"].astype(float) * out["close"].astype(float)
            else:
                raise ValueError(f"OHLCV missing column {col}")
        out[col] = out[col].astype(float)
    out = out.loc[:, list(OHLCV_COLS)]
    out = out.sort_values("timestamp").drop_duplicates("timestamp").reset_index(drop=True)
    return out


def normalize_funding(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return _empty_funding()
    out = df.copy()
    out["timestamp"] = pd.to_datetime(out["timestamp"], utc=True)
    out["funding_rate"] = out["funding_rate"].astype(float)
    out = out.loc[:, list(FUNDING_COLS)]
    out = out.sort_values("timestamp").drop_duplicates("timestamp").reset_index(drop=True)
    return out


def cache_paths(spec, root: Path | None = None) -> dict[str, Path]:
    d = raw_dir(root)
    key = spec.cache_key
    return {
        "1d": d / f"{key}_1d.csv",
        "4h": d / f"{key}_4h.csv",
        "funding": d / f"{key}_funding.csv",
    }


def write_csv(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False)


def read_ohlcv_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        return _empty_ohlcv()
    return normalize_ohlcv(pd.read_csv(path))


def read_funding_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        return _empty_funding()
    return normalize_funding(pd.read_csv(path))


def load_cached(cfg: Config, root: Path | None = None) -> MarketData:
    market = MarketData(source="cache")
    missing: list[str] = []
    for spec in cfg.symbols:
        paths = cache_paths(spec, root)
        daily = read_ohlcv_csv(paths["1d"])
        fourh = read_ohlcv_csv(paths["4h"])
        funding = read_funding_csv(paths["funding"])
        if daily.empty or fourh.empty:
            missing.append(spec.name)
        market.symbols[spec.name] = SymbolData(
            symbol=spec.name,
            tier=spec.tier,
            daily=daily,
            fourh=fourh,
            funding=funding,
        )
    if missing:
        market.warnings.append(
            "CACHE MISSING or incomplete for: " + ", ".join(missing)
        )
        market.source = "cache_incomplete"
    else:
        market.source = "cache"
    return market


def _since_ms(iso_date: str) -> int:
    ts = pd.Timestamp(iso_date, tz="UTC")
    return int(ts.value // 1_000_000)


def _ms_to_ts(ms: int) -> pd.Timestamp:
    return pd.Timestamp(ms, unit="ms", tz="UTC")


def _fetch_ohlcv_paginated(exchange, symbol: str, timeframe: str, since_ms: int) -> pd.DataFrame:
    rows: list[list] = []
    cursor = since_ms
    limit = 1500
    while True:
        batch = exchange.fetch_ohlcv(symbol, timeframe=timeframe, since=cursor, limit=limit)
        if not batch:
            break
        rows.extend(batch)
        last = batch[-1][0]
        nxt = last + 1
        if nxt <= cursor:
            break
        cursor = nxt
        if len(batch) < limit:
            break
    if not rows:
        return _empty_ohlcv()
    # ccxt kline: [ts, o, h, l, c, vol] — quote volume is not in the unified 6-tuple.
    # Approximate quote_volume as volume * close. Documented in assumptions.
    recs = []
    seen: set[int] = set()
    for r in rows:
        ts = int(r[0])
        if ts in seen:
            continue
        seen.add(ts)
        o, h, l, c, v = (float(r[1]), float(r[2]), float(r[3]), float(r[4]), float(r[5]))
        recs.append(
            {
                "timestamp": _ms_to_ts(ts),
                "open": o,
                "high": h,
                "low": l,
                "close": c,
                "volume": v,
                "quote_volume": v * c,
            }
        )
    return normalize_ohlcv(pd.DataFrame(recs))


def _fetch_funding_paginated(exchange, symbol: str, since_ms: int) -> pd.DataFrame:
    rows: list[dict] = []
    cursor = since_ms
    limit = 1000
    while True:
        batch = exchange.fetch_funding_rate_history(symbol, since=cursor, limit=limit)
        if not batch:
            break
        rows.extend(batch)
        last = batch[-1]
        last_ms = int(last["timestamp"])
        nxt = last_ms + 1
        if nxt <= cursor:
            break
        cursor = nxt
        if len(batch) < limit:
            break
    if not rows:
        return _empty_funding()
    recs = []
    seen: set[int] = set()
    for r in rows:
        ts = int(r["timestamp"])
        if ts in seen:
            continue
        seen.add(ts)
        recs.append(
            {
                "timestamp": _ms_to_ts(ts),
                "funding_rate": float(r["fundingRate"]),
            }
        )
    return normalize_funding(pd.DataFrame(recs))


def _make_exchange():
    import ccxt

    klass = getattr(ccxt, "binanceusdm", None) or ccxt.binance
    return klass(
        {
            "enableRateLimit": True,
            "timeout": 30000,
            "options": {"defaultType": "swap"},
        }
    )


def fetch_and_cache(cfg: Config, root: Path | None = None, exchange=None) -> MarketData:
    """Download all locked symbols. Fail loudly; never invent prices."""
    try:
        ex = exchange or _make_exchange()
    except Exception as exc:  # noqa: BLE001
        raise DataUnavailableError(f"ccxt exchange init failed: {exc}") from exc

    try:
        ex.load_markets()
    except Exception as exc:  # noqa: BLE001
        raise DataUnavailableError(
            "EXCHANGE UNAVAILABLE — no fabricated prices written. "
            f"{type(exc).__name__}: {exc}\n"
            "If this is HTTP 451, Binance is blocking this location. "
            "Re-run `python -m crypto_trend_lab.fetch` from an allowed network. "
            "See data/README.md."
        ) from exc

    market = MarketData(source="ccxt")
    errors: list[str] = []
    for spec in cfg.symbols:
        paths = cache_paths(spec, root)
        try:
            print(f"[fetch] {spec.name} 1d ...", file=sys.stderr)
            daily = _fetch_ohlcv_paginated(ex, spec.name, "1d", _since_ms(cfg.data_start))
            print(f"[fetch] {spec.name} 4h ...", file=sys.stderr)
            fourh = _fetch_ohlcv_paginated(ex, spec.name, "4h", _since_ms(cfg.data_start))
            print(f"[fetch] {spec.name} funding ...", file=sys.stderr)
            funding = _fetch_funding_paginated(ex, spec.name, _since_ms(cfg.data_start))
            if daily.empty or fourh.empty:
                raise DataUnavailableError(
                    f"{spec.name}: empty OHLCV from exchange (daily={len(daily)} fourh={len(fourh)})"
                )
            write_csv(daily, paths["1d"])
            write_csv(fourh, paths["4h"])
            write_csv(funding, paths["funding"])
            market.symbols[spec.name] = SymbolData(
                symbol=spec.name, tier=spec.tier, daily=daily, fourh=fourh, funding=funding
            )
        except DataUnavailableError:
            raise
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{spec.name}: {type(exc).__name__}: {exc}")

    if errors:
        msg = "DATA DOWNLOAD FAILED (no fabricated prices written for failed symbols):\n  " + "\n  ".join(
            errors
        )
        print(msg, file=sys.stderr)
        raise DataUnavailableError(msg)
    return market


def load_or_fetch(cfg: Config, root: Path | None = None, fetch: bool = True) -> MarketData:
    cached = load_cached(cfg, root)
    if cached.has_ohlcv() and cached.source == "cache":
        return cached
    if not fetch:
        cached.warnings.append(
            "DOWNLOAD SKIPPED. Cache incomplete. Refusing to fabricate prices."
        )
        return cached
    try:
        return fetch_and_cache(cfg, root)
    except DataUnavailableError as exc:
        cached.warnings.append(str(exc))
        cached.warnings.append(
            "LIVE DOWNLOAD FAILED. Using whatever real cache exists. "
            "NO FABRICATED PRICES. Reports on missing symbols/splits will be skipped."
        )
        print(str(exc), file=sys.stderr)
        print(
            "LIVE DOWNLOAD FAILED. Not fabricating prices. See data/README.md.",
            file=sys.stderr,
        )
        return cached
