# Day 0 — accept the skeleton

Do not look at CAGR for this gate. Engine checks only.
Locked config file: `config/v0.yaml` (not `settings.yaml`).
trade_count=141
overall=PASS

This file is the **re-acceptance** after Step 1 SIMPLIFY (extra
`trail_atr_mult: 0.25` disabled). First-pass skeleton (trail on) is
`day0_skeleton_trail025.md`.

## Checklist

### test_no_lookahead: PASS

pytest tests/test_no_lookahead_signals.py (and full suite) collected and passed. Mutating bars after T does not change signals at t<=T.

### entry_after_signal_bar: PASS

checked=141 prior_4h_bar=141 fill_is_slipped_open=141 mismatches=0 head=[]

### fees_slippage_funding_not_all_zero: PASS

fee_sum=3592.752761 slip_nonzero_fills=141 funding_sum=-52548.505272 funding_nonzero_trades=136. Slippage is not a trades.csv column; it is applied to fill prices. Funding: OKX public history ~3 months plus Binance vision gap-fill (config/v0.yaml data.funding_gapfill). Rates not invented.

### liquidation_count: PASS

liquidation=0 reason_counts={'stop': 115, 'filter_flip': 25, 'end_of_data': 1}

### design_validate_holdout_tables: PASS

metrics.csv splits=['combined', 'design', 'holdout', 'validate']; files=metrics.csv,trades.csv,equity_curve.csv,per_symbol_contribution.csv,assumptions.md

### assumptions_match_config_v0_yaml: PASS

Locked config file is config/v0.yaml (playbook said settings.yaml; that file does not exist). yaml daily_sma=200 breakout_lookback=20 atr_stop_mult=1.5 trail_atr_mult=0 reserve_pct=0.55 trend_budget_pct=0.3 taker_fee=0.0005 risk_per_symbol=0.007.

### universe_five_coins: PASS

trades symbols=['BNB/USDT:USDT', 'BTC/USDT:USDT', 'ETH/USDT:USDT', 'SOL/USDT:USDT', 'XRP/USDT:USDT']; locked=['BNB/USDT:USDT', 'BTC/USDT:USDT', 'ETH/USDT:USDT', 'SOL/USDT:USDT', 'XRP/USDT:USDT']

## Engine note

If any bullet is FAIL, fix the engine. Do not tune the strategy.

## Runtime

- trail_atr_mult=0
- funding_gapfill=binance_vision
- holdout_used_for_selection=false
