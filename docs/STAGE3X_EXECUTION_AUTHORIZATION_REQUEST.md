# Stage 3X — Execution Authorization Request

**STATUS: READY FOR OWNER AUTHORIZATION — NOTHING EXECUTED — NO REAL RECORDS CREATED**

This document requests separate owner authorization for the first controlled
BTCUSDT research experiment. It does not create a hypothesis record, register
an experiment, execute a backtest, run validation or OOS, or read reserved data.

Labels: `VERIFIED`, `RECOMMENDED — NOT APPROVED`, `OWNER DECISION REQUIRED`,
`BLOCKED`, `NOT EXECUTED`.

---

## 1. Verified baseline

| Item | Value | Status |
| --- | --- | --- |
| Repository | `/home/hakbari/projects/btcbot` | VERIFIED |
| Branch | `main` | VERIFIED |
| HEAD (start of Stage 3X) | `9acc333e0f58ebb3b933c8c2a8e3fe6b048406bb` | VERIFIED |
| `origin/main` | identical | VERIFIED |
| Worktree | clean | VERIFIED |
| Alembic code/runtime head | `20261206_0013` | VERIFIED |
| PostgreSQL | running, healthy; read-only checks pass | VERIFIED |
| Hypotheses / experiments / backtests | none | VERIFIED |
| Reserved rows stored | 0 | VERIFIED |

---

## 2. Hypothesis statement and immutable versioning

Proposed hypothesis (unchanged, not approved):

> A fixed Donchian breakout strategy on BTCUSDT hourly candles, using a 20-bar
> entry lookback, 10-bar exit lookback, 2% stop fraction, 2x target multiple,
> and 1% risk fraction, produces positive net R after the project's frozen
> transaction-cost assumptions over the proposed development interval.

- Null hypothesis: mean net R <= 0 after costs.
- Primary metric: mean net R per closed trade after all configured costs.
- Falsification: contradicted if mean net R <= 0, break-even cost multiplier
  <= 1.0, trade count below the approved interpretability floor (proposed 30),
  reconciliation failure, or provenance failure.
- Market: BTCUSDT (substitution from BTC/IRT, not yet approved).
- Versioning: `POST /api/v1/hypotheses` creates an immutable version 1 with a
  stable `hy_<fingerprint[:32]>` ID. Revisions append new versions. The
  experiment binds to an exact `hypothesis_id` + `hypothesis_version` +
  `hypothesis_definition_fingerprint`.

Status: **OWNER DECISION REQUIRED (A, B)**.

---

## 3. Strategy identity and parameters

| Item | Value |
| --- | --- |
| Strategy name | `donchian_breakout` |
| Source file | `backend/app/services/backtest/baselines.py` |
| Source identity | captured at run time by `strategy_identity()` (SHA-256 of module) |
| `lookback` | 20 |
| `exit_lookback` | 10 |
| `stop_fraction` | canonical string `"0.02"` |
| `target_multiple` | canonical string `"2"` |
| `risk_fraction` | canonical string `"0.01"` |
| Mode | `research` |
| `allow_short` | `false` |

Parameters are frozen as canonical decimal strings in the configuration
fingerprint. Status: **VERIFIED** (strategy exists and is registered).

---

## 4. Dataset identity, fingerprint, source and import batch

VERIFIED against PostgreSQL:

| Item | Value |
| --- | --- |
| Source ID | `40170187-3205-4609-819e-4b02ad467a7c` |
| Source name | `dataset_file:BTCUSDT-1h-20210101-20260901.json` |
| Source `provider_type` | `dataset_file` |
| Source enabled | true |
| Dataset file SHA-256 | `52e9ce9b8924bbcb9ed9c69a25017ec5547f7dce6dc79fd70657d9cc7ea8fe69` |
| First ingestion ID | `4dc31910-9e3a-44df-b396-ba2f4348c13e` |
| Idempotent re-run ID | `77955dfa-c43c-4641-aeed-0e70cffe8178` |
| Importer version | `3v.1` |
| Report `import_kind` | `dataset_file` |
| Report `reconciliation_status` | `passed_with_gaps` |
| Report `passed` | `false` |
| Content fingerprint (`3h.1`) | `4686678701372973a2a20640e8dc4b4dacc5d03e3381560d79928ea11945d98f` |
| Stored rows (development) | 30,634 |
| Reserved rows stored | 0 |

---

## 5. Measured interval and warm-up treatment

