# Stage 3AO — Independent Rejection Audit

**Stage:** 3AO — Independent rejection audit and research closure  
**Date:** 2026-12-16  
**Candidate:** `btcusdt_4h_donchian_55_20_trend_v1`  
**Stage 3AN decision under audit:** REJECT CANDIDATE  
**Audit script:** `backend/scripts/run_stage3ao_audit.py`  
**Machine-readable output:** `docs/research/stage3ao/rejection_audit.json`  
**Quarantine/untouched test evaluated:** NO

## 1. Objective

Independently verify that the Stage 3AN rejection is justified under the frozen
preregistration, reproduce published metrics from the trade ledgers, investigate
the `_risk_limits_ok` diagnostic defect, investigate the development/validation
divergence, and formally close the candidate's research cycle. The candidate was
not tuned, repaired, or re-evaluated on any forbidden period.

## 2. Repository and frozen-artifact verification

At Stage 3AO start: branch `main`, HEAD `0621f01`, clean working tree, in sync
with `origin/main` (`0 0` ahead/behind).

Stage 3AN commits verified present:

- `21f25fb64d47db72b7f615bf8993070409961e37`
- `f3ce09b874bada2e729a4639107018cc13070734`
- `0621f0191171116f9baf660b1e2e025eb019ae61`

Frozen artifact hashes (recomputed from actual files):

| Artifact | SHA-256 | Match |
|---|---|---|
| Stage 3AL candidate module | `b9d67969aeaf845d4d474a48cdf2702367e1f7bd229e21edd700a38e307109e6` | YES |
| Stage 3AM harness module | `237a329718837c275ddc307db4c37c13131f097cb9dd604d6eecde66d98f1276` | YES |
| Stage 3AM test module | `69fa0f32de90a18d08f0422da876f3c56354984591c14ed160ad9438c2a849b7` | YES |
| Stage 3AM harness config | `db1fab74f8db0fa2ebc626bd61a4ee50771ab57f5e875535cf4eef61402b410c` | YES |
| Stage 3AJ v1.0.0 preregistration JSON | `258a569d88411b5931931d046172cd548862b4887fc91cb3f2222fbef8c4c6cc` | YES |
| Stage 3AJ v1.0.1 amendment JSON | `0d345f1c6f57fda96f0270f81461565b0d8705f2751987fa7e2f4eddc056fced` | YES |
| Dataset | `35455c60128b536cfb44bdad0228655659aee0a916deda4f0a3eb30ccc24d0aa` | YES |

Dataset fingerprint: `eceb7971a62d7101`. Frozen commits present: candidate
`6df5c79`, `8e78904`; harness `56dcc3d`, `b832c1a`. No frozen artifact differs
from its documented hash. No frozen artifact was modified in Stage 3AO.

## 3. Independent reproduction method

`backend/scripts/run_stage3ao_audit.py` reads the published Stage 3AN JSON
artifacts and independently recomputes headline metrics directly from each trade
ledger and daily equity curve (not from the summary metric fields):

- sums of net PnL, gross before-cost PnL, fees, and adverse price concession;
- trade counts, wins/losses, win rate, average holding, average PnL per trade;
- expectancy in bp and R, plus independent calendar-quarter cluster bootstrap
  (10,000 resamples, seed `20240101`);
- independent stationary block bootstrap at 14/28/56 days (seed `20240101`);
- net return, CAGR, drawdown from the daily equity curve, Sharpe, Sortino,
  Calmar, exposure/utilization, annualized turnover;
- profit concentration, losing streak, half-year regimes, four-fold stability;
- independent long-only buy-and-hold from the authorized development/validation
  candles only;
- reconciliation of ledger totals to published equity/cost fields.

All periods used are the already-authorized development (2021-01-01 → 2023-01-01)
and validation (2023-01-01 → 2024-01-01) windows.

## 4. Reproduction results

Independent calculations matched the published Stage 3AN results:

