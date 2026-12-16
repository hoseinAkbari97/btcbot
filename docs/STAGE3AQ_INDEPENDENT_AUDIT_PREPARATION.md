# Stage 3AQ — Independent Audit Preparation

**Status:** READY FOR INDEPENDENT AUDIT  
**Date:** 2026-12-16  
**Candidate:** `btcusdt_4h_trend_pullback_continuation_v1` v1.0.0  
**Implementation commit:** `f99bff43bee7906aaae047034a1a2745553fd0a6`  
**Authorization:** Implementation review only. Historical evaluation remains unauthorized.

## 1. Auditor objective

Determine whether the isolated Stage 3AQ module faithfully implements the frozen Stage 3AP specification and whether the deterministic tests prove the required behavior without lookahead, hidden cost relaxation, production coupling, or historical-performance claims.

The audit must not run the strategy on the real dataset, inspect test-period outcomes, tune parameters, or treat passing synthetic tests as evidence of profitability.

## 2. Artifacts to review

| Artifact | Path |
|---|---|
| Frozen preregistration | `docs/research/stage3ap/preregistration.json` |
| Frozen strategy specification | `docs/STAGE3AP_SELECTED_STRATEGY_SPEC.md` |
| Frozen evaluation design | `docs/STAGE3AP_PREREGISTRATION.md` |
| Stage 3AP freeze hashes | `docs/research/stage3ap/SHA256SUMS` |
| Stage 3AQ implementation | `backend/app/services/backtest/stage3aq/btcusdt_4h_trend_pullback_continuation.py` |
| Stage 3AQ package exports | `backend/app/services/backtest/stage3aq/__init__.py` |
| Stage 3AQ tests | `backend/tests/test_stage3aq_trend_pullback_continuation.py` |
| Implementation report | `docs/STAGE3AQ_IMPLEMENTATION_REPORT.md` |
| Traceability matrix | `docs/STAGE3AQ_TRACEABILITY.md` |
| Machine-readable manifest | `docs/research/stage3aq/implementation_manifest.json` |

## 3. Frozen-hash verification

Expected preregistration SHA-256:

```
a63a17f51c5ddd3c10c4380ba1fd61d13a2e03ba3a3358b5fdfc3922d995c484
```

Command:

```bash
sha256sum docs/research/stage3ap/preregistration.json
```

Expected result: the hash above.

Also confirm that the frozen Stage 3AP files and Stage 3AL/3AM code are unchanged relative to the Stage 3AP decision commit:

```bash
git diff --stat c416811f3df92885bb4b979304edffcfa9aeeea2..HEAD -- \
  docs/research/stage3ap \
  docs/STAGE3AP_SELECTED_STRATEGY_SPEC.md \
  docs/STAGE3AP_PREREGISTRATION.md \
  backend/app/services/backtest/stage3al \
  backend/app/services/backtest/stage3am \
  backend/app/services/backtest/costs.py \
  backend/app/schemas/market_data.py
```

Expected result: empty output.

## 4. Reproduction commands

```bash
cd /home/hakbari/projects/btcbot

.venv/bin/python -m pytest \
  backend/tests/test_stage3aq_trend_pullback_continuation.py \
  backend/tests/test_stage3aj_preregistration.py \
  backend/tests/test_stage3aj_v101_amendment.py \
  backend/tests/test_stage3al_btcusdt_4h_donchian_55_20.py \
  backend/tests/test_stage3am_harness_audit.py \
  -o addopts='' -q

.venv/bin/ruff check \
  backend/app/services/backtest/stage3aq \
  backend/tests/test_stage3aq_trend_pullback_continuation.py

.venv/bin/ruff format --check \
  backend/app/services/backtest/stage3aq \
  backend/tests/test_stage3aq_trend_pullback_continuation.py

.venv/bin/mypy backend/app/services/backtest/stage3aq
```

Recorded results:

- 112 tests passed.
- Ruff check passed.
- Ruff format check: 3 files already formatted.
- mypy: no issues in 2 source files.

## 5. Audit checklist

### 5.1 Specification fidelity

