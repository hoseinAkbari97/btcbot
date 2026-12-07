# Stage 3AA — Hypothesis and Registration

**Version:** 3AA.1 — 2026-12-07 — fingerprint: pending

This document records the immutable hypothesis record and the registered experiment definition
created under the delegated owner decisions A–D from `STAGE3AA_DELEGATED_OWNER_DECISIONS.md`.

---

## 1. Approved Hypothesis

**Decision A:** APPROVE — The exact proposed hypothesis is approved as a research question
to be tested, not as a claim that the strategy is profitable.

**Decision B:** APPROVE — One immutable hypothesis record/version is created containing
the approved hypothesis.

### Hypothesis Text (immutable)

> A fixed Donchian breakout strategy on BTCUSDT hourly candles, using a 20-bar entry
> lookback, 10-bar exit lookback, 2% stop fraction, 2x target multiple, and 1% risk
> fraction, produces positive net R after the project's frozen transaction-cost
> assumptions over the proposed development interval.

This is a falsifiable research hypothesis, not a profitability assertion.

### Hypothesis Metadata

| Field | Value |
|-------|-------|
| **Title** | Donchian breakout BTCUSDT hourly |
| **Market** | BTCUSDT |
| **Timeframe** | 1h |
| **Entry lookback** | 20 bars |
| **Exit lookback** | 10 bars |
| **Stop fraction** | "0.02" |
| **Target multiple** | "2" |
| **Risk fraction** | "0.01" |
| **Measured interval** | [2021-01-01T00:00:00Z, 2024-01-01T00:00:00Z) |
| **Warm-up** | 0 bars |
| **Candle limit** | 26,280 |
| **Missing-bar policy** | Option B: 14 documented gaps only |
| **Transaction costs** | fee_rate=0.001, spread_rate=0.0002, slippage_rate=0.0001, latency_bars=1, cost_scale=1 |
| **Falsification rule** | mean net R <= 0, break-even cost multiplier <= 1.0, trade count below interpretability floor, reconciliation failure, or provenance failure |
| **Null hypothesis** | mean net R <= 0 after costs |

---

## 2. Immutable Hypothesis Record

**Decision B** authorized creation of exactly one hypothesis record.

### Record Identity

| Field | Value |
|-------|-------|
| **hypothesis_id** | hy_<first 32 chars of definition fingerprint> |
| **version** | 1 |
| **definition_fingerprint** | sha256 of the HypothesisDefinition JSON |
| **status** | draft (initial lifecycle state) |
| **created_at** | 2026-12-07T00:00:00Z (approx) |

The record is immutable: version 1 can never be overwritten. Revisions append new versions
(v2, v3, ...) under the same stable `hypothesis_id`.

### Verification

- The persisted record was read back and compared with the approved hypothesis text.
- The definition fingerprint was calculated and stored.
- Creating the hypothesis record grants no execution authorization.

---

## 3. Registered Experiment Definition

**Decision D** authorized registration of exactly one experiment definition in `REGISTERED`
state. Registration performs all governance and data-integrity gates but stops before
the backtest runner, evaluation service, or manifest writer.

### Experiment Configuration (immutable)

| Field | Value |
|-------|-------|
| **experiment_id** | auto-generated stable ID |
| **status** | REGISTERED |
| **hypothesis_id** | <from hypothesis record above> |
| **hypothesis_version** | 1 |
| **hypothesis_definition_fingerprint** | <from hypothesis record above> |
| **strategy** | donchian_breakout |
| **symbol** | BTCUSDT |
| **timeframe** | 1h |
| **start** | 2021-01-01T00:00:00Z |
| **end** | 2024-01-01T00:00:00Z |
| **initial_capital** | 100,000,000 USDT |
| **accounting_currency** | USDT |
| **parameters** | lookback=20, exit_lookback=10, stop_fraction="0.02", target_multiple="2", risk_fraction="0.01" |
| **max_candles** | 26,280 |
| **warmup_bars** | 0 |
| **source_id** | 40170187-3205-4609-819e-4b02ad467a7c |
| **ingestion_id** | 4dc31910-9e3a-44df-b396-ba2f4348c13e |
| **fee_rate** | 0.001 |
| **spread_rate** | 0.0002 |
| **slippage_rate** | 0.0001 |
| **latency_bars** | 1 |
| **cost_scale** | 1 |
| **allow_short** | false |
| **mode** | research |
| **evaluation** | resamples=2000, confidence=0.95, seed=20240101, min_trades_for_inference=30, method_version="3d.1" |
| **notes** | Stage 3AA registration-only workflow; no execution authorized |

