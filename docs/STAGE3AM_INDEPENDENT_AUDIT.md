# Stage 3AM — Independent Harness Audit

**Status:** COMPLETE  
**Date:** 2026-12-15  
**Scope:** Frozen Stage 3AL candidate, Stage 3AM harness, synthetic tests, machine config, and four required deliverables.  
**Historical evaluation performed:** NO

## 1. Method

The audit was independent of the Stage 3AL implementation work:

1. Read the v1.0.0 cost/preregistration spec, v1.0.1 amendment, Stage 3AK
   readiness decision, and Stage 3AL implementation/report/audit/traceability.
2. Inspected the frozen candidate module without editing it.
3. Reviewed the new harness line by line for guard ordering, split boundaries,
   lookahead, cost mapping, accounting, statistics, benchmarks, provenance, and
   decision semantics.
4. Ran deterministic synthetic tests only. Real candles were used solely for
   hash/fingerprint and split-boundary checks; no candidate performance was
   computed on them.
5. Ran the frozen Stage 3AJ/3AL regression suites to confirm no change to prior
   artifacts.
6. Verified production isolation by import/registration inspection and test.
7. Frozen source hashes and the machine-readable config.

## 2. Verification commands

```bash
python -m ruff check \
  backend/app/services/backtest/stage3al/harness.py \
  backend/tests/test_stage3am_harness_audit.py

python -m pytest \
  backend/tests/test_stage3aj_v101_amendment.py \
  backend/tests/test_stage3al_btcusdt_4h_donchian_55_20.py \
  backend/tests/test_stage3am_harness_audit.py -q
```

Result: lint clean; 65 tests passed. The Stage 3AM suite also passed under
`PYTHONHASHSEED=1` and `PYTHONHASHSEED=999`.

## 3. Evidence

| Check | Result | Evidence |
|---|---|---|
| Starting state clean at `cd70199` | PASS | Git status/log at stage start. |
| Stage 3AL candidate hash unchanged | PASS | `b9d67969aeaf845d4d474a48cdf2702367e1f7bd229e21edd700a38e307109e6`. |
| No production registration | PASS | Test asserts absence from `STRATEGIES` and `backend.strategies`. |
| Dataset pinned | PASS | SHA-256 and fingerprint recorded and enforced. |
| Split guards | PASS | Dev/val authorized; quarantine/test refused before data load. |
| No test authorization path | PASS | `test_period_access_implemented: false`; no caller flag in harness API. |
| Closed-bar/no-lookahead | PASS | Synthetic future mutation and channel/ATR tests. |
| Fill and stop semantics | PASS | Next-open, fixed ATR stop, gap-through, precedence, same-bar guard, EOD liquidation. |
| Sizing/accounting | PASS | Exposure cap, fee-aware cash, min-notional skip, rounding tolerance, reconciliation. |
| Cost mapping | PASS | 34/50/96 bp round trip; no threshold can be relaxed through config. |
| Benchmarks | PASS | Cash and two long-only B&H variants with gross/cost identity. |
| Statistics | PASS | Daily block bootstrap (14/28/56) and quarterly clustered trade bootstrap, seeded and deterministic. |
| G1–G14 representation | PASS | All gate fields present; missing or small sample cannot pass. |
| Runtime envelope | PASS | One worker, 4 GB/6 GB limits, no Docker build. |
| No real performance output | PASS | All `evaluate_candles()` executions used synthetic fixtures. |

## 4. Genuine-defect assessment

No blocking defect was found in the frozen Stage 3AL execution rules. The
candidate's signals, stop anchoring, precedence, sizing, cost mapping, and
dataset guard match the v1.0.0/v1.0.1 contract and remain unchanged.

Three Stage 3AM-level issues were found and resolved without touching the
frozen implementation:

1. The draft machine config used `entry_month` clustering instead of the
   preregistered calendar-quarter cluster. It was corrected and covered by a
   test.
2. Forbidden-period checks used frozenset iteration order, producing unstable
   rejection reasons across hash seeds. Checks now iterate sorted names and the
   suite passes across hash seeds.
3. The frozen candidate's reported `gross_pnl` is based on adverse-adjusted
   fills, which is stricter than the preregistered before-cost gross definition.
   The harness reconstructs before-cost gross and modeled total cost explicitly
   from raw prices, fills, and the frozen trade record. The frozen module was
   not modified. No pass can be created by this convention; it makes the
   accounting more explicit and testable.

The six-decimal per-leg quantization in the frozen candidate was treated as a
bounded rounding convention (`1e-6`) rather than a rule defect.

## 5. Residual risks

- Real venue spread/depth and historical fee tier remain unmeasured.
- Minimum notional and lot-step remain unverified placeholders.
- Statistical power is low for small effects; `INCONCLUSIVE` remains a valid
  and expected outcome.
- G14 is only synthetically reproduced in this stage; an authorized dev/val
  run must reproduce the identities on its own artifact.
- The untouched period has no authorization mechanism in this version.

## 6. Decision

The harness is independently judged complete, deterministic, isolated, and
policy-safe for the next authorized phase.

**READY FOR DEVELOPMENT/VALIDATION EVALUATION ONLY.**

This audit does **not** authorize quarantine evaluation, untouched test
evaluation, parameter tuning, promotion, DEMO changes, or LIVE trading.
