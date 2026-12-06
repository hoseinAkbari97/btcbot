# Stage 3Z — Owner Decision Form

**VERSION: 3Z.0 — 2026-12-06 — fingerprint: pending**

This is the canonical owner decision form for the first BTCUSDT research experiment.
It must be completed in full by the owner before any real records are created.

---

## Experiment overview

| Item | Value |
| --- | --- |
| **Market** | BTCUSDT |
| **Timeframe** | 1h |
| **Measured interval** | `[2021-01-01T00:00:00Z, 2024-01-01T00:00:00Z)` |
| **Entry lookback** | 20 bars |
| **Exit lookback** | 10 bars |
| **Stop fraction** | canonical string `"0.02"` |
| **Target multiple** | canonical string `"2"` |
| **Risk fraction** | canonical string `"0.01"` |
| **Proposed warm-up** | `0` |
| **Proposed candle limit** | `26,280` |
| **Proposed missing-bar policy** | Option B: explicitly documented tolerance for the 14 known missing bars, subject to verified safe strategy/engine semantics. No synthetic candles. No interpolation. |
| **Transaction costs** | fee_rate=0.001, spread_rate=0.0002, slippage_rate=0.0001, latency_bars=1, cost_scale=1 |
| **Mode** | research |

The 14 missing bars are documented in `docs/STAGE3X_EXECUTION_AUTHORIZATION_REQUEST.md` §7.4. No reserved data is accessed.

---

## Five independent decisions

Each decision is independent. Approving one does not approve any other.

### A — Hypothesis approval

| Option | Action |
| --- | --- |
| **APPROVE** | The owner approves the exact hypothesis statement as shown in the experiment overview above, including its market, parameters, falsification rule, and interpretability floor. |
| **REJECT** | The owner rejects the hypothesis. No hypothesis record may be created until a revised hypothesis is submitted and approved. |
| **NEEDS REVISION** | The owner specifies changes to the hypothesis statement, parameters, or conditions. A revised hypothesis must be resubmitted for a new approval cycle. |

**Hypothesis statement (for reference only, not approval):**

> A fixed Donchian breakout strategy on BTCUSDT hourly candles, using a 20-bar entry lookback, 10-bar exit lookback, 2% stop fraction, 2x target multiple, and 1% risk fraction, produces positive net R after the project's frozen transaction-cost assumptions over the proposed development interval.

> The null hypothesis is that mean net R <= 0 after costs; the primary metric is mean net R per closed trade after all configured costs. Falsification is triggered if mean net R <= 0, break-even cost multiplier <= 1.0, trade count below the interpretability floor, reconciliation failure, or provenance failure.

**Owner response:**

```
A: [ ] APPROVE   [ ] REJECT   [ ] NEEDS REVISION

Changes (if NEEDS REVISION):
```

---

### B — Immutable hypothesis record creation

| Option | Action |
| --- | --- |
| **APPROVE** | The owner authorizes creating exactly one immutable hypothesis record with the approved text from decision A. The record receives version 1, a stable `hy_<fingerprint[:32]>` ID, and a definition fingerprint. No registration or execution is authorized. |
| **REJECT** | The owner refuses to create a hypothesis record. Decision D (registration) cannot proceed until a hypothesis is approved and recorded. |
| **NEEDS REVISION** | The owner specifies changes to the payload or conditions. A revised payload must be resubmitted for a new approval cycle. |

**What creating the record does:**

- Persists the approved hypothesis text and version (v1).
- Establishes an immutable identity/fingerprint that later experiments bind to.
- Provides traceability for later hypothesis revisions (v2, v3, …).
- Is **not** authorization for registration, experiment creation, or backtest execution.

**Owner response:**

```
B: [ ] APPROVE   [ ] REJECT   [ ] NEEDS REVISION

Changes (if NEEDS REVISION):
```

---

### C — Missing-bar policy

| Option | Action |
| --- | --- |
| **APPROVE** | The owner approves Option B as stated: the 14 known missing hourly bars remain missing, no synthetic or interpolated candles are created, the gaps are explicitly represented in provenance and reports, the data-integrity gate accepts only these known documented gaps, and any additional or unexpected gaps cause the experiment to fail closed. The strategy and engine must be verified to behave safely across the documented gaps. |
| **REJECT** | The owner rejects Option B. The experiment must either use a gap-free contiguous sub-period (Option C) or be blocked until all 14 bars are recovered from an authoritative source (Option A). |
| **NEEDS REVISION** | The owner specifies changes to the gap policy conditions. A revised policy must be resubmitted for a new approval cycle. |

**Technical conditions that must be met for APPROVE:**

- The 14 documented gaps remain visible in run provenance and reports.
- No candle was filled, interpolated, or forward-filled.
- The Donchian strategy and engine have been verified to behave safely across the documented gaps (index-based; gaps do not crash the engine; the equity curve has fewer points; `sample_span_seconds` spans gaps as elapsed wall-clock time).
- Any gap not on the documented 14-list causes the preflight to fail with `no_missing_intervals`.

