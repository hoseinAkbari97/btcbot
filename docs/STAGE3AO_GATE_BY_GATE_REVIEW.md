# Stage 3AO — Gate-by-Gate Rejection Review

**Stage:** 3AO  
**Candidate:** `btcusdt_4h_donchian_55_20_trend_v1`  
**Authority:** Stage 3AJ v1.0.0 preregistration + v1.0.1 clarification
amendment + Stage 3AM frozen evaluation protocol (no new criteria added)  
**Reviewed decision:** Stage 3AN REJECT CANDIDATE  
**Independent confirmation:** CONFIRMED

## 1. Decision table

| Gate | Exact frozen requirement | Development result | Validation result | Decision (dev / val) | Evidence |
|---|---|---|---|---|---|
| G1 | Data/no-lookahead audit: guards, integrity, no future bars | Pass | Pass | PASS / PASS | Frozen hashes match; forbidden periods rejected before load; closed-bar/future-mutation tests pass |
| G2 | ≥15 round trips in period AND ≥25 dev+val round trips | 32 | 13 | PASS / **INCONCLUSIVE** | Combined dev+val = 45 (and 47 conservative) ≥ 25, but validation 13 < 15 floor; low sample cannot pass |
| G3 | Gross expectancy point estimate ≥ 96 bp/round trip | **-32.83 bp** (base; -37.35 opt, -49.77 cons) | +496.40 bp base (+493.10 opt, +505.84 cons) | **FAIL** / PASS (point) | Development signal has negative gross edge before costs; validation point estimate meets floor but not sufficient |
| G4 | Gross expectancy lower 95% CI > 50 bp | **-227.00 bp** base CI low (-232.47 opt, -238.52 cons) | +86.39 bp base CI low (+83.26 opt, +95.36 cons) | **FAIL** / PASS (point) | Development CI entirely inconsistent with positive edge; validation CI wide due to 13 trades/4 clusters |
| G5 | Net expectancy > 0 and lower 95% CI > 0 at base cost | **-0.2309 R**, CI low -0.6429 | +1.9231 R, CI low +0.2162 | **FAIL** / PASS (point) | Development negative net expectancy; validation positive point but just 13 trades |
| G6 | Net return > 0 at base AND conservative cost | **-7.46% base, -12.58% conservative** (-6.56% optimistic) | +26.54% base, +24.10% conservative (+27.40% optimistic) | **FAIL** / PASS (point) | Development loses money under every frozen cost scenario |
| G7 | Max drawdown ≤ 40% | 10.25% base | 5.46% base | PASS / PASS | Drawdown not the failure mode |
| G8 | Exposure ≤ 50%, risk/trade ≤ 1%, 1 position, long-only, no leverage | PASS: max exposure 49.999% of signal equity; max risk 0.9996%; harness `risk_limits_ok=True` | PASS on ledger: max exposure 49.9998% of signal equity; max risk 0.9988%; harness `risk_limits_ok=False` due to fixed-initial-equity denominator | PASS / PASS (ledger); harness flag OPEN | Diagnostic defect only in `_risk_limits_ok`; no execution/accounting breach; see accounting diagnostic doc |
| G9 | Beat cash (0%) AND exposure-matched buy-and-hold, net of costs | **FAIL**: -7.46% vs cash 0% and matched B&H -2.65% | PASS base: +26.54% vs cash 0% and matched B&H +23.27% (full B&H +154.34%, -127.80 pp gap) | **FAIL** / PASS (point, base) | Development underperforms even the exposure-matched benchmark; validation advantage over matched B&H is narrow (+3.26 pp) |
| G10 | Block bootstrap and episode-clustered bootstrap agree on sign and significance | PASS: block mean -9.76e-5 (28d CI [-3.24e-4, +1.55e-4]); cluster net R mean -0.2309 (CI [-0.6429, +0.2140]) — both negative/non-significant | Base/optimistic PASS (both positive/significant); **conservative INCONCLUSIVE**: block 28d CI low -2.82e-5 crosses zero while cluster CI low +0.0483 | PASS / INCONCLUSIVE (conservative) | Dependence-aware methods must agree; validation fails that agreement at conservative cost |
| G11 | No single trade > 50% of gross winning $; report top-3 and ex-top-3 | PASS: 39.41%; top-3 71.37%, ex-top-3 28.63% | PASS: 41.88%; top-3 79.36%, ex-top-3 20.64% | PASS / PASS (high concentration reported) | Threshold is top-1 ≤50%; top-3 concentration is nevertheless high in both periods, especially validation |
| G12 | ≥2 of 4 folds non-negative; no fold > 75% of total net P&L | **FAIL**: folds [-70.73, +37.36, -5.54, -35.73], 1/4 non-negative | PASS: folds [+162.07, -7.36, +19.17, +91.50], 3/4 non-negative, max share 61.07% | **FAIL** / PASS (point) | Development profit stability fails; validation stability passes on one year but sample is small |
| G13 | Net return non-increasing optimistic → base → conservative | PASS: -6.56% ≥ -7.46% ≥ -12.58% | PASS: +27.40% ≥ +26.54% ≥ +24.10% | PASS / PASS | No cost inversion; cost application consistent |
| G14 | Independent audit reproduces accounting/fill/fee/metric identities | PASS with documented 3e-6 rounding residual | PASS; G8 harness-check open finding (not accounting) | PASS / PASS (open G8 diagnostic) | Ledger sums, fills, fees, costs, returns, CIs, benchmarks reproduced |

## 2. Applied logic

Frozen decision semantics: PASS requires every gate; insufficient trades or
block/cluster disagreement yields INCONCLUSIVE; any hard economic failure is
FAIL. No criterion was lowered, added, or reinterpreted after seeing results.

- **Development = FAIL** (G3, G4, G5, G6, G9, G12).
- **Validation = INCONCLUSIVE** (G2 trade-count floor; G10 at conservative cost),
  with strong concentration caveat.
- **Combined/robustness criterion:** preregistration requires robustness across
  periods; development and validation have opposite signs, so the candidate
  cannot be promoted.

## 3. Explicit non-reinterpretations

- A negative development result is not treated as "noise to be rescued" by
  validation.
- Validation's positive point estimate is not treated as a pass while trade
  count (13 < 15) and cluster count (4 quarters) are insufficient.
- The G8 diagnostic defect is not used to excuse or overturn any gate; fixing
  the diagnostic leaves development's independent FAILs unchanged.
- Exposure-matched buy-and-hold is compared on both absolute and risk/exposure
  terms; lower drawdown alone is not counted as outperformance.
- No new acceptance criterion was invented.

## 4. Conclusion

The frozen gates correctly produce **REJECT CANDIDATE**. Stage 3AN applied them
correctly. Stage 3AO independently confirms the rejection.
