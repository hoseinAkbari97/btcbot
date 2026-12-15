# Stage 3AL — Spec-to-Code-to-Test Traceability

| Spec rule (v1.0.0 + v1.0.1) | Implementation | Test(s) |
|---|---|---|
| Candidate identity / frozen params unchanged (55/20/20/2/1%/50%/1/1bar) | `Config` defaults + `Config.validate()` in `backend/app/services/backtest/stage3al/btcusdt_4h_donchian_55_20.py` | `test_stage3aj_v101_amendment.py::test_original_v100_spec_preserved`, `test_v101_amendment_preserves_economics`; `test_stage3al_...::test_config_rejects_param_changes` |
| Original v1.0.0 spec preserved | `docs/research/stage3aj/stage3aj_preregistration.json` unchanged | `test_stage3aj_v101_amendment.py::test_original_v100_spec_preserved` |
| Amendment covers 6 clarifications, no economic change | `docs/research/stage3aj/STAGE3AJ_AMENDMENT_v1.0.1.md`, `stage3aj_preregistration_v1_0_1_amendment.json` | `test_stage3aj_v101_amendment.py` (all) |
| Closed/completed bars only; no incomplete bars | `load_candles()` rejects `is_closed==False` | loader integrity path (code) + dataset contract test |
| Dataset hash/fingerprint/integrity gate | `load_candles()` checks SHA-256, continuity, duplicates, OHLC, fingerprint | `test_dataset_hash_and_fingerprint_contract`, `test_loader_rejects_test_period_by_default`, `test_loader_accepts_only_when_explicit` |
| Test period untouched by default | `load_candles()` rejects TEST_START..TEST_END unless `allow_test_period=True`; `Config.allow_test_period` default false | `test_loader_rejects_test_period_by_default`, `test_loader_accepts_only_when_explicit` |
| Donchian upper/lower exclude current bar | `_upper()` / `_lower()` use `[index-lookback:index]` | `test_channels_exclude_current_bar` |
| Strict inequality (equal does not trigger) | `close > upper` / `close < lower` | `test_strict_inequality_no_trigger_on_equal` |
| ATR20 = simple mean TR over 20 completed bars | `_atr()` | `test_atr20_simple_mean` |
| Entry at next bar open (1 bar latency) | pending entry filled at `bar.open` via `apply_slippage` | `test_entry_fills_next_open_not_signal_close` |
| Stop fixed at entry_fill - 2*ATR(signal) | `stop_distance = cfg.stop_atr_multiple * atr` (signal); `stop_price = entry_fill - stop_distance` at fill | `test_stop_fixed_at_entry_fill_minus_2atr_signal` |
| Intrabar stop active on entry bar and later bars | stop check after pending entry fill in same bar loop | `test_stop_gap_through_fills_at_open`, `test_intrabar_stop_beats_channel_exit` |
| Gap-through stop fills at open (worse) | `raw_exit = bar.open if bar.open <= stop else stop` | `test_stop_gap_through_fills_at_open` |
| Stop precedence over channel exit | stop evaluated before new signals; exit on same bar sets `exited_this_bar` | `test_intrabar_stop_beats_channel_exit` |
| No same-bar re-entry after exit | `exited_this_bar` guard on entry signal block | `test_no_same_bar_reentry_after_exit` |
| End-of-data liquidation | final-bar liquidation at close | `test_end_of_data_liquidation` |
| Exposure cap binds; effective risk < 1% reported | sizing `min(raw, max_exposure, max_cash)`; risk fields in `Trade` | `test_exposure_cap_binds_and_effective_risk_reported` |
| Fee-aware sizing / no negative cash | `max_cash = cash/(1+fee_rate)`; notional+fee cash check | `test_fee_aware_sizing_never_exceeds_cash` |
| Cost decomposition additive; 96 bp RT conservative | `BacktestCosts` fee + spread/slippage adverse concession | `test_cost_mapping_matches_scenarios` |
| Determinism | pure function, no randomness/global state | `test_determinism_same_inputs_same_outputs` |
| No lookahead | only past/current bars used | `test_no_lookahead_mutating_future_does_not_change_past_decision` |
| Accounting reconciliation | `final_equity = cash` after netted fills; net includes both fees | `test_accounting_reconciliation` |
| No production registration / isolation | module under `stage3al/` only; no baselines/strategies registration | `test_not_registered_in_production_registries` |
