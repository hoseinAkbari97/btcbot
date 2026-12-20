# Stage 3AR — Independent Audit Decision

**Decision:** **PASS — READY FOR DEVELOPMENT/VALIDATION EVALUATION**

**Candidate:** `btcusdt_4h_trend_pullback_continuation_v1` version `1.0.0`  
**Frozen Stage 3AP preregistration SHA-256:** `a63a17f51c5ddd3c10c4380ba1fd61d13a2e03ba3a3358b5fdfc3922d995c484`  
**Stage 3AQ implementation commit:** `f99bff43bee7906aaae047034a1a2745553fd0a6`  
**Stage 3AQ documentation commit:** `f9527c0f3abb9b00283adde05c696c3c23b1c076`  
**Audit correction commits:** `8d91f2fede5ffd4f8cbcb343e901e3bc882bdaba`, `ed402ef0caf38aff981fa1af759eb1a71498a211`  
**Independent audit test commits:** `b17f259c6c425593b17c781c70e756d81a043366`, `fc5411fab792f340d7eaa1290f5717596a685907`  
**Audit date:** 2026-12-20

## 1. Basis for decision

The corrected Stage 3AQ implementation faithfully implements every frozen Stage 3AP
rule verified directly in code:

- SMA200 and strict positive 30-bar slope with exact completed-bar indexing;
- ATR20 simple true-range average and exact prior 30-bar high excluding current bar;
- exact 4% pullback and strict stabilization boundaries;
- conjunctive entry rules, one-bar signal expiry, next-open entry with adverse cost;
- fixed prior-high target, exact minimum target feasibility, fixed 2×ATR20 stop;
- intrabar stop from entry bar, gap-through open fills, stop equality, and absolute
  stop precedence including against pending close-based exits;
- target, trend-break, and 60-bar time exits on completed closes with next-open
  execution, plus final-bar-close liquidation;
- 1% signal-close planned risk, 50% exposure cap, fee-aware cash cap, quantity floor,
  minimum 10 USDT notional, effective risk reporting, and preserved gap risk;
- frozen 34/50/96 bp cost scenarios with 13 bp fee and 4/12/35 bp adverse components
  applied once per leg in the correct direction;
- exact ledger and accounting identities, intermediate cash transitions, zero final
  reconciliation residual, deterministic outputs, and safe rejection of malformed
  data;
- isolation from production registry, DEMO/LIVE, database/network/filesystem,
  Stage 3AL/3AM, and the rejected Donchian candidate.

All protected frozen Stage 3AP files and Stage 3AL/3AM artifacts are unchanged
relative to commit `c416811f3df92885bb4b979304edffcfa9aeeea2`. The original Stage 3AQ
implementation commit and documentation packet remain in Git history; audit
corrections are isolated and documented.

## 2. Verification summary

- 41 original Stage 3AQ tests passed.
- 23 independent Stage 3AR tests passed.
- 135 total Stage 3AQ/3AR + relevant Stage 3AJ/3AL/3AM tests passed with one worker.
- Ruff check passed; Ruff format check passed; mypy strict check on Stage 3AQ passed.
- No historical dataset, backtest, performance evaluation, quarantine, or untouched
  test period was accessed.

## 3. Corrections applied during audit

The original Stage 3AQ source was corrected in two isolated commits:

1. `8d91f2f` — corrected cost-component splitting/tracking, 4h UTC grid and
   close-time validation, unquantized planned risk formula, exact `size * E`
   minimum-notional check, and effective-risk numerator handling.
2. `ed402ef` — preserved exact zero optimistic impact by splitting adverse cost from
   frozen per-side rates on reference notional and allocating only non-negative
   rounding residuals.

These changes do not alter any frozen Stage 3AP parameter, cost scenario, period,
or rule; they align implementation mechanics with the frozen text and accounting
requirements. No correction changes the economic hypothesis or requires a Stage 3AP
specification amendment.

## 4. Outstanding non-blocking observations

1. The specification states prices are quantized to `0.000001 ROUND_HALF_UP`; the
   implementation applies that quantum to stop trigger as well as entry/exit fills.
   This interpretation is recorded in the traceability report for Stage 3AS.
2. Stage 3AS reporting must report gap-through-stop losses separately as required by
   the frozen spec. The ledger preserves the information via stop-loss
   `exit_reference_price < initial_stop_trigger`, realized net PnL, and realized R.
3. `docs/research/stage3aq/SHA256SUMS` remains the original Stage 3AQ packet for
   commit `f9527c0` (pre-correction source hash `1c1667...`). Current corrected
   hashes are recorded in `docs/research/stage3ar/independent_audit.json` and the
   Stage 3AR audit report.

## 5. Authorization boundary

This decision is **PASS — READY FOR DEVELOPMENT/VALIDATION EVALUATION** only. It does
**not** authorize historical evaluation. Stage 3AS requires separate explicit
authorization before any development or validation run. Quarantine and untouched
test periods remain prohibited. Production/DEMO registration and LIVE trading
remain unauthorized.