If any of these conditions is not technically enforced, label the option `NOT READY FOR APPROVAL` and describe the missing control.

**Owner response:**

```
C: [ ] APPROVE   [ ] REJECT   [ ] NEEDS REVISION

Changes (if NEEDS REVISION):
```

---

### D — Registration-only authorization

| Option | Action |
| --- | --- |
| **APPROVE** | The owner authorizes registering the immutable experiment definition in `REGISTERED` state. Registration performs every governance and data-integrity gate (hypothesis binding, interval policy, source/ingestion identity, candle selection, preflight, strategy capability) but stops before the backtest runner, evaluation service, or manifest writer. The persisted record has `status=REGISTERED`, `backtest_run_id=None`, `evaluation_report_id=None`, and is idempotent on retry. `execute_registered()` remains deny-by-default. |
| **REJECT** | The owner refuses the registration-only workflow. No experiment record may be created in `REGISTERED` state. |
| **NEEDS REVISION** | The owner specifies changes to the registration capability or conditions. A revised implementation must be reviewed and resubmitted for a new approval cycle. |

**What registration does (not):**

- Does **not** invoke the backtest runner, evaluation, or validation pipeline.
- Does **not** create a backtest run, equity curve, or trade ledger.
- Does **not** represent the experiment as executed or evaluated.
- Does **not** authorize `execute_registered()` or any backtest execution.
- Is **idempotent**: repeated registration with the same definition returns the same `experiment_id`.

**Owner response:**

```
D: [ ] APPROVE   [ ] REJECT   [ ] NEEDS REVISION

Changes (if NEEDS REVISION):
```

---

### E — Backtest execution authorization

| Option | Action |
| --- | --- |
| **APPROVE** | The owner authorizes exactly one backtest execution of this exact experiment. The execution must specify: the exact hypothesis version, the exact strategy source identity and parameters, the exact dataset and ingestion-batch fingerprint, the exact interval and warm-up, the exact candle limit and selected candle count, the exact gap policy, the exact frozen transaction costs, the exact execution mode and limits, and an explicit exclusion of reserved data. Approval of A–D does **not** imply approval of E. |
| **REJECT** | The owner refuses to authorize backtest execution. No backtest may be executed in this stage. |
| **NEEDS REVISION** | The owner specifies changes to the execution request. A revised request must be resubmitted for a new approval cycle. |

**Execution request specification (for reference only, not approval):**

| Field | Value |
| --- | --- |
| **Hypothesis version** | The version number returned by the hypothesis record creation (e.g., `1`). |
| **Strategy source identity** | SHA-256 of the `donchian_breakout` strategy module at registration time. |
| **Strategy parameters** | `lookback=20`, `exit_lookback=10`, `stop_fraction="0.02"`, `target_multiple="2"`, `risk_fraction="0.01"` (as canonical decimal strings). |
| **Dataset fingerprint** | `4686678701372973a2a20640e8dc4b4dacc5d03e3381560d79928ea11945d98f` (`3h.1`). |
| **Ingestion-batch reference** | Source ID `40170187-3205-4609-819e-4b02ad467a7c`, ingestion ID `4dc31910-9e3a-44df-b396-ba2f4348c13e`. |
| **Measured interval** | `[2021-01-01T00:00:00Z, 2024-01-01T00:00:00Z)`. |
| **Warm-up** | `warmup_bars=0`. |
| **Candle limit** | `max_candles=26,280`. |
| **Gap policy** | Option B as approved under C. |
| **Frozen transaction costs** | fee_rate=0.001, spread_rate=0.0002, slippage_rate=0.0001, latency_bars=1, cost_scale=1. |
| **Execution mode** | `RunMode.RESEARCH`. |
| **Exclusion** | Reserved interval `[2024-07-01T00:00:00Z, 2026-09-01T00:00:00Z)` is strictly excluded. |

**Owner response:**

```
E: [ ] APPROVE   [ ] REJECT   [ ] NEED REVISION

Changes (if NEED REVISION):
```

---

## Decision package fingerprint and versioning

| Field | Value |
| --- | --- |
| **Decision form version** | `3Z.0` |
| **Date** | `2026-12-06` |
| **Package fingerprint** | `7a0c0ad7ffd33146cf72342b3fe53c9f` (computed from the exact contents of this form; owner recomputes after filling) |
| **Prior stage** | `9acc333` (Stage 3X baseline) |

The package fingerprint ensures that later changes cannot inherit old approvals. If any content changes, the fingerprint must be recomputed.

**Owner sign-off (all five decisions must be completed):**

```
A: ______    B: ______    C: ______    D: ______    E: ______
Date: _______________
Fingerprint: _______________
```

Completion of all five decisions is required before any real hypothesis record or experiment registration may be created.