- Measured interval: `[2021-01-01T00:00:00Z, 2024-01-01T00:00:00Z)`.
- Warm-up: `warmup_bars = 0` (RECOMMENDED — NOT APPROVED). The strategy
  returns `HOLD` until `len(history) >= lookback + 1` = 21 bars, so the first
  20 in-window bars are non-trading warm-up that remain inside the measured
  interval and are counted in `bars_processed`. No warm-up prefix is loaded
  before `start`, so no development boundary is crossed.
- `warmup_bars = 20` would require `warmup_start = 2020-12-31T04:00:00Z`,
  which the policy refuses. It is only legal with a later start
  (e.g. `2021-01-02T00:00:00Z`), a D2 interval change.
- The 14 missing bars do not intersect any warm-up prefix because none is
  declared.

---

## 6. Candle count and `max_candles`

VERIFIED independently:

| Item | Value |
| --- | --- |
| Expected hourly observations in `[2021-01-01, 2024-01-01)` | 26,280 |
| Stored bars in that interval | 26,266 (14 missing) |
| `max_candles` recommended | 26,280 (RECOMMENDED — NOT APPROVED) |
| Limit applied after interval filtering | VERIFIED (`load_experiment_selection`) |
| Warm-up uses separate budget | VERIFIED |
| Overflow handling | rejected (`CandleLimitExceeded`), not truncated |
| Manifest records exact consumed population | VERIFIED |

Status: **RECOMMENDED — NOT APPROVED (C/D)**.

---

## 7. Missing-bar policy and the 14 documented timestamps

### 7.1 Safety analysis (VERIFIED)

- The Donchian strategy is **index-based**: it counts bars, not wall-clock
  hours. `__call__` returns `HOLD` until `len(history) >= 21`; entry uses the
  highest high of the previous 20 bars; exit uses the lowest low of the
  previous 10 bars.
- The engine iterates bars in order and force-liquidates at the final bar. A
  gap does not crash it; the equity curve simply has fewer points.
- A 1–4 bar gap can skip a potential signal or exit on the missing bar and
  slightly shortens the effective lookback around the gap. No gap touches the
  first 21 bars, so initial warm-up is unaffected.
- `sample_span_seconds` spans the gaps as elapsed wall-clock time, so
  annualised statistics are not inflated by missing bars.
- None of the 14 bars is at the interval boundary, so no boundary-spanning
  trade is created or suppressed by a gap.

### 7.2 Can Option B (documented gap tolerance) be made safe today?

**BLOCKED.** The current fail-closed gate rejects *every* gap
(`no_missing_intervals` in `run_preflight`) and requires `report.passed` to be
true (`resolve_ingestion_identity`). To implement Option B safely, a reviewed
change would be needed to:

1. Add an approved-gap allow-list to the ingestion report or policy, with each
   of the 14 timestamps named explicitly.
2. Distinguish an approved gap from a newly introduced gap in the preflight
   (reject any gap not on the allow-list).
3. Resolve the `passed = false` status (either promote `passed_with_gaps` to an
   acceptable status or add a separate `gaps_approved` flag).
4. Keep the exact 14 timestamps visible in run provenance and reports.

Without those changes, permissive gap handling would accept *arbitrary* gaps,
which the stage explicitly forbids. Therefore Option B is **not** immediately
available.

### 7.3 Recommended alternative for the first experiment

**RECOMMENDED — NOT APPROVED: Option A (strict completeness)** for the
strictest claim, or **Option C (contiguous subperiod)** as the
zero-implementation, fail-closed alternative.

- Option A blocks until the 14 bars are sourced from an authoritative provider
  (out of scope here).
- Option C restricts the interval to a gap-free block, e.g.
  `[2021-09-29T09:00:00Z, 2023-03-24T12:00:00Z)` (~12,600 bars, ~1.5
  years) or `[2023-03-24T14:00:00Z, 2024-01-01T00:00:00Z)` (~6,600
  bars). No gate change; existing gates pass. This is a D2 interval change.

Option B remains a future, reviewed enhancement. The owner chooses.

### 7.4 The 14 documented timestamps (all UTC, all inside the proposed interval)