| Period | Scenario | Net return (independent) | Diff vs published | Gross bp (indep / pub) | Net R (indep / pub) |
|---|---|---:|---:|---|---|
| Development | Optimistic | -6.561637% | -3e-9 | -37.3507 / -37.3507 | -0.200577 / -0.200577 |
| Development | Base | -7.463067% | 0 | -32.8263 / -32.8263 | -0.230920 / -0.230920 |
| Development | Conservative | -12.584556% | 0 | -49.7706 / -49.7706 | -0.384379 / -0.384379 |
| Validation | Optimistic | +27.399314% | 0 | +493.1016 / +493.1016 | +1.977088 / +1.977088 |
| Validation | Base | +26.538150% | 0 | +496.3955 / +496.3955 | +1.923140 / +1.923140 |
| Validation | Conservative | +24.096748% | -1e-9 | +505.8361 / +505.8361 | +1.768370 / +1.768370 |

Additional checks:

- **Trade counts:** 32/32/34 development and 13/13/13 validation — exact match.
- **Gross PnL:** ledger sums differ from published aggregate gross by at most
  `2e-6 USDT` due to per-trade six-decimal rounding; net PnL and final equity
  match exactly (development optimistic has a `3e-6 USDT` residual as documented
  in Stage 3AN).
- **Fees and adverse costs:** ledger sums match published fees and total adverse
  costs to 6-decimal rounding.
- **CAGR / max drawdown / Sharpe / Sortino / Calmar:** exact match from the
  independent equity-curve calculation (net return diff ≤ 3e-9).
- **Exposure/utilization/turnover/win rate/holding/average PnL:** exact match.
- **Concentration:** top-1 and top-3 gross-win shares reproduce (development
  39.41% / 71.37%; validation 41.88% / 79.36%).
- **Folds:** development 1/4 non-negative (FAIL); validation 3/4 non-negative
  with max share 61.07% (PASS).
- **Bootstrap CIs:** independent implementations reproduce published cluster and
  block intervals to displayed precision. Conservative validation block CI at
  14/28 days crosses zero, while the cluster CI low remains positive (+0.0483),
  reproducing the G10 disagreement.
- **Benchmarks:** independent full buy-and-hold final equities match exactly
  (development 569.087887; validation 2543.416833); candidate-vs-cash and
  candidate-vs-exposure-matched differences reproduce exactly
  (development -7.4631 pp / -4.8104 pp; validation +26.5381 pp / +3.2648 pp).
- **Cost monotonicity:** optimistic ≥ base ≥ conservative net return in both
  periods.

No unexplained discrepancy was found. The only numeric differences are bounded
six-decimal trade-leg rounding residuals on the order of 10⁻⁶ USDT.

## 5. Verification of the Stage 3AN rejection

Under the frozen Stage 3AJ/3AM gates:

- **Development FAILS** G3 (gross expectancy -32.83 bp vs ≥96 bp floor), G4
  (gross CI low -227.00 bp vs >50 bp), G5 (negative net expectancy and CI),
  G6 (negative net returns under all costs), G9 (underperforms cash and
  exposure-matched buy-and-hold), and G12 (1 of 4 folds positive).
- **Validation is INCONCLUSIVE** on G2 (13 trades < 15 floor) and on G10 at
  conservative cost (block/cluster disagreement), with very high top-3 gross-win
  concentration (79.36%). Its positive point estimates cannot satisfy PASS.
- Development and validation diverge in sign; robustness is absent.
- **G8 diagnostic:** the harness `risk_limits_ok=False` in validation is a
  diagnostic denominator issue, not a candidate execution breach (see
  `STAGE3AO_ACCOUNTING_AND_RISK_DIAGNOSTIC.md`). Correcting it would not change
  any hard economic gate.

Therefore the Stage 3AN **REJECT CANDIDATE** decision is independently confirmed.

## 6. Test-period isolation statement

The quarantine period (`2024-01-01` → `2024-07-01`) and untouched test period
(`2024-07-01T00:00:00Z` → `2026-09-01T00:00:00Z`) were **not loaded, inspected,
evaluated, or summarized** in Stage 3AO. The candidate was not run on either
period. No test-period performance metric or hypothesis test derived from it
exists. No test-period authorization is granted.

## 7. Final disposition

**RESEARCH CLOSED — CANDIDATE REJECTED**

The rejection is independently confirmed; the G8 issue is diagnostic only and
does not affect published results; no unresolved issue prevents closure; the
candidate should be permanently archived as rejected. No test-period
authorization is granted.
