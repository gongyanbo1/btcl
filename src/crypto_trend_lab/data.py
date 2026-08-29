"""Fetch and cache OKX USDT-margined perps. Never fabricate prices."""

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


# OKX market candles: max 300. History before a coin's listTime is empty.
_TF_MS = {"1d": 86_400_000, "4h": 14_400_000}
_OKX_OHLCV_LIMIT = 300
_OKX_FUNDING_LIMIT = 100


def _fetch_ohlcv_paginated(exchange, symbol: str, timeframe: str, since_ms: int) -> pd.DataFrame:
    if timeframe not in _TF_MS:
        raise ValueError(f"unsupported timeframe {timeframe}")
    bar_ms = _TF_MS[timeframe]
    step = _OKX_OHLCV_LIMIT * bar_ms
    cursor = int(since_ms)
    now = int(exchange.milliseconds())
    rows: list[list] = []
    seen: set[int] = set()
    empty_skips = 0
    while cursor < now:
        batch = exchange.fetch_ohlcv(symbol, timeframe=timeframe, since=cursor, limit=_OKX_OHLCV_LIMIT)
        if not batch:
            empty_skips += 1
            cursor += step
            if empty_skips > 80:
                break
            continue
        empty_skips = 0
        for r in batch:
            ts = int(r[0])
            if ts < since_ms or ts in seen:
                continue
            seen.add(ts)
            rows.append(r)
        last = int(batch[-1][0])
        nxt = last + 1
        if nxt <= cursor:
            cursor += step
        else:
            cursor = nxt
        if last >= now - 2 * bar_ms:
            break
    if not rows:
        return _empty_ohlcv()
    # ccxt kline: [ts, o, h, l, c, vol] — quote volume is not in the unified 6-tuple.
    # Approximate quote_volume as volume * close. Documented in assumptions.
    recs = []
    for r in rows:
        ts = int(r[0])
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
    """OKX funding history is newest-first. Page backward with `after`."""
    recs: list[dict] = []
    seen: set[int] = set()
    after = None
    pages = 0
    while pages < 400:
        params: dict = {}
        if after is not None:
            params["after"] = after
        batch = exchange.fetch_funding_rate_history(
            symbol, since=None, limit=_OKX_FUNDING_LIMIT, params=params
        )
        pages += 1
        if not batch:
            break
        batch = sorted(batch, key=lambda r: int(r["timestamp"]))
        oldest = int(batch[0]["timestamp"])
        new_on_page = 0
        for r in batch:
            ts = int(r["timestamp"])
            if ts < since_ms or ts in seen:
                continue
            if r.get("fundingRate") is None:
                continue
            seen.add(ts)
            new_on_page += 1
            recs.append({"timestamp": _ms_to_ts(ts), "funding_rate": float(r["fundingRate"])})
        if oldest <= since_ms:
            break
        if after is not None and oldest >= after:
            break
        if new_on_page == 0 and after is not None:
            break
        after = oldest
    if not recs:
        return _empty_funding()
    return normalize_funding(pd.DataFrame(recs))


def _make_exchange(exchange_id: str = "okx"):
    import ccxt

    eid = str(exchange_id).lower()
    if eid != "okx":
        raise DataUnavailableError(
            f"v0.1 data layer fetches OKX USDT-margined swaps only (got {exchange_id}). "
            "No fabricated prices."
        )
    return ccxt.okx(
        {
            "enableRateLimit": True,
            "timeout": 30000,
            "options": {"defaultType": "swap"},
        }
    )


def resolve_ccxt_symbol(exchange, public_name: str) -> str:
    """Keep public config names; map only if the venue id differs."""
    if public_name in getattr(exchange, "markets", {}):
        market = exchange.market(public_name)
        native = market.get("id")
        print(f"[fetch] {public_name} -> {native}", file=sys.stderr)
        return public_name
    raise DataUnavailableError(
        f"{public_name}: not listed as an OKX USDT-margined swap. No fabricated prices."
    )


def fetch_and_cache(cfg: Config, root: Path | None = None, exchange=None) -> MarketData:
    """Download all locked symbols. Fail loudly; never invent prices."""
    try:
        ex = exchange or _make_exchange(str(cfg.get("data", "exchange", default="okx")))
    except DataUnavailableError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise DataUnavailableError(f"ccxt exchange init failed: {exc}") from exc

    try:
        ex.load_markets()
    except Exception as exc:  # noqa: BLE001
        raise DataUnavailableError(
            "EXCHANGE UNAVAILABLE — no fabricated prices written. "
            f"{type(exc).__name__}: {exc}\n"
            "Re-run `python -m crypto_trend_lab.fetch` when OKX is reachable. "
            "See data/README.md."
        ) from exc

    market = MarketData(source="okx")
    errors: list[str] = []
    for spec in cfg.symbols:
        paths = cache_paths(spec, root)
        try:
            ccxt_symbol = resolve_ccxt_symbol(ex, spec.name)
            print(f"[fetch] {spec.name} 1d ...", file=sys.stderr)
            daily = _fetch_ohlcv_paginated(ex, ccxt_symbol, "1d", _since_ms(cfg.data_start))
            print(f"[fetch] {spec.name} 4h ...", file=sys.stderr)
            fourh = _fetch_ohlcv_paginated(ex, ccxt_symbol, "4h", _since_ms(cfg.data_start))
            print(f"[fetch] {spec.name} funding ...", file=sys.stderr)
            funding = _fetch_funding_paginated(ex, ccxt_symbol, _since_ms(cfg.data_start))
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
    from crypto_trend_lab.funding_archive import attach_funding_gapfill

    cached = load_cached(cfg, root)
    if cached.has_ohlcv() and cached.source == "cache":
        return attach_funding_gapfill(cached, cfg, root=root, fetch=fetch)
    if not fetch:
        cached.warnings.append(
            "DOWNLOAD SKIPPED. Cache incomplete. Refusing to fabricate prices."
        )
        return attach_funding_gapfill(cached, cfg, root=root, fetch=False)
    try:
        live = fetch_and_cache(cfg, root)
        return attach_funding_gapfill(live, cfg, root=root, fetch=True)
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
        return attach_funding_gapfill(cached, cfg, root=root, fetch=fetch)
