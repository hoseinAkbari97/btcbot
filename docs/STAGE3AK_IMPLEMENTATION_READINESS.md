# Stage 3AK — Implementation Readiness (btcusdt_4h_donchian_55_20_trend_v1)

**Status:** CONDITIONAL — isolated implementation may proceed only under constraints below  
**Date:** 2026-12-15  
**Scope:** readiness decision only. No strategy implementation. No test-period performance evaluation. No DEMO/production changes.

## 1) Readiness decision

**READY FOR ISOLATED IMPLEMENTATION: YES, CONDITIONALLY.**  
**READY FOR TEST-PERIOD EVALUATION: NO.**  
**READY FOR LIVE/PROMOTION: NO.**

Conditions blocking implementation start:

1. Record a versioned clarification note (docs-only, no parameter changes) for the 6 ambiguities in `docs/STAGE3AK_INDEPENDENT_SPEC_REVIEW.md` §8.
2. Confirm implementation will be isolated (no production registry, no DEMO bot/config/order/position changes, no existing-strategy edits).
3. Confirm test period remains untouched until implementation hash is frozen and independent audit passes.

## 2) Exact scope of next implementation stage (Stage 3AL candidate)

Allowed:
- Add one new research-only strategy module/file for `btcusdt_4h_donchian_55_20_trend_v1` in an isolated path.
- Add one dedicated evaluation runner/script that loads the immutable 4h file by hash and enforces split boundaries.
- Reuse existing validated primitives (`BacktestEngine`, `BacktestCosts`, `apply_slippage`, `resolve_barriers`, `runner.dataset_fingerprint`) where behavior matches the frozen spec.
- Add unit tests for signals, stop/gap behavior, sizing, fee-aware cash, no-lookahead, and determinism.
- Add a spec-clarification doc if needed (versioned amendment; original 3AJ preserved).

Forbidden:
- No registration in production strategy lists / DEMO defaults.
- No edits to `donchian_breakout`, `ma_trend`, `mean_reversion`, or their configs/instances.
- No DEMO bot/position/order/portfolio mutation.
- No parameter tuning/search/ML/GA.
- No test-period performance run. Dev+val smoke runs allowed only after audit of implementation logic and with no rule changes.
- No LIVE, no leverage/futures/shorting.
- No dataset/volume deletion or Docker builds required.

## 3) Implementation contract (must be pinned in code/tests)

### Data contract
- File: `backend/data/datasets/BTCUSDT-4h-20210101-20260901.json`
- SHA-256: `35455c60128b536cfb44bdad0228655659aee0a916deda4f0a3eb30ccc24d0aa`
- Content fingerprint: `eceb7971a62d7101`
- 12,414 bars, 2021-01-01T00:00:00Z..2026-08-31T20:00:00Z, 4h contiguous, no dupes, no invalid OHLC.
- Hard-fail on any mismatch.

### Signal contract
- Entry: flat AND `close[t] > max(high[t-55..t-1])` AND `ATR20[t] > 0` at bar close; buy next open (t+1).
- Exit signal: long AND `close[t] < min(low[t-20..t-1])` at close; sell next open (t+1).
- Equal-to-channel is NOT a trigger.
- No lookahead: indicator windows exclude current bar for channels; ATR uses completed bars through t.
- No same-bar re-entry.

### Stop contract
- `stop_price = entry_fill - 2 * ATR20[signal_bar]` (fixed). Never moves.
- Active from entry bar onward.
- Intrabar evaluation each bar via existing barrier resolver semantics.
- Gap down through stop => fill at open (worse), not stop.
- Stop exit pays taker fee + adverse concession like any exit.
- No target.

### Precedence contract
- Stop is an intrabar protective order; channel exit is a next-open signal.
- If stop triggers on bar k, trade is closed at bar k stop/fill; no channel-exit order is submitted after close.
- End-of-data liquidation applies only to positions still open at final bar.

### Sizing contract
- `risk_amount = equity_at_signal_close * 0.01`
- `stop_distance = 2 * ATR20[signal_bar]` (must be > 0)
- `raw_notional = risk_amount * signal_close / stop_distance`
- `max_notional = min(0.50 * equity_at_signal_close, available_cash_minus_entry_fee_reserve)`
- `notional = min(raw_notional, max_notional)`
- `size = floor_to_lot(notional / entry_fill)`; skip if below min notional/lot.
- Report configured risk (1%), planned risk USD, realized risk USD at fill (`size*stop_distance`), realized risk fraction, cap-binding flag.
- Actual risk can be below 1% when exposure/cash/lot cap binds; it must never exceed configured limits except gap-through-stop loss (documented).

### Cost contract
- Scenarios fixed by 3AJ JSON: optimistic 17/34, base 25/50, conservative 48/96 bp per-side/RT BTCUSDT.
- Map to `BacktestCosts`: fee_rate = 13 bp; spread_rate+slippage_rate = half_spread+slippage+impact per side (25/side base => adverse 12 bp, 48/side conservative => adverse 35 bp) OR an explicit equivalent decomposition. The chosen mapping must be documented and tested.
- BTCIRT stress scenarios reported separately only.

## 4) Required tests before any evaluation run

Minimum automated tests (isolated):
1. Channel uses prior 55/20 bars only; current bar excluded.
2. Strict inequality (`>` / `<`); equality does not trigger.
3. ATR20 is simple mean of TR over 20 completed bars.
4. Entry fills at next open, not signal close.
5. Signal on final bar cannot enter.
6. Stop fixed at `entry_fill - 2*ATR(signal)`; not recalculated.
7. Gap-through stop fills at open below stop.
8. Intrabar stop beats later same-bar channel-exit-next-open.
9. No same-bar re-entry after exit.
10. End-of-data liquidation counted.
11. Exposure cap binds for small ATR; effective risk < 1% and reported.
12. Cash/fee-aware sizing never exceeds available cash.
13. Lot/min-notional rounding skips undersized trades.
14. No lookahead: mutating future bars does not change past decisions.
15. Determinism: same inputs => same trades/metrics.
16. Cost scenario mapping reproduces 34/50/96 bp RT.
17. Existing 3 strategies/registries unchanged.

## 5) Evaluation gates after implementation (still before test)

- Independent no-lookahead/accounting/fill/fee/stop audit passes.
- Dev+val run completes; rule unchanged; artifact records hashes/commit/config.
- Test period not read until audit sign-off.
- Single test read only; publish PASS/FAIL/INCONCLUSIVE per 3AJ gate.

## 6) Blockers

| Blocker | Severity | Resolution |
|---|---|---|
| Sizing/stop reference ambiguity (signal close vs entry fill) | medium | versioned clarification + tests |
| Effective-risk label (cap binds) | medium | versioned clarification + report field |
| Cost component overlap definition (spread/slippage/impact) | medium | explicit mapping in implementation contract |
| No Nobitex historical spread/depth data | high (external) | cannot fully resolve; keep conservative gate, document unknown |
| 4h not in DB loader path | medium | file-based loader in isolated runner |
| Venue min notional/lot/precision unknown | medium | verify before implementation; placeholder blocks live-like sizing |
| Small-sample power (~26 trades) | high (statistical) | cannot resolve by code; INCONCLUSIVE remains valid outcome |

No blocker requires parameter changes or test-period inspection.

## 7) Final readiness statement

Proceed to **isolated implementation + tests** only. Do **not** run or interpret the untouched test period until the implementation is audited and frozen. The 3AJ gate remains the decision authority; this review does not relax it.
