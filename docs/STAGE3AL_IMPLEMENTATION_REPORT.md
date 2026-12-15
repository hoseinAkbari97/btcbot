# Stage 3AL — Implementation Report

**Status:** COMPLETE (isolated research implementation + deterministic tests)  
**Date:** 2026-12-15  
**Stage:** 3AL (isolated implementation & deterministic testing)  
**Candidate:** `btcusdt_4h_donchian_55_20_trend_v1` (v1.0.0 spec + v1.0.1 clarification amendment)  

## Objective / scope

Implement the frozen Stage 3AJ candidate in an isolated research-only path, after recording the v1.0.1 clarification amendment. No profitability evaluation. No test-period performance inspection. No production/DEMO registration.

## What was done

1. **Phase 1 (separate commit):** Added v1.0.1 amendment + machine-readable amendment JSON + amendment tests. Original v1.0.0 JSON preserved unchanged.
2. **Phase 2:** Inspected existing backtest primitives (`BacktestEngine`, `BacktestCosts`/`apply_slippage`, `outcome_contract.resolve_barriers`, `runner.dataset_fingerprint`, `CandleData` schema). Selected an isolated research runner that reuses cost/slippage primitives and dataset fingerprint contract, but keeps candidate-specific signal/sizing/precedence logic explicit and testable.
3. **Phase 3:** Implemented isolated research module: `backend/app/services/backtest/stage3al/btcusdt_4h_donchian_55_20.py`.
4. **Phase 4:** Added deterministic synthetic unit tests: `backend/tests/test_stage3al_btcusdt_4h_donchian_55_20.py`.
5. **Phase 5:** Implemented dataset hash/fingerprint/integrity gate and test-period guard in loader. Did not compute test-period performance.
6. **Phase 6:** Independent self-audit against v1.0.1 spec (this report + `docs/STAGE3AL_INDEPENDENT_AUDIT.md`).

## Architecture (isolated)

- **New isolated module:** `backend/app/services/backtest/stage3al/btcusdt_4h_donchian_55_20.py`
  - Defines frozen config, dataset hash/fingerprint constants, candle loader with integrity+test-period guard, ATR/channel helpers, and deterministic `run_backtest()`.
  - Reuses `BacktestCosts` and `apply_slippage` from existing cost model.
  - Does **not** import/register with production baseline registries.
- **Not changed/registered:** `backend/app/services/backtest/baselines.py`, `backend/strategies/*` production strategies, DEMO bot configs/state.
- **Dataset loader:** reads JSON file, validates SHA-256, continuity, duplicates, OHLC, closed bars, fingerprint (for canonical dataset hash), and rejects test-period selection unless explicitly allowed.

## v1.0.1 clarifications implemented

- Effective risk reported as target/planned/actual/effective-at-entry/effective-after-costs estimate + cap binding; never reported as 1% when cap binds.
- Stop distance fixed as `2 * ATR20[signal_bar]`; stop price `entry_fill - stop_distance` fixed after entry.
- Intrabar stop evaluation on every open bar including entry bar; stop precedence over next-open channel exit.
- Additive cost decomposition mapped to `BacktestCosts` (`fee_rate` + `spread_rate+slippage_rate` adverse concession). 96 bp conservative RT preserved.
- Completed/closed bars only; channels exclude current bar.
- Fee-aware cash sizing; lot/min-notional checks; no negative cash; no leverage.

## Tests

Added:
- `backend/tests/test_stage3aj_v101_amendment.py` (4 tests)
- `backend/tests/test_stage3al_btcusdt_4h_donchian_55_20.py` (18 tests)

Covered: channel exclusion, strict inequalities, ATR20 SMA, next-open fill, fixed stop anchoring, gap-through stop open fill, stop precedence over channel exit, no same-bar reentry, end-of-data liquidation, exposure-cap binding/effective risk reporting, fee-aware sizing/cash, determinism, no-lookahead (future mutation), accounting reconciliation (`final_equity == initial + sum(net_pnl)`), cost mapping = 96 bp RT conservative, dataset hash/fingerprint contract, loader rejects test period by default, loader accepts only with explicit flag (synthetic guard test), config rejects param changes, not registered in production registries.

## Data integrity / test-period safety

- Canonical dataset: `backend/data/datasets/BTCUSDT-4h-20210101-20260901.json`
- Expected SHA-256: `35455c60128b536cfb44bdad0228655659aee0a916deda4f0a3eb30ccc24d0aa`
- Expected content fingerprint: `eceb7971a62d7101`
- Loader rejects hash/fingerprint mismatch (canonical hash case), continuity gaps, duplicates, invalid OHLC, incomplete bars.
- Loader rejects any selection touching `2024-07-01T00:00:00Z..2026-09-01T00:00:00Z` unless `allow_test_period=True`.
- **No test-period performance metrics were computed.** No candidate backtest was run on the untouched test interval.

## Known limitations (honest)

- Isolated runner is a research harness, not the production runtime/engine; it reuses cost primitives but not full engine internals. This is intentional to avoid production coupling, but requires independent evaluation-harness review before any historical evaluation run.
- Cost components are modeled as additive adverse concessions (per v1.0.1); real spread/slippage/impact overlap is unknown.
- Min notional/quantity step are unverified placeholders (configurable).
- No historical performance claim is made.
- The frozen implementation commit hash is recorded below after the implementation commit.

## Frozen implementation commit hash

`6df5c79` (Stage 3AL implementation commit; amendment commit `b082cb1`; precedence fix `8e78904`)
