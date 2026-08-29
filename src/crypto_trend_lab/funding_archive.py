"""Real historical funding gap-fill. Never invent rates.

OKX public `funding-rate-history` only returns ~3 months. The public
Binance USDT-M monthly archive (`data.binance.vision`) has fundingRate
zips from listing. That is a venue mismatch: prices stay OKX; older
funding timestamps may come from Binance USDT-M. Documented in
assumptions.md. OKX rows win on the same timestamp.
"""

from __future__ import annotations

import io
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import pandas as pd

from crypto_trend_lab.config import Config
from crypto_trend_lab.data import (
    FUNDING_COLS,
    cache_paths,
    normalize_funding,
    read_funding_csv,
    write_csv,
)

BINANCE_VISION_SYMBOLS = {
    "BTC/USDT:USDT": "BTCUSDT",
    "ETH/USDT:USDT": "ETHUSDT",
    "SOL/USDT:USDT": "SOLUSDT",
    "BNB/USDT:USDT": "BNBUSDT",
    "XRP/USDT:USDT": "XRPUSDT",
}

VISION_URL = (
    "https://data.binance.vision/data/futures/um/monthly/fundingRate/"
    "{sym}/{sym}-fundingRate-{year:04d}-{month:02d}.zip"
)

_UA = "crypto-trend-lab/0.1 (research; no fabricated rates)"


def vision_cache_path(spec, root: Path | None = None) -> Path:
    return cache_paths(spec, root)["funding"].with_name(
        f"{spec.cache_key}_funding_binance_vision.csv"
    )


def merge_funding(okx: pd.DataFrame, fill: pd.DataFrame) -> pd.DataFrame:
    """OKX wins on duplicate timestamps. Empty sides stay empty (no invented rows)."""
    o = normalize_funding(okx)
    f = normalize_funding(fill)
    if o.empty and f.empty:
        return normalize_funding(None)
    if o.empty:
        return f
    if f.empty:
        return o
    both = pd.concat([f, o], ignore_index=True)
    both = both.sort_values("timestamp").drop_duplicates("timestamp", keep="last")
    return normalize_funding(both)


def parse_binance_vision_csv(text: str) -> pd.DataFrame:
    """Parse one monthly fundingRate CSV from data.binance.vision."""
    df = pd.read_csv(io.StringIO(text))
    if df.empty:
        return normalize_funding(None)
    if "calc_time" not in df.columns or "last_funding_rate" not in df.columns:
        raise ValueError("binance vision funding CSV missing calc_time/last_funding_rate")
    ts = pd.to_datetime(df["calc_time"].astype("int64"), unit="ms", utc=True)
    # Match 4h-open keys: floor sub-second offsets to the hour.
    ts = ts.dt.floor("h")
    out = pd.DataFrame(
        {
            "timestamp": ts,
            "funding_rate": df["last_funding_rate"].astype(float),
        }
    )
    return normalize_funding(out)


def _month_range(start_iso: str, end: datetime | None = None) -> list[tuple[int, int]]:
    start = pd.Timestamp(start_iso, tz="UTC").tz_localize(None).to_period("M")
    end_ts = pd.Timestamp(end or datetime.now(timezone.utc))
    if end_ts.tzinfo is not None:
        end_ts = end_ts.tz_convert("UTC").tz_localize(None)
    end_p = end_ts.to_period("M")
    out: list[tuple[int, int]] = []
    cur = start
    while cur <= end_p:
        out.append((int(cur.year), int(cur.month)))
        cur += 1
    return out


def _http_get(url: str, timeout: int = 30) -> bytes | None:
    req = Request(url, headers={"User-Agent": _UA})
    try:
        with urlopen(req, timeout=timeout) as resp:
            return resp.read()
    except HTTPError as exc:
        if exc.code == 404:
            return None
        raise
    except URLError:
        raise


def fetch_vision_month(binance_sym: str, year: int, month: int) -> pd.DataFrame | None:
    """Return that month's rates, or None if the archive has no file (404)."""
    url = VISION_URL.format(sym=binance_sym, year=year, month=month)
    raw = _http_get(url)
    if raw is None:
        return None
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        names = zf.namelist()
        if not names:
            return None
        text = zf.read(names[0]).decode("utf-8")
    return parse_binance_vision_csv(text)


def backfill_symbol_vision(
    spec,
    start_iso: str,
    root: Path | None = None,
    fetch: bool = True,
) -> pd.DataFrame:
    """Load cached Binance-vision funding; download missing months if fetch=True."""
    path = vision_cache_path(spec, root)
    cached = read_funding_csv(path)
    if not fetch:
        return cached
    binance_sym = BINANCE_VISION_SYMBOLS.get(spec.name)
    if binance_sym is None:
        return cached
    have: set[tuple[int, int]] = set()
    if not cached.empty:
        months = pd.to_datetime(cached["timestamp"], utc=True).dt.to_period("M")
        have = {(int(p.year), int(p.month)) for p in months}
    frames = [cached] if not cached.empty else []
    for year, month in _month_range(start_iso):
        if (year, month) in have:
            continue
        try:
            month_df = fetch_vision_month(binance_sym, year, month)
        except Exception as exc:  # noqa: BLE001
            print(
                f"[funding] {spec.name} vision {year}-{month:02d} failed "
                f"({type(exc).__name__}: {exc}). Not inventing rates.",
                file=sys.stderr,
            )
            continue
        if month_df is None or month_df.empty:
            continue
        print(
            f"[funding] {spec.name} vision {year}-{month:02d} n={len(month_df)}",
            file=sys.stderr,
        )
        frames.append(month_df)
    if not frames:
        return normalize_funding(None)
    out = normalize_funding(pd.concat(frames, ignore_index=True))
    write_csv(out, path)
    return out


def attach_funding_gapfill(market, cfg: Config, root: Path | None = None, fetch: bool = True):
    """Merge Binance-vision archive into each symbol's funding (OKX wins)."""
    notes: list[str] = []
    for spec in cfg.symbols:
        sd = market.symbols.get(spec.name)
        if sd is None:
            continue
        fill = backfill_symbol_vision(spec, cfg.data_start, root=root, fetch=fetch)
        merged = merge_funding(sd.funding, fill)
        n_okx = 0 if sd.funding is None or sd.funding.empty else len(sd.funding)
        n_fill = 0 if fill is None or fill.empty else len(fill)
        n_merged = 0 if merged is None or merged.empty else len(merged)
        notes.append(
            f"{spec.name}: okx_funding_n={n_okx} vision_n={n_fill} merged_n={n_merged}"
        )
        sd.funding = merged
    if notes:
        market.warnings.append(
            "Funding gap-fill source=binance_vision (data.binance.vision monthly "
            "fundingRate zips). OKX rows win on the same timestamp. Venue mismatch "
            "is a data-source assumption, not a strategy change. Rates are not invented."
        )
        market.warnings.extend(notes)
    return market