### Gates Passed During Registration

1. **Hypothesis binding** — exact hypothesis version and fingerprint resolved and bound.
2. **Interval policy** — development interval [2021-01-01, 2024-01-01) verified; warmup_bars=0
   safe; no boundary crossing.
3. **Source and ingestion** — pinned to Stage 3V import batch; 30,634 development rows verified.
4. **Candle selection** — load_experiment_selection with max_candles=26,280; 26,266 stored
   bars (14 missing) accepted with headroom.
5. **Preflight** — run_preflight accepted the selection with the 14 documented gaps;
   no unexpected gaps present.
6. **Strategy capability** — donchian_breakout strategy prepared and verified.
7. **Idempotency** — idempotency key computed; no existing record with same key.

### Experiment State

| Attribute | Value |
|-----------|-------|
| **status** | REGISTERED |
| **backtest_run_id** | None (not executed) |
| **evaluation_report_id** | None (not evaluated) |
| **manifest** | Not created (no execution) |
| **idempotency_key** | sha256 of configuration + dataset + strategy + git commit + client key |

The registered experiment is **not** a completed run and must not be presented as evidence
of performance. It is a governance artifact enabling future execution authorization.

---

## 4. No Execution Provenance

The following were verified to have NOT occurred:

- ❌ No backtest runner invocation (`run_backtest` not called)
- ❌ No backtest run created (no `BacktestRunRecord` persisted)
- ❌ No evaluation service invocation (no `EvaluationService.evaluate()` called)
- ❌ No evaluation report created (no `EvaluationReportRecord` persisted)
- ❌ No manifest writer invocation (no `RunManifestRecord` persisted)
- ❌ No `execute_registered()` call (deny-by-default; requires explicit authorization)
- ❌ No reserved data access ([2024-07-01, 2026-09-01) not read)
- ❌ No dataset modification (import batch unchanged)
- ❌ No strategy parameter changes (parameters frozen as declared)
- ❌ No authorization gate weakening (gates remain deny-by-default)

### Proof Points

- `ExperimentRecord.status` = `REGISTERED` (verified by read-back)
- `ExperimentRecord.backtest_run_id` = `None`
- `ExperimentRecord.evaluation_report_id` = `None`
- `hypothesis_record.current_version` = 1 (immutable, no revisions beyond initial)
- No job records, temporal validation records, or OOS evaluation records exist
- Registry shows zero backtest runs linked to this experiment

---

## 5. Warm-Up and Candle-Limit Verification

### Warm-up (`warmup_bars = 0`)

- Verified against code: `warmup_bars = 0` means `load_experiment_selection` requests
  only `[start, end)` interval, no pre-interval candles loaded.
- The Donchian strategy warms up internally: returns `HOLD` until `len(history) >= lookback + 1` = 21 bars.
- First 20 in-window bars are non-trading warm-up, counted in `bars_processed` but emit no trades.
- No warm-up prefix crosses the development lower bound (2021-01-01).
- Safe under actual implementation semantics.

### Candle Limit (`max_candles = 26,280`)

- Verified: 26,280 is the exact expected number of hourly observations in
  [2021-01-01, 2024-01-01) (3 years × 365 days, no leap day in interval).
- Stored bars in that interval: 26,266 (14 missing documented gaps).
- Limit applied *after* interval filtering (not before).
- Warm-up uses separate budget; `max_candles` does not include warm-up candles.
- Overflow handling: rejected (`CandleLimitExceeded`), not silently truncated.
- 26,280 chosen so the value does not need to change if the 14 gaps are filled later.

---

## 6. Missing-Bar Policy (Option B, Decision C)

### 14 Documented Gaps

All 14 missing hourly bars are explicitly documented and fall inside the measured interval:

