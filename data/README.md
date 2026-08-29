# Data

v0.1 pulls OKX USDT-margined perpetual swap OHLCV and funding via ccxt.
This is a venue/data-source choice, not a strategy change.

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

OKX public funding history is ~3 months. Older timestamps are filled
from Binance USDT-M public monthly zips
(`data.binance.vision/.../fundingRate/`). Cached separately as
`*_funding_binance_vision.csv`. Merge prefers OKX on overlap. This is a
data-source assumption, not a strategy change. Rates are not invented.

Public config names (`BTC/USDT:USDT`, …) match ccxt unified OKX swap
ids. Native instrument ids are `BTC-USDT-SWAP`, `ETH-USDT-SWAP`,
`SOL-USDT-SWAP`, `BNB-USDT-SWAP`, `XRP-USDT-SWAP`.

## Failure mode

If download fails, the fetcher exits non-zero and prints the error.
It does **not** synthesize close prices, volume, or funding rates.

`scripts/run_v0.py` will still emit `reports/v0/` with empty/skipped
splits and a loud note in `assumptions.md` plus `status.txt`. Those
skipped numbers are not market results.

## What is not here

- No fabricated historical prices in `data/raw/`
- Tiny synthetic series used by pytest live only under `tests/` and are
  labeled as fixtures
- Do not copy test fixtures into `data/raw/` and treat them as OKX data
