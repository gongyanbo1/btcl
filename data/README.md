# Data

v0.1 pulls Binance USDT-M perpetual OHLCV and funding via ccxt.

## Fetch

From the repo root, after `pip install -e .`:

```bash
python -m crypto_trend_lab.fetch
```

This writes (when the exchange responds):

```
data/raw/BTCUSDT_1d.csv
data/raw/BTCUSDT_4h.csv
data/raw/BTCUSDT_funding.csv
data/raw/ETHUSDT_1d.csv
...
```

CSV columns for OHLCV: `timestamp,open,high,low,close,volume,quote_volume`
(UTC). Funding: `timestamp,funding_rate`.

## Failure mode

If download fails, the fetcher exits non-zero and prints the error.
It does **not** synthesize close prices, volume, or funding rates.

Binance USDT-M (`fapi.binance.com`) may return HTTP 451 from some
regions. That is a location block, not a reason to invent prices. Fetch
again from a network Binance allows.

`scripts/run_v0.py` will still emit `reports/v0/` with empty/skipped
splits and a loud note in `assumptions.md` plus `status.txt`. Those
skipped numbers are not market results.

## What is not here

- No fabricated historical prices in `data/raw/`
- Tiny synthetic series used by pytest live only under `tests/` and are
  labeled as fixtures
- Do not copy test fixtures into `data/raw/` and treat them as Binance data
