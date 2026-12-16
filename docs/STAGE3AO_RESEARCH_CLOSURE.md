# Stage 3AO — Research Closure

**Stage:** 3AO — Independent rejection audit and research closure  
**Date:** 2026-12-16  
**Candidate:** `btcusdt_4h_donchian_55_20_trend_v1`  
**Status:** **RESEARCH CLOSED — CANDIDATE REJECTED**  
**Test-period authorization:** NOT GRANTED

## 1. Closure determination

1. **Is the Stage 3AN rejection independently confirmed?**
   **YES.** Independent recomputation from the Stage 3AN trade ledgers and
   equity curves reproduces trade counts, gross/net PnL, returns, CAGR,
   drawdown, expectancy, R-multiples, exposure, turnover, benchmark comparisons,
   bootstrap/cluster confidence intervals, concentration, folds, and cost
   monotonicity. Development FAILs G3, G4, G5, G6, G9, and G12 under the frozen
   criteria; validation is INCONCLUSIVE under G2 (13 trades < 15) and G10 at
   conservative cost, with 79.36% top-3 gross-win concentration. The rejection
   is correctly applied.

2. **Did the risk diagnostic defect affect the results?**
   **NO.** `_risk_limits_ok` in the frozen Stage 3AM harness compares notional to
   50% of fixed initial equity instead of 50% of equity at signal close. The
   candidate's ledger complies with the frozen v1.0.1 sizing: maximum exposure
   was 49.999973% of signal equity and maximum effective risk at entry was
   0.9996% across all period/scenario ledgers. The defect affects only the
   diagnostic gate boolean in validation; execution, accounting, performance
   metrics, and all other gate outcomes are unaffected. Fixing it would not
   change the rejection. The proposed correction is documented separately and
   was **not** applied to frozen artifacts.

3. **Does any unresolved issue prevent reliable research closure?**
   **NO.** The only open technical item is the documented harness diagnostic
   correction for a future version, which cannot alter the rejection. The
   candidate's development failure is decisive and the validation evidence is
   insufficient and concentrated.

4. **Should the candidate be permanently archived as rejected?**
   **YES.** The candidate should be permanently archived as rejected. It should
   not be registered in production, promoted to DEMO/LIVE, tuned, re-evaluated,
   or given test-period access.

## 2. Frozen artifacts verified unchanged

All documented hashes matched exactly (candidate `b9d67969…109e6`, harness
`237a3297…1276`, harness tests `69fa0f32…49b7`, config `db1fab74…410c`,
spec v1.0.0 `258a569d…c6cc`, amendment v1.0.1 `0d345f1c…fced`, dataset
`35455c60…d0aa`, fingerprint `eceb7971a62d7101`). Stage 3AL/3AM/3AN artifacts
were not modified in Stage 3AO.

## 3. Untouched test preservation

The quarantine period (`2024-01-01` → `2024-07-01`) and untouched test period
(`2024-07-01T00:00:00Z` → `2026-09-01T00:00:00Z`) were **not loaded,
inspected, evaluated, or summarized**. No candidate performance was computed on
them. No test-period authorization is granted, and no use of the untouched test
to rescue this rejected candidate is justified.

## 4. Deliverables

- `docs/STAGE3AO_INDEPENDENT_REJECTION_AUDIT.md`
- `docs/STAGE3AO_GATE_BY_GATE_REVIEW.md`
- `docs/STAGE3AO_ACCOUNTING_AND_RISK_DIAGNOSTIC.md`
- `docs/STAGE3AO_RESEARCH_RETROSPECTIVE.md`
- `docs/STAGE3AO_RESEARCH_CLOSURE.md`
- `docs/research/stage3ao/rejection_audit.json`
- Audit script: `backend/scripts/run_stage3ao_audit.py`

## 5. Final disposition

**RESEARCH CLOSED — CANDIDATE REJECTED**

The candidate's research cycle is formally closed. No strategy-development or
new-candidate research was started in this stage. Wait for further instructions
before beginning research on a new strategy; any new candidate requires its own
preregistration and independent evaluation protocol.