| # | Missing bar | Gap size | Consecutive? |
| --- | --- | --- | --- |
| 1 | `2021-02-11T04:00:00Z` | 1 | isolated |
| 2 | `2021-03-06T02:00:00Z` | 1 | isolated |
| 3 | `2021-04-20T02:00:00Z` | 2 | with #4 |
| 4 | `2021-04-20T03:00:00Z` | 2 | with #3 |
| 5 | `2021-04-25T05:00:00Z` | 3 | with #6, #7 |
| 6 | `2021-04-25T06:00:00Z` | 3 | with #5, #7 |
| 7 | `2021-04-25T07:00:00Z` | 3 | with #5, #6 |
| 8 | `2021-08-13T02:00:00Z` | 4 | with #9–#11 |
| 9 | `2021-08-13T03:00:00Z` | 4 | with #8, #10, #11 |
| 10 | `2021-08-13T04:00:00Z` | 4 | with #8, #9, #11 |
| 11 | `2021-08-13T05:00:00Z` | 4 | with #8–#10 |
| 12 | `2021-09-29T07:00:00Z` | 2 | with #13 |
| 13 | `2021-09-29T08:00:00Z` | 2 | with #12 |
| 14 | `2023-03-24T13:00:00Z` | 1 | isolated |

---

## 8. Transaction-cost assumptions and provenance limitations

| Parameter | Value | Source |
| --- | --- | --- |
| `fee_rate` | 0.001 | frozen default |
| `spread_rate` | 0.0002 | frozen default |
| `slippage_rate` | 0.0001 | frozen default |
| `latency_bars` | 1 | frozen default |
| `cost_scale` | 1 | frozen default |
| `initial_capital` | 100,000,000 USDT | proposed |
| `allow_short` | false | proposed |

Limitation: these are the project's frozen research defaults. They are not
empirically calibrated to Binance execution. Any result is conditional on them.

---

## 9. Registration-only behavior (implemented in Stage 3X)

VERIFIED by tests (`backend/tests/test_experiment_registration.py`):

- `POST /api/v1/experiments/register` validates hypothesis binding, interval
  policy, source/ingestion identity, candle selection, preflight, strategy
  registration and capability, then persists an `ExperimentRecord` with status
  `REGISTERED`.
- Registration does **not** invoke `run_backtest`, the evaluation service, or
  the manifest writer. Test `test_registration_does_not_invoke_runner`
  monkeypatches the runner to raise and still passes.
- Repeated registration with the same definition is idempotent (same ID
  returned, `reused=True`).
- A registered record has `backtest_run_id = None` and
  `evaluation_report_id = None`; it is never represented as executed or
  evaluated.
- Missing source, truncation (`max_candles` too small) and other data failures
  produce 422 rejections before any record is persisted as registered.
- `execute_registered(...)` is deny-by-default: it raises `PermissionError`
  unless `authorized=True` **and** an authorization reference is accepted by
  `AuthorizationGate` (which denies by default). Execution is not implemented
  in this stage.

A registration is **not** an execution authorization and does not authorize a
backtest.

---

## 10. What remains prohibited until separately authorized

- Any backtest execution (including via `execute_registered`).
- Validation, walk-forward, temporal validation, OOS, Gate 2, Gate 5.
- Access to the reserved interval `[2024-07-01T00:00:00Z, 2026-09-01T00:00:00Z)`.
- Reading market data beyond the bounded run explicitly authorized.
- Optimization or parameter search.
- A second backtest, replay, batch or comparison run.
- Paper or live trading, exchange connectivity, order submission.
- Changing strategy parameters, cost assumptions, thresholds or gates.

---

## 11. Owner approval section (separate decisions)

```text
A — Hypothesis approval:
    [ ] A1 Approve as proposed
    [ ] A2 Approve with changes (changes: ______)
    [ ] A3 Reject

B — Hypothesis record creation:
    [ ] B1 Authorize creation
    [ ] B2 Defer
    [ ] B3 Do not create

C — Gap policy:
    [ ] C-strict  Option A (no run until all 14 bars recovered)
    [ ] C-subperiod Option C (contiguous gap-free sub-interval)
    [ ] C-tolerance Option B (reviewed gap allow-list; not available today)
    [ ] C-reject  Do not proceed with any gap handling

D — Registration-only workflow:
    [ ] D1 Approve registration-only as implemented
    [ ] D2 Require changes (changes: ______)
    [ ] D3 Reject (remove the capability)

E — Backtest execution:
    [ ] E1 Authorize exactly one run with max_candles = 26280, warmup_bars = 0
    [ ] E2 Authorize a modified run (changes: ______)
    [ ] E3 Do not authorize execution

Additional instructions:
```

A, B, C, D and E are independent. Approving one does not approve any other.
A reply that only says "approved" or "proceed" does not resolve them.