- [ ] Strategy id, version, and preregistration hash match the frozen artifacts.
- [ ] SMA200 uses 200 completed closes, including the current bar.
- [ ] SMA200 slope uses a 30-bar lag with strict `>`.
- [ ] ATR20 is a simple mean of 20 true ranges.
- [ ] `prior_high_30` excludes the current bar.
- [ ] The first eligible signal index is 229.
- [ ] All five entry conditions are conjunctive.
- [ ] Entry price includes the adverse buy concession and is quantized with `ROUND_HALF_UP`.
- [ ] Target is the signal-time `prior_high_30`, not a post-entry recalculation.
- [ ] Minimum target move is inclusive at exactly `1.02 * E`.
- [ ] Stop trigger is fixed at `E - 2.0 * ATR20[t]`.
- [ ] Stop fill includes the adverse sell concession.
- [ ] Target, trend-break, and time exits fill at the next open.
- [ ] Stop priority is absolute, including on the entry bar and against a pending close-based exit.
- [ ] Gap-through stops fill at the gap open, not at the stop trigger.
- [ ] No same-bar re-entry and no overlapping position.
- [ ] End-of-data liquidation uses the final close with adverse sell cost and fee.

### 5.2 Sizing and accounting

- [ ] Planned risk is 1% of signal-close equity.
- [ ] Exposure cap is 50% of signal-close equity.
- [ ] Cash cap is fee-aware.
- [ ] Size is floored to `0.000001`.
- [ ] Minimum notional is 10 USDT.
- [ ] No leverage, borrowing, shorting, pyramiding, or averaging down.
- [ ] Every trade reports planned risk, initial risk, effective risk at entry, and the binding cap.
- [ ] Gap risk is visible through realized outcomes and is not assumed away.
- [ ] `final_equity = initial_equity + sum(net_trade_pnl)` with zero residual.

### 5.3 Cost model

- [ ] Optimistic round trip is exactly 34 bp.
- [ ] Base round trip is exactly 50 bp.
- [ ] Conservative round trip is exactly 96 bp.
- [ ] Fee is 13 bp per side.
- [ ] Half-spread, slippage, and impact are separately represented.
- [ ] Buy and sell concessions are applied once each, in the correct direction.
- [ ] Fees are charged once per leg.
- [ ] Ledger identities hold: `net = gross - total_cost` and `total_cost = fees + spread + slippage + impact`.

### 5.4 Data and lookahead

- [ ] Only closed candles are accepted.
- [ ] Non-BTCUSDT and non-4h inputs are rejected.
- [ ] Non-UTC timestamps are rejected.
- [ ] Invalid OHLC and non-finite values are rejected.
- [ ] Insufficient warm-up is rejected.
- [ ] Duplicate, out-of-order, and missing timestamps are rejected.
- [ ] Mutating future bars does not change a completed signal or an earlier trade.
- [ ] No intrabar high/low enters a signal decision.
- [ ] No test-period dataset is read by the module or the tests.

### 5.5 Isolation

- [ ] The strategy is absent from `default_registry`.
- [ ] No production strategy, DEMO configuration, or LIVE path is modified.
- [ ] No Stage 3AL/3AM frozen code is modified.
- [ ] No dataset, database, or volume is modified or deleted.
- [ ] No historical performance metric is reported.

## 6. Points the auditor should scrutinize

These are intentional design choices, not hidden assumptions.

1. **Time-exit accounting.** The frozen definition is `bars_held = current_bar_index - entry_bar_index`. A close at `bars_held = 60` schedules exit for the next open, so the ledger's `holding_bars` is 61 for a time exit. This follows the specification literally. The test asserts no time exit at 59 and an exit scheduled at 60.
2. **Gross PnL basis.** Gross PnL is measured between reference prices. Fees, spread, slippage, and impact are separate ledger fields. The net cash movement is authoritative, and impact absorbs the six-decimal residual so reconciliation is exact.
3. **No data loader.** The module has no filesystem or network access and therefore cannot read quarantined or test-period data. A future evaluation harness must enforce authorized periods independently.
4. **No production engine reuse.** The module implements the frozen rules directly instead of importing the production engine. This keeps the research contract isolated and auditable, but means the production engine is not proof of this implementation.
5. **Synthetic tests only.** Passing tests demonstrate specification mechanics, not profitability or out-of-sample validity.

## 7. Required audit conclusion

The auditor should record one of:

- **PASS — implementation faithful; ready for separate evaluation authorization.**
- **PASS WITH FINDINGS — implementation faithful subject to documented non-blocking corrections.**
- **FAIL — implementation does not match the frozen specification or has a safety/isolation violation.**

A PASS does not authorize historical evaluation. Evaluation requires a separate, explicit authorization step.
