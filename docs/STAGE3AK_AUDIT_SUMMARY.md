# Stage 3AK — Audit Summary (Independent Spec Review & Implementation Readiness)

**Status:** COMPLETE (spec-review/readiness only)  
**Date:** 2026-12-15  
**Branch:** `main`  
**Candidate:** `btcusdt_4h_donchian_55_20_trend_v1` (Stage 3AJ frozen preregistration; unchanged)

## Scope performed

- Read Stage 3AJ docs/JSON and Stage 3AI audit.
- Independently reviewed economic hypothesis, cost hurdle, spec ambiguity, sizing/stop consistency, statistical power/acceptance criteria, data integrity, and implementation architecture.
- Verified dataset integrity against the immutable 4h file (SHA-256, content fingerprint, bar count, timestamps, 4h continuity, duplicates, OHLC validity, split counts).
- Did **not** implement the strategy, did **not** run test-period performance evaluation, did **not** inspect test-period returns for decisions, did **not** modify frozen prereg parameters, did **not** touch DEMO/prod state.

## Per-area decisions (PASS / FAIL / INCONCLUSIVE)

| Review area | Decision | Rationale (short) |
|---|---|---|
| 1. Economic hypothesis | **PASS (plausible, weakly supported)** | 55-bar 4h breakout is a coherent time-series momentum mechanism and addresses 3AI turnover/cost failure; but no project-specific evidence, vulnerable to whipsaws/bear regimes. Not a reject reason. |
| 2. Cost model / hurdle | **PASS WITH CONDITIONS** | Arithmetic verified (13+15+15+5=48 bp/side; 96 bp RT). BTCUSDT taker fee documented (current schedule). Spread/slippage/impact are estimated/unknown; overlap definition must be explicit. 96 bp conservative floor is defensible; do not lower. |
| 3. Spec ambiguity | **PASS WITH CONDITIONS** | Entry/exit/channel/ATR mostly unambiguous. Must clarify stop-vs-channel precedence, stop/sizing reference-price anchoring, closed-bar requirement, and cost-component overlap mapping before coding. |
| 4. Position sizing & stop logic | **PASS WITH CONDITIONS** | Math coherent. Effective risk falls below 1% when 50% exposure/cash cap binds (same class of issue as 3AH label). Fee-aware cash, lot/precision, planned-vs-realized risk reporting required. |
| 5. Statistical power & acceptance criteria | **PASS WITH CONDITIONS** | Criteria conservative and directionally coherent; 26-trade test has power only for large effects (~0.5-0.75R). 15-trade minimum is a floor, not adequacy. INCONCLUSIVE must remain first-class. |
| 6. Data integrity & reproducibility | **PASS** | SHA-256/fingerprint/counts/timestamps/splits/continuity/dupes/OHLC all verified exactly. 2024-07-01..2026-09-01 test is untouched by 3AH/3AI. |
| 7. Implementation architecture | **PASS WITH CONDITIONS** | Existing engine/cost/outcome primitives fit if reused carefully. Implementation must be isolated; no production registration; no DEMO/prod/strategy mutations. |

**Overall:** **CONDITIONAL PASS** for isolated implementation stage. **NO-GO** for test-period evaluation until implementation + independent audit pass.

## Verified facts

- Dataset `backend/data/datasets/BTCUSDT-4h-20210101-20260901.json` SHA-256 = `35455c60128b536cfb44bdad0228655659aee0a916deda4f0a3eb30ccc24d0aa` (matches manifest/spec).
- Content fingerprint = `eceb7971a62d7101` (matches runner formula/spec).
- 12,414 bars, 2021-01-01T00:00:00Z..2026-08-31T20:00:00Z, 14,400s deltas, 0 gaps, 0 duplicates, 0 invalid OHLC, all UTC.
- Splits verified: dev 4380 (..2023-01-01), val 2190 (..2024-01-01), quarantine 1092 (..2024-07-01), test 4752 (..2026-09-01).
- Conservative cost arithmetic verified: 48 bp/side = 96 bp RT; base 50 bp; optimistic 34 bp.
- Sizing arithmetic verified: median ATR case gives ~0.9975% actual risk; small-ATR cap-binding case gives ~0.499% (exposure cap binds) — effective risk can be below 1%.

## Assumptions / unknowns

- Nobitex BTCUSDT half-spread/slippage/impact are unmeasured (estimated).
- Fee schedule is current-documented (2026-11-14 snapshot reference in prior audit), not historical 2021-2026 verified; account tier unknown.
- Spread/slippage/impact may overlap in practice; model treats them as additive conservative concessions.
- 8–15 RT/year and 2–8 week holding are planning assumptions, not measured.
- 26-trade test gives limited power for small edges; bootstrap block length is conventional.
- Venue min-notional/lot/quantity precision not verified.

## Recommendations (no parameter changes)

1. Add a versioned docs-only clarification (v1.0.1-spec-clarification note, original 3AJ unchanged) covering: effective-risk label, sizing/stop reference anchoring, stop-vs-channel precedence, cost overlap mapping, closed-bar requirement, fee-aware sizing.
2. Implement only in isolated research path; no production/DEMO registration.
3. Add required unit tests (channels, strict inequalities, ATR SMA, next-open fills, stop fixed/gap/precedence, no reentry, no lookahead, cap binding, fee-aware cash, lot rounding, determinism, cost mapping, existing strategies unchanged).
4. Freeze implementation hash; independent audit before any dev+val/test run.
5. Run test once; classify PASS/FAIL/INCONCLUSIVE strictly by 3AJ gate.

## Phase 7 direct decisions

1. **Is the economic hypothesis defensible?** Defensible as a plausible, low-turnover momentum mechanism; not empirically supported in this project.
2. **Is the cost model adequate?** Adequate as a conservative gate (arithmetic correct, fee documented, unknowns explicit); non-fee components need explicit overlap definition and remain unmeasured.
3. **Is the strategy specification unambiguous?** Mostly, but not fully. Clarifications required for precedence/sizing anchoring/effective-risk/cost mapping before implementation.
4. **Is the position-sizing and stop logic internally consistent?** Arithmetically consistent but label-incomplete: effective risk is <=1% and drops when cap binds; this must be explicit.
5. **Are the statistical acceptance criteria realistic?** Realistic as conservative false-positive controls; not realistic for detecting small edges with ~26 trades. INCONCLUSIVE is the expected outcome for modest effects.
6. **Is the untouched test period sufficiently informative?** Sufficient for a large edge; insufficient for a small edge. It is the only untouched period available and must be used once.
7. **Is implementation justified now?** **Yes, conditionally** — isolated implementation + tests only, after versioned clarifications. **No** for test evaluation/promotion.

## Artifacts

- `docs/STAGE3AK_INDEPENDENT_SPEC_REVIEW.md`
- `docs/STAGE3AK_IMPLEMENTATION_READINESS.md`
- `docs/STAGE3AK_AUDIT_SUMMARY.md`
- `backend/tests/test_stage3ak_spec_review.py` (spec-validation checks)
