# crypto-trend-lab v0.1

Research lab for a locked five-coin USDT-M universe. Not a live trading
system. Reports list computed numbers and modeling assumptions only.

Universe (locked): core BTC, ETH; satellite SOL, BNB, XRP. See `UNIVERSE.md`
and `PROJECT_SPEC.md`. Parameters live in `config/v0.yaml`.

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

## Fetch data

Downloads OKX USDT-margined perpetual OHLCV (1d, 4h) and funding history
via ccxt, then caches CSV under `data/raw/`. Public symbols stay
`BTC/USDT:USDT` etc. (OKX native ids are `BTC-USDT-SWAP`, …).

```bash
python -m crypto_trend_lab.fetch
```

If the network or exchange is unavailable the fetcher fails loudly and
does **not** write fabricated prices. See `data/README.md`. Unit tests use
tiny in-memory fixtures labeled as fake; they are not market data.

## Run v0.1

```bash
python scripts/run_v0.py
# or
python -m crypto_trend_lab
```

Writes `reports/v0/` (csv, png, `assumptions.md`). If cached klines are
missing, the pipeline still writes report files and records the skip in
`assumptions.md`. It will not invent prices.

Holdout metrics may be printed. Nothing is tuned on holdout.

## Tests

```bash
pytest
```

Tests include a look-ahead check: mutating candles after time T must not
change signals at t <= T.

## Walk-forward (segment 2)

Fixed locked v0.1 parameters. Train 24 months, test 6 months, step 6
months. No parameter grid. Holdout is not used to select anything.

```bash
python research/run_wf.py
```

Writes `reports/v0/wf/` (OOS table, concatenated OOS equity csv/png, WFE).

## Grid (segment 3)

Locked 9-cell market-wide grid: SMA ∈ {150, 200, 250} × lookback ∈
{15, 20, 30}. Evaluated on design+validate only. Does not select a
winner and does not use holdout.

```bash
python research/run_grid.py --no-fetch
```

Writes `reports/v0/grid/` (9-cell table, Sharpe heatmap, conclusion).
That grid is a historical artifact (run under `trail_atr_mult: 0.25`).
It does not select a winner.

## Acceptance playbook (`reports/v0/acceptance/`)

Day 0 engine gate → Step 1 validate-only (holdout covered) → Step 2
walk-forward → Step 3 grid map (no winner) → Step 4 holdout once →
Step 5 paper checklist (not executed here).

Locked config file is `config/v0.yaml` (the playbook's `settings.yaml`).
Numbers and assumptions only. No return promises.
