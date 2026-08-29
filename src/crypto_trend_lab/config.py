"""Load and validate the locked v0.1 YAML config."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

LOCKED_SYMBOLS = (
    "BTC/USDT:USDT",
    "ETH/USDT:USDT",
    "SOL/USDT:USDT",
    "BNB/USDT:USDT",
    "XRP/USDT:USDT",
)
CORE_SYMBOLS = ("BTC/USDT:USDT", "ETH/USDT:USDT")
SATELLITE_SYMBOLS = ("SOL/USDT:USDT", "BNB/USDT:USDT", "XRP/USDT:USDT")
PROCESS_ORDER = list(LOCKED_SYMBOLS)

SHORT_NAME = {
    "BTC/USDT:USDT": "BTC",
    "ETH/USDT:USDT": "ETH",
    "SOL/USDT:USDT": "SOL",
    "BNB/USDT:USDT": "BNB",
    "XRP/USDT:USDT": "XRP",
}


def repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def default_config_path() -> Path:
    return repo_root() / "config" / "v0.yaml"


@dataclass(frozen=True)
class SymbolSpec:
    name: str
    tier: str

    @property
    def short(self) -> str:
        return SHORT_NAME[self.name]

    @property
    def cache_key(self) -> str:
        return self.name.replace("/", "").replace(":", "")


@dataclass(frozen=True)
class Split:
    name: str
    start: str
    end: str


@dataclass(frozen=True)
class Config:
    raw: dict[str, Any]
    symbols: tuple[SymbolSpec, ...]
    splits: tuple[Split, ...]

    def get(self, *keys: str, default: Any = None) -> Any:
        cur: Any = self.raw
        for k in keys:
            if not isinstance(cur, dict) or k not in cur:
                return default
            cur = cur[k]
        return cur

    @property
    def starting_equity(self) -> float:
        return float(self.get("account", "starting_equity"))

    @property
    def reserve_pct(self) -> float:
        return float(self.get("account", "reserve_pct"))

    @property
    def trend_budget_pct(self) -> float:
        return float(self.get("account", "trend_budget_pct"))

    @property
    def swing_budget_pct(self) -> float:
        return float(self.get("account", "swing_budget_pct"))

    @property
    def max_leverage(self) -> float:
        return float(self.get("account", "max_leverage"))

    @property
    def risk_per_symbol(self) -> float:
        return float(self.get("account", "risk_per_symbol"))

    @property
    def risk_cluster_cap(self) -> float:
        return float(self.get("account", "risk_cluster_cap"))

    @property
    def max_open_positions(self) -> int:
        return int(self.get("account", "max_open_positions"))

    @property
    def max_same_direction(self) -> int:
        return int(self.get("account", "max_same_direction"))

    @property
    def daily_loss_halt(self) -> float:
        return float(self.get("account", "daily_loss_halt"))

    @property
    def weekly_loss_halt(self) -> float:
        return float(self.get("account", "weekly_loss_halt"))

    @property
    def taker_fee(self) -> float:
        return float(self.get("costs", "taker_fee"))

    @property
    def slippage_core(self) -> float:
        return float(self.get("costs", "slippage_core"))

    @property
    def slippage_satellite(self) -> float:
        return float(self.get("costs", "slippage_satellite"))

    @property
    def liquidation_buffer(self) -> float:
        return float(self.get("costs", "liquidation_buffer"))

    @property
    def funding_enabled(self) -> bool:
        return bool(self.get("costs", "funding_enabled"))

    @property
    def daily_sma(self) -> int:
        return int(self.get("strategy", "daily_sma"))

    @property
    def sma_slope_lookback(self) -> int:
        return int(self.get("strategy", "sma_slope_lookback"))

    @property
    def breakout_lookback(self) -> int:
        return int(self.get("strategy", "breakout_lookback"))

    @property
    def atr_period(self) -> int:
        return int(self.get("strategy", "atr_period"))

    @property
    def atr_stop_mult(self) -> float:
        return float(self.get("strategy", "atr_stop_mult"))

    @property
    def trail_atr_mult(self) -> float:
        return float(self.get("strategy", "trail_atr_mult"))

    @property
    def satellite_requires_btc_filter(self) -> bool:
        return bool(self.get("strategy", "satellite_requires_btc_filter"))

    @property
    def min_daily_bars(self) -> int:
        return int(self.get("data", "min_daily_bars"))

    @property
    def min_30d_quote_volume_usd(self) -> float:
        return float(self.get("data", "min_30d_quote_volume_usd"))

    @property
    def data_start(self) -> str:
        return str(self.get("data", "start"))

    def slippage_for(self, tier: str) -> float:
        if tier == "core":
            return self.slippage_core
        if tier == "satellite":
            return self.slippage_satellite
        raise ValueError(f"unknown tier: {tier}")

    def symbol(self, name: str) -> SymbolSpec:
        for s in self.symbols:
            if s.name == name:
                return s
        raise KeyError(name)

    def initial_reserve(self) -> float:
        return self.starting_equity * self.reserve_pct

    def initial_trend(self) -> float:
        return self.starting_equity * self.trend_budget_pct

    def initial_swing(self) -> float:
        return self.starting_equity * self.swing_budget_pct


def load_config(path: Path | None = None) -> Config:
    path = path or default_config_path()
    with path.open() as f:
        raw = yaml.safe_load(f)
    symbols = tuple(
        SymbolSpec(name=row["name"], tier=row["tier"]) for row in raw["data"]["symbols"]
    )
    names = tuple(s.name for s in symbols)
    if names != LOCKED_SYMBOLS:
        raise ValueError(f"universe is locked; got {names}, expected {LOCKED_SYMBOLS}")
    for s in symbols:
        if s.name in CORE_SYMBOLS and s.tier != "core":
            raise ValueError(f"{s.name} must be core")
        if s.name in SATELLITE_SYMBOLS and s.tier != "satellite":
            raise ValueError(f"{s.name} must be satellite")
    splits = tuple(
        Split(name=name, start=block["start"], end=block["end"])
        for name, block in raw["splits"].items()
    )
    return Config(raw=raw, symbols=symbols, splits=splits)
