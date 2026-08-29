# Day 0 — accept the skeleton

Do not look at CAGR for this gate. Engine checks only.
Locked config file: `config/v0.yaml` (not `settings.yaml`).
trade_count=1288
overall=PASS

## Checklist

### test_no_lookahead: PASS

pytest tests/test_no_lookahead_signals.py (and full suite) collected and passed. Mutating bars after T does not change signals at t<=T.

### entry_after_signal_bar: PASS

checked=1288 prior_4h_bar=1288 fill_is_slipped_open=1288 mismatches=0 head=[]

### fees_slippage_funding_not_all_zero: PASS

fee_sum=8013.137787 slip_nonzero_fills=1288 funding_sum=-1586.381130 funding_nonzero_trades=1221. Slippage is not a trades.csv column; it is applied to fill prices. Funding: OKX public history ~3 months plus Binance vision gap-fill (config/v0.yaml data.funding_gapfill). Rates not invented.

### liquidation_count: PASS

liquidation=0 reason_counts={'trail': 1102, 'stop': 186}

### design_validate_holdout_tables: PASS

metrics.csv splits=['combined', 'design', 'holdout', 'validate']; files=metrics.csv,trades.csv,equity_curve.csv,per_symbol_contribution.csv,assumptions.md

### assumptions_match_config_v0_yaml: PASS

Locked config file is config/v0.yaml (playbook said settings.yaml; that file does not exist). yaml daily_sma=200 breakout_lookback=20 atr_stop_mult=1.5 trail_atr_mult=0.25 reserve_pct=0.55 trend_budget_pct=0.3 taker_fee=0.0005 risk_per_symbol=0.007.

### universe_five_coins: PASS

trades symbols=['BNB/USDT:USDT', 'BTC/USDT:USDT', 'ETH/USDT:USDT', 'SOL/USDT:USDT', 'XRP/USDT:USDT']; locked=['BNB/USDT:USDT', 'BTC/USDT:USDT', 'ETH/USDT:USDT', 'SOL/USDT:USDT', 'XRP/USDT:USDT']

## Engine note

If any bullet is FAIL, fix the engine. Do not tune the strategy.

## Runtime

- trail_atr_mult=0.25
- funding_gapfill=binance_vision
- holdout_used_for_selection=false