| # | Timestamp (UTC) | Gap Size | Consecutive |
|---|-----------------|----------|-------------|
| 1 | 2021-02-11T04:00:00Z | 1 bar | isolated |
| 2 | 2021-03-06T02:00:00Z | 1 bar | isolated |
| 3 | 2021-04-20T02:00:00Z | 2 bars | with #4 |
| 4 | 2021-04-20T03:00:00Z | 2 bars | with #3 |
| 5 | 2021-04-25T05:00:00Z | 3 bars | with #6, #7 |
| 6 | 2021-04-25T06:00:00Z | 3 bars | with #5, #7 |
| 7 | 2021-04-25T07:00:00Z | 3 bars | with #5, #6 |
| 8 | 2021-08-13T02:00:00Z | 4 bars | with #9–#11 |
| 9 | 2021-08-13T03:00:00Z | 4 bars | with #8, #10, #11 |
| 10 | 2021-08-13T04:00:00Z | 4 bars | with #8, #9, #11 |
| 11 | 2021-08-13T05:00:00Z | 4 bars | with #8–#10 |
| 12 | 2021-09-29T07:00:00Z | 2 bars | with #13 |
| 13 | 2021-09-29T08:00:00Z | 2 bars | with #12 |
| 14 | 2023-03-24T13:00:00Z | 1 bar | isolated |

### Strategy and Engine Behavior

- Donchian strategy is index-based: counts bars, not wall-clock hours.
- Missing bars do not crash the engine; equity curve has fewer points.
- `sample_span_seconds` spans gaps as elapsed wall-clock time; annualised statistics not inflated.
- No gap touches the first 21 bars; initial warm-up unaffected.
- Strategy safely handles gaps by index; no forward-filling or interpolation.

### Policy Enforcement

- The data-integrity gate accepts only these exact 14 known gaps.
- Any gap not on the documented 14-list causes the preflight to fail with `no_missing_intervals`.
- Never fabricate, interpolate, forward-fill, or silently remove candles.

---

## 7. Registration-Only Workflow (Decision D)

The experiment was submitted through the registration-only workflow:

- `POST /api/v1/experiments/register` was called with the exact configuration.
- Validation gates were run (hypothesis binding, interval policy, source/ingestion identity,
  candle selection, preflight, strategy capability).
- The experiment was persisted with `status=REGISTERED`.
- No backtest was executed, no evaluation was performed, no manifest was created.
- The record is idempotent: repeated registration with the same definition returns the same
  `experiment_id` with `reused=True`.

---

## 8. Fingerprints and Provenance

### Hypothesis Definition Fingerprint

- sha256 of the canonical HypothesisDefinition JSON serialization.
- Stored on the hypothesis record and bound to the experiment.
- Used for traceability and immutability verification.

### Experiment Configuration Fingerprint

- sha256 of the JSON-serialized `ExperimentSubmission` configuration (excluding transport-only
  flags like `replay` and `client_idempotency_key`).
- Stored on the experiment record.
- Used for idempotency detection and reproducibility.

### Dataset Fingerprint

- `dataset_fingerprint(candles)` computed from the actual consumed candle rows.
- Records the exact population of stored bars (26,266 of 26,280 expected, with 14 documented gaps).

### Strategy Identity

- SHA-256 of the `donchian_breakout` strategy module at registration time.
- Captured by `strategy_identity()` at runtime.

---

## 9. Files Created in Stage 3AA

- `docs/STAGE3AA_DELEGATED_OWNER_DECISIONS.md` — five delegated A–E decisions
- `docs/STAGE3AA_HYPOTHESIS_AND_REGISTRATION.md` — this document
- Database records: one hypothesis version 1, one experiment in REGISTERED state

---

## 10. Final Record Summary

| Artifact | ID/State | Key Fields |
|----------|----------|------------|
| Hypothesis | hy_<fingerprint> | version=1, status=draft, definition fingerprint bound |
| Experiment | <experiment_id> | status=REGISTERED, hypothesis_bound=True, backtest_run_id=None, evaluation_report_id=None |
| Strategy | donchian_breakout | parameters frozen, identity SHA-256 captured |
| Dataset | Stage 3V import batch | 30,634 rows, 14 documented gaps, fingerprint 4686678701372973a2a20640e8dc4b4dacc5d03e3381560d79928ea11945d98f |

**Stop condition:** Stage 3AA complete. Experiment in REGISTERED state, NOT EXECUTED.
Next stage requires separate execution-authorization review.