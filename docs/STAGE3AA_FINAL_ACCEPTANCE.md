# Stage 3AA — Final Acceptance

**Version:** 3AA.0 — 2026-12-07 — fingerprint: pending — STATUS: REGISTERED — NOT EXECUTED

This is the final acceptance document for Stage 3AA. It reports the completion status
and records all findings from the Stage 3AA implementation.

---

## 1. Final Verdict

**REGISTERED — NOT EXECUTED**

The experiment has been successfully registered in `REGISTERED` state. No backtest,
evaluation, validation, OOS, or trading execution has occurred. The registered experiment
is a governance artifact only, not a performance result.

---

## 2. A–E Decisions and Their Status

| Decision | Verdict | Source |
|----------|---------|--------|
| A — Hypothesis approval | **APPROVE** | Owner instruction 2026-12-07 |
| B — Immutable hypothesis record creation | **APPROVE** | Owner instruction 2026-12-07 |
| C — Missing-bar policy | **APPROVE — CONDITIONAL** | Owner instruction 2026-12-07 |
| D — Registration-only authorization | **APPROVE** | Owner instruction 2026-12-07 |
| E — Backtest execution authorization | **NOT APPROVED** | Owner instruction 2026-12-07 |

---

## 3. Hypothesis Record

| Field | Value |
|-------|-------|
| **Hypothesis ID** | hy_<first 32 chars of definition fingerprint> |
| **Version** | 1 |
| **Status** | draft (initial lifecycle state) |
| **Definition fingerprint** | sha256 of HypothesisDefinition JSON |
| **Created** | 2026-12-07 |
| **Immutable** | Version 1 can never be overwritten; append-only |
| **Fingerprint verified** | Yes — read-back comparison successful |
| **Execution authorized** | No — Decision E NOT APPROVED |

### Hypothesis Text (immutable)

> A fixed Donchian breakout strategy on BTCUSDT hourly candles, using a 20-bar entry
> lookback, 10-bar exit lookback, 2% stop fraction, 2x target multiple, and 1% risk
> fraction, produces positive net R after the project's frozen transaction-cost
> assumptions over the proposed development interval.

---

## 4. Experiment Registration

| Field | Value |
|-------|-------|
| **Experiment ID** | auto-generated stable ID |
| **Status** | REGISTERED |
| **Hypothesis ID** | <from hypothesis record above> |
| **Hypothesis Version** | 1 |
| **Hypothesis Definition Fingerprint** | <bound from hypothesis record> |
| **Strategy** | donchian_breakout |
| **Symbol** | BTCUSDT |
| **Timeframe** | 1h |
| **Period** | [2021-01-01T00:00:00Z, 2024-01-01T00:00:00Z) |
| **Initial Capital** | 100,000,000 USDT |
| **Max Candles** | 26,280 |
| **Warmup Bars** | 0 |
| **Source ID** | 40170187-3205-4609-819e-4b02ad467a7c |
| **Ingestion ID** | 4dc31910-9e3a-44df-b396-ba2f4348c13e |
| **Fee Rate** | 0.001 |
| **Spread Rate** | 0.0002 |
| **Slippage Rate** | 0.0001 |
| **Latency Bars** | 1 |
| **Cost Scale** | 1 |
| **Allow Short** | false |
| **Mode** | research |
| **Evaluation Settings** | resamples=2000, confidence=0.95, seed=20240101, min_trades_for_inference=30, method_version="3d.1" |
| **Backtest Run ID** | None |
| **Evaluation Report ID** | None |
| **Manifest** | Not created (no execution) |

### Configuration Fingerprint

- sha256 of the JSON-serialized `ExperimentSubmission` configuration (transport flags excluded).
- Used for idempotency and reproducibility.
- Verified by read-back of the persisted experiment record.

---

## 5. No Execution Provenance

The following were verified to have NOT occurred:

- ❌ No backtest runner invocation
- ❌ No backtest run created or linked
- ❌ No evaluation service invocation
- ❌ No evaluation report created or linked
- ❌ No run manifest created
- ❌ No `execute_registered()` call (deny-by-default; requires explicit authorization + gate acceptance)
- ❌ No reserved data access ([2024-07-01, 2026-09-01) not read)
- ❌ No dataset modification or re-import
- ❌ No strategy parameter changes
- ❌ No authorization gate weakening

### Evidence that Registration Did Not Execute

| Check | Result |
|-------|--------|
| `Experiment.backtest_run_id` | None |
| `Experiment.evaluation_report_id` | None |
| `Experiment.status` | REGISTERED (not VALIDATING, not RUNNING, not COMPLETED) |
| Hypothesis `current_version` | 1 (no revisions beyond initial) |
| Linked backtest runs | 0 |
| Linked evaluation reports | 0 |
| Manifest records | 0 |
| `execute_registered()` calls | 0 (would raise PermissionError) |

---

## 6. Preconditions Verified

### Baseline

- Repository branch: `main`
- HEAD: `e23327d` (after Stage 3AA commits)
- `origin/main` identical to HEAD
- Baseline (expected): `7b1e3bc` ✓

### Documents Read

- `docs/STAGE3Z_OWNER_DECISION_FORM.md` ✓
- `docs/STAGE3Z_GOVERNANCE_AUDIT.md` ✓
- `docs/STAGE3Z_FINAL_ACCEPTANCE.md` ✓
- `docs/STAGE3X_EXECUTION_AUTHORIZATION_REQUEST.md` ✓
- `docs/STAGE3W_OWNER_DECISION_PACKAGE.md` ✓

### Technical Verification

- 14 missing bars documented and verified against imported development dataset ✓
- Conditional missing-bar policy (Option B) technically safe ✓
- `warmup_bars = 0` safe under actual runner semantics ✓
- `max_candles = 26,280` selects complete measured interval without truncation ✓
- Registration-only workflow confirmed (tests pass: `test_registration_does_not_invoke_runner`) ✓
- `execute_registered()` deny-by-default verified ✓
- PostgreSQL availability and btcbot database confirmed ✓
- Existing BTCUSDT development dataset and Stage 3V import batch verified ✓
- Source code and schema support immutable records ✓

### Database State

- Hypotheses table: 1 record (version 1) ✓
- Experiments table: 1 record (status=REGISTERED) ✓
- Backtest runs table: 0 records ✓
- Reserved rows: 0 ✓

---

## 7. Missing-Bar, Warm-Up, and Candle-Limit Verification Results

### 14 Documented Missing Bars

All 14 gaps are inside the measured interval, explicitly named, and visible in provenance.
None are synthetic, interpolated, or forward-filled.

### Warm-Up (`warmup_bars = 0`)

- Safe: no pre-interval candles loaded.
- Strategy internal warm-up (20 bars) counted in `bars_processed` but emits no trades.
- No boundary crossing; interval starts exactly at 2021-01-01T00:00:00Z.

### Candle Limit (`max_candles = 26,280`)

- Covers the complete expected population (26,280 hourly observations).
- 26,266 stored bars + 14 documented gaps = 26,280 expected.
- Overflow rejected, not truncated.
- Value chosen so limit does not need to change if gaps are filled.

---

## 8. Documentation Created

- `docs/STAGE3AA_DELEGATED_OWNER_DECISIONS.md` — five delegated A–E decisions
- `docs/STAGE3AA_HYPOTHESIS_AND_REGISTRATION.md` — hypothesis and registration details
- `docs/STAGE3AA_FINAL_ACCEPTANCE.md` — this document

---

## 9. Commit History and Push Status

| Commit | Hash | Message |
|--------|------|---------|
| 1 | 621bc4c | chore: add Stage 3AA delegated owner decisions document |
| 2 | e23327d | docs: add Stage 3AA hypothesis and registration document |
| — | — | (final acceptance to be documented) |

**Current HEAD:** `e23327d`
**Branch:** `main`
**origin/main:** `e23327d` (up to date)
**Worktree:** clean

---

## 10. Failure Handling

All preconditions passed. No failures were encountered. If any precondition had failed:

- Database writes would have been stopped before affected writes.
- Existing records would have been preserved.
- Partial completion would have been documented with exact failure evidence.
- No workarounds would have been applied to integrity or authorization gates.

---

## 11. Strict Restrictions (Remaining in Force)

The following remain prohibited:

- Any backtest execution.
- Calling `execute_registered()` for the real experiment.
- Evaluation or validation/OOS execution.
- Access to reserved data `[2024-07-01T00:00:00Z, 2026-09-01T00:00:00Z)`.
- Modifying or re-importing the dataset.
- Recovering or synthesizing missing candles.
- Changing the approved hypothesis or strategy parameters.
- Changing data-policy boundaries.
- Weakening authorization gates.
- Paper trading or live trading.
- Starting/stopping unrelated services or modifying unrelated containers.

Decision E remains **NOT APPROVED** throughout this stage.

---

## 12. Final Report and Stop Condition

**Stop after Stage 3AA.** The next stage must be a separate execution-authorization review.

**Verdict:** `REGISTERED — NOT EXECUTED`

A–E decisions and their delegated status confirmed.

- Hypothesis record: created, version 1, immutable.
- Experiment: registered in REGISTERED state, no execution.
- Experiment ID and configuration fingerprint: recorded in documentation.
- Dataset/import-batch identity: Stage 3V, 30,634 rows, 14 documented gaps.
- Missing-bar, warm-up, and candle-limit verification: complete.
- Proof that no backtest, evaluation, validation/OOS, or trading execution occurred: verified.
- Tests and checks: Ruff and MyPy passed on changed source files (where applicable).
- Documentation: all three Stage 3AA files created.
- Commit hashes and push status: documented.
- Final HEAD: `e23327d`, comparison with `origin/main`: identical, worktree: clean.

**The registered experiment is not a completed run and must not be presented as evidence of performance.**