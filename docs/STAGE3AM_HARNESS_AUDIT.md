# Stage 3AM — Evaluation Harness Audit

**Status:** FROZEN (research-only harness; no historical performance evaluation)  
**Date:** 2026-12-15  
**Stage:** 3AM — independent audit, harness design, validation, and freeze  
**Candidate:** `btcusdt_4h_donchian_55_20_trend_v1` (v1.0.0 spec + v1.0.1 amendment)  
**Machine-readable contract:** `docs/research/stage3al/stage3am_harness_config.json`

## 1. Objective and boundary

This stage independently audited the frozen Stage 3AL candidate and produced a
deterministic evaluation harness for future **development and validation**
evaluations only.

No candidate evaluation was run on development, validation, quarantine, or the
untouched test period. All execution in this stage used synthetic deterministic
4h candle fixtures. No production strategy list, DEMO bot, position, order,
portfolio, dataset, Docker volume, or existing strategy was modified.

## 2. Frozen artifacts

| Artifact | SHA-256 |
|---|---|
| Frozen candidate module (`backend/app/services/backtest/stage3al/btcusdt_4h_donchian_55_20.py`) | `b9d67969aeaf845d4d474a48cdf2702367e1f7bd229e21edd700a38e307109e6` |
| Stage 3AM harness (`backend/app/services/backtest/stage3al/harness.py`) | `237a329718837c275ddc307db4c37c13131f097cb9dd604d6eecde66d98f1276` |
| Stage 3AM synthetic tests (`backend/tests/test_stage3am_harness_audit.py`) | `69fa0f32de90a18d08f0422da876f3c56354984591c14ed160ad9438c2a849b7` |
| Machine-readable config | `db1fab74f8db0fa2ebc626bd61a4ee50771ab57f5e875535cf4eef61402b410c` |
| Dataset | `35455c60128b536cfb44bdad0228655659aee0a916deda4f0a3eb30ccc24d0aa` |

Stage 3AL implementation commits: `6df5c79`, `8e78904`.  
Starting repository HEAD for Stage 3AM: `cd70199`.

## 3. Audit scope

The audit covered:

- production isolation and DEMO/LIVE boundary;
- dataset hash, fingerprint, completeness, and split guards;
- no-lookahead and closed-bar signal eligibility;
- next-open fills, fixed ATR stop, gap handling, and stop precedence;
- fee-aware sizing, exposure cap, minimum-notional rejection, and no negative cash;
- cost decomposition and unchanged 34/50/96 bp round-trip scenarios;
- benchmark accounting for cash and long-only spot buy-and-hold;
- dependence-aware confidence intervals and G1–G14 gate representation;
- deterministic structured output and provenance metadata;
- runtime limits: one worker, 4 GB target, 6 GB hard limit, no Docker build.

## 4. Findings

| Area | Result | Evidence |
|---|---|---|
| Candidate unchanged and isolated | PASS | Frozen module hash recorded above; `STRATEGIES` and `backend.strategies` isolation test. |
| Dataset contract | PASS | SHA-256/fingerprint check; loader rejects gaps, duplicates, bad OHLC, and incomplete bars. |
| Development/validation guard | PASS | Only those two periods are authorized; exact split boundaries asserted on historical entry. |
| Quarantine guard | PASS | `quarantine_2024h1_stage3ah_test` is rejected before any data load. |
| Untouched test guard | PASS | No authorization path exists in harness v1.0.0; label, timestamp, and range checks all reject it. |
| No-lookahead | PASS | Channel windows exclude the signal bar; ATR uses completed bars; future-bar mutation test. |
| Execution semantics | PASS | Next-open entries, fixed stop, gap-through fills, stop precedence, no same-bar re-entry, end-of-data liquidation. |
| Cash and risk limits | PASS | Exposure cap, fee-aware cash cap, lot rounding, minimum-notional skip, effective-risk reporting, one-position check. |
| Cost scenarios | PASS | Optimistic/base/conservative round trips are exactly 34/50/96 bp; thresholds cannot be lowered by config. |
| Benchmarks | PASS | Cash, fully invested B&H, and exposure-matched B&H are long-only spot; gross/cost/equity identities tested. |
| Statistics | PASS | Daily-return stationary block bootstrap with 14/28/56-day sensitivity and quarterly episode-clustered trade bootstrap, both seeded `20240101`. |
| Gates | PASS at design level | G1–G14 fields are present; positive point estimate alone cannot pass; missing metrics and disagreement yield INCONCLUSIVE. |
| Determinism | PASS | Identical synthetic inputs produce identical output; forbidden-period checks are sorted and stable across hash seeds. |
| Runtime | PASS | Single worker and RAM ceilings are enforced in config validation; no Docker build or simulation was used. |

## 5. Issues found and resolved in Stage 3AM

1. **Config cluster mismatch.** The draft config said `entry_month`; the frozen
   Stage 3AJ statistical spec requires calendar-quarter episode clustering.
   The config was corrected to `calendar quarter of entry` and is tested.
2. **Nondeterministic guard ordering.** The draft iterated a frozenset of
   forbidden periods. A combined test run with a different Python hash seed
   produced a different rejection reason. The harness now iterates sorted
   forbidden periods, and the suite passes under multiple `PYTHONHASHSEED` values.
3. **Gross convention clarification.** The frozen Stage 3AL `gross_pnl` field is
   derived from already-adverse fills, while the Stage 3AJ definition requires
   gross before fees, spread, slippage, and impact. The frozen implementation
   was **not modified**. The harness reconstructs preregistered before-cost
   gross and modeled total cost from raw bar prices, the frozen trade record,
   and the selected cost scenario. This is a stricter, explicit accounting layer
   and cannot inflate a gate result. No blocking execution defect was found in
   the frozen Stage 3AL rules.
4. **Rounding tolerance.** The frozen candidate quantizes trade legs to six
   decimals. Synthetic accounting tests use a bounded `1e-6` tolerance rather
   than treating quantization as a rule violation.

## 6. Residual limitations

- Nobitex historical spread, depth, and actual fee tier remain unmeasured; the
  frozen scenarios are explicit estimates, not measured live fills.
- Minimum notional and quantity step remain unverified placeholders.
- A validation slice starts its own indicator warm-up inside the slice; no
  cross-period state is carried into validation by the harness.
- G14 can only be fully closed after an authorized real-data run reproduces the
  identities on the run artifact; Stage 3AM reproduced them synthetically.
- The untouched test period remains protected and has no versioned release
  mechanism in this harness.
- No result in this stage is evidence of profitability or readiness for LIVE.

## 7. Verdict

**READY FOR DEVELOPMENT/VALIDATION EVALUATION ONLY.**

Not ready for one-time untouched test evaluation. Not ready for LIVE, DEMO,
futures, leverage, or shorting.
