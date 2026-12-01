# Stage 3P — Final Experiment Authorization Package

**STATUS: NOT AUTHORIZED — NOT EXECUTED — OWNER DECISION REQUIRED**

This document is the final, read-only authorization package for the proposed first experiment. It does not authorize any operation. No experiment has been registered, run, or executed. No backtest, validation, OOS, Gate 2, or Gate 5 operation has occurred.

---

## 1. Exact Hypothesis ID/Version and Statement

| Field | Value |
| --- | --- |
| **Hypothesis ID** | Not yet bound — Stage 3L binding columns exist but binding has not been invoked for this proposal |
| **Hypothesis version** | Not yet bound — no immutable hypothesis record has been created |
| **Hypothesis statement (H1, proposed, not approved)** | For BTCUSDT on `1h` candles, entering long on a breakout above the prior 20-bar Donchian high and exiting by the existing strategy exit rule produces mean net `R` > 0 after configured fee/spread/slippage/latency costs over the proposed development sample, with enough closed trades to be interpretable. |
| **Null hypothesis (H0, proposed)** | Mean net `R` <= 0 after costs; observed performance is indistinguishable from no edge or is worse than flat/random controls under identical assumptions. |
| **Hypothesis lifecycle status** | PROPOSED ONLY — no lifecycle transition has been made; no hypothesis record exists in the database |
| **Binding semantics** | Stage 3L added optional `hypothesis_id` and `hypothesis_version` fields to `ExperimentSubmission`. Both or neither are required. The service resolves and stores `hypothesis_definition_fingerprint` from the exact immutable version. Invalid, missing, mismatched, or fingerprint-inconsistent references are rejected at the `hypothesis` stage before candle access or execution. Binding is traceability only: it does not approve, authorize, change status, or create an execution path. |
| **Binding status for this proposal** | NOT APPLIED — no hypothesis record exists; binding fields are null |

**Note:** The original Stage 3K proposal specified BTC/IRT as the instrument. Stage 3N selected BTCUSDT as the available market per Path A analysis. The hypothesis statement was updated to reference BTCUSDT in Stage 3N. The instrument substitution was not explicitly approved by the owner as of this document.

---

## 2. Exact Experiment Configuration

| Field | Value |
| --- | --- |
| **Strategy** | `donchian_breakout` |
| **lookback** | `20` |
| **exit_lookback** | `10` |
| **stop_fraction** | `"0.02"` (canonical decimal string; not yet coerced to `Decimal` at construction) |
| **target_multiple** | `"2"` (canonical decimal string) |
| **risk_fraction** | `"0.01"` (canonical decimal string) |
| **mode** | `research` (default; no validation/OOS) |
| **hypothesis_id** | null (not bound) |
| **hypothesis_version** | null (not bound) |
| **configuration_fingerprint** | Not yet computed (depends on decimal transport resolution) |
| **idempotency_key** | Not yet computed |
| **accounting_currency** | USDT (default; no IRT-specific model) |
| **initial_capital** | `100,000,000` |
| **fee_rate** | `0.001` (project default; must be recorded in run config) |
| **spread_rate** | `0.0002` (project default; must be recorded) |
| **slippage_rate** | `0.0001` (project default; must be recorded) |
| **cost_scale** | `1` (existing default) |
| **latency** | 1 bar (proposed; not measured) |
| **fixed bps assumption** | 26 bp (frozen project assumption; not owner-derived or measured Nobitex cost) |

**Decimal parameter transport status:** The canonical-string design is proposed in Stage 3M but not implemented. No JSON-to-`Decimal` coercion exists at the strategy boundary. `ExperimentSubmission.parameters` is `dict[str, Any]`; JSON numbers arrive as `float`/`int` and JSON strings arrive as `str`. The strategy's `Decimal` arithmetic receives non-`Decimal` values. This is a blocker for the proposal as written.

---

## 3. Exact Instrument, Timeframe, and Authorized Date Interval

| Field | Value |
| --- | --- |
| **Instrument** | BTCUSDT |
| **Timeframe** | `1h` |
| **Proposed selected interval** | `[2021-01-01T00:00:00Z, 2024-01-01T00:00:00Z)` |
| **Authorized development interval** | `[2021-01-01T00:00:00Z, 2024-07-01T00:00:00Z)` |
| **Reserved/restricted interval** | `[2024-07-01T00:00:00Z, 2026-09-01T00:00:00Z)` |
| **Interval containment** | Selected interval fully contained within authorized development interval; no intersection with reserved interval |
| **Timezone convention** | All timestamps are UTC; half-open interval `[start, end)` |
| **Instrument note** | BTCUSDT is a different market from the original BTC/IRT proposal. BTCUSDT must not be silently substituted for BTC/IRT without explicit owner approval. |

---

## 4. Exact Dataset Identity and Provenance Reference

| Field | Value |
| --- | --- |
| **Dataset file** | `backend/data/datasets/BTCUSDT-1h-20210101-20260901.json` |
| **Manifest fingerprint** | SHA-256 `52e9ce9b8924bbcb9ed9c69a25017ec5547f7dce6dc79fd70657d9cc7ea8fe69` (1h entry in `backend/data/datasets/manifest.json`) |
| **Full dataset span** | 2021-01-01 to 2026-08-31 (overlaps reserved tail after 2024-07-01) |
| **Selected interval** | `[2021-01-01T00:00:00Z, 2024-01-01T00:00:00Z)` |
| **1h metadata** | 49,642 / 49,656 bars, 7 gaps, 14 missing bars (full span) |
| **Gap locations within selected interval** | Not verified (would require scanning restricted data) |
| **Git tracking** | Only `manifest.json` is git-tracked; candle JSON files are `.gitignore`d |
| **Data source** | Binance (per Stage 2ZC provenance report); extraction date not recorded in manifest |
| **Provenance verification** | Fingerprint computed from manifest metadata only; full-candle-file scan not performed; runtime DB unavailable for provenance verification |
| **Source provenance limitation** | Manifest has no source/provider/extraction-date field; prior audit records extraction date missing and source as Binance, not Nobitex |

---

## 5. Exact Strategy Source Identity and Parameters

| Field | Value |
| --- | --- |
| **Strategy name** | `donchian_breakout` |
| **Source file** | `backend/app/services/backtest/baselines.py` |
| **Source SHA-256 (current HEAD)** | `6374b66e450b6eb8c82f5f238d56cdd81b024629af2e0b069847922da6a960a2` (sha256 of `baselines.py` at HEAD `af9bdd6`) |
| **Source SHA-256 (recorded in Stage 3N)** | `263be88a648b8bee1a9ff6fb832ff4c22e0c790ec98db4e30755800007df042c` — stale; pre-dates Stage 3O edits to `baselines.py` (added `decimal_parameters` registration). See Stage 3P review discrepancy table. |
| **Run-time identity capture** | `strategy_identity()` records `source_sha256` from the strategy's source at execution time, so a run would record the current hash. Missing source hash stays null. |
| **Registry version** | `"1"` (fallback; registry declares no `StrategyCapabilities`) |
| **Strategy type** | Scientific baseline/control, not a validated edge |
| **Entry** | Long when `candle.close > max(previous lookback highs)`; channel excludes current bar |
| **Stop** | `stop = candle.low * (1 - stop_fraction)` at the entry signal bar (based on entry-bar low, not close or ATR) |
| **Target** | `target = candle.close + (candle.close - stop) * target_multiple` when risk per unit is positive |
| **Exit** | Close below previous `exit_lookback` low emits `CLOSE`; protective stop/target barriers also handled by the engine |
| **Warm-up** | Strategy returns `HOLD` until `len(history) >= lookback + 1` (>= 21 bars) |
| **Shorting** | Disabled (long-only; engine supports shorts but proposal disables them) |
| **risk_fraction semantics** | With a stop price present, engine treats signal fraction as risk: `risk_amount = budget * risk_fraction`, `size = risk_amount / abs(entry - stop)`, capped by available budget. Not an allocation fraction when a stop is supplied. |
| **Warm-up exclusion** | Not automatic in the simple development backtest path; warm-up bars may enter reported performance |

---

## 6. Exact Accounting and Cost Assumptions

| Cost component | Value | Label |
| --- | --- | --- |
| **Initial capital** | `100,000,000` | Proposed design choice; project-standard research capital |
| **Position sizing** | Risk/allocation behavior as implemented by strategy+engine; recorded in trade ledger | Existing capability |
| **risk_fraction** | `0.01` | Proposed/default; meaning depends on stop distance and engine sizing path |
| **Fee** | `0.001` (project default) | Proposed; not a measured Nobitex fact |
| **Spread** | `0.0002` (project default) | Proposed; not a measured Nobitex fact |
| **Slippage** | `0.0001` (project default) | Proposed; not a measured Nobitex fact |
| **Latency** | 1 bar | Proposed; not measured |
| **Fixed bps assumption** | 26 bp | Frozen project assumption; not owner-derived or measured Nobitex cost |
| **cost_scale** | `1` | Existing default |
| **Accounting model** | Versioned accounting model with equity, trade ledger, and reconciliation | Existing capability |
| **Currency** | USDT (default accounting currency; no IRT-specific model) | Proposed; BTCUSDT is a different market from BTC/IRT |

**Explicit distinction:** All cost values (fee, spread, slippage, latency) are frozen project assumptions, not measured venue execution costs. `risk_fraction = 0.01` does NOT automatically mean 1% of equity is at risk unless the engine's implementation supports that interpretation. The meaning depends on stop distance and engine sizing path.

**Stop and target execution:** Stop is relative to entry-bar low (`stop = candle.low * (1 - stop_fraction)`). Target depends on the computed risk per unit (`target = candle.close + (candle.close - stop) * target_multiple`). Protective stop/target barriers are handled by the engine in addition to the channel-low exit.

**Gap handling:** Gaps in the dataset (7 gaps, 14 missing bars across full span) are not specifically handled. Gap locations within the selected interval are unverified. No gap-filling or interpolation is specified.

**End-of-data liquidation:** The engine force-closes open positions at the final close. Warm-up PnL and boundary-spanning trades can enter reported performance unless explicitly excluded or flagged.

---

## 7. Expected Outputs and Evaluation Methodology

### Expected outputs

- One run manifest with dataset fingerprint and strategy identity
- One experiment record with frozen configuration
- One evaluation report with reconciliation status
- No validation, OOS, Gate 2, or Gate 5 analysis

### Evaluation methodology (proposed, not approved)

1. Create approved hypothesis record (draft → ready_for_experiment) before execution.
2. After explicit authorization, run fixed-config development backtest through existing experiment pipeline.
3. Verify run manifest and dataset fingerprint.
4. Generate evaluation report and reconciliation.
5. Link experiment/run/report/manifest to hypothesis version.
6. Assess with transparent criteria; include alternative explanations and selection-bias disclosure.
7. Classify outcome as supporting/contradictory/mixed/inconclusive/insufficient/not_assessable.

### Primary outcome metric (proposed)

Mean net `R` per closed trade after all configured costs, from reconciled trade ledger.

### Secondary metrics

- Trade count and closed-trade sufficiency
- Net PnL / net return on capital (descriptive)
- Profit factor, win rate (descriptive, not sufficient alone)
- Max drawdown (engine/accounting-consistent)
- Tail metrics (CVaR/worst trade) where available
- Cost sensitivity / break-even multiplier
- Reconciliation status and provenance verification status
- Baseline comparisons (buy-and-hold, random) under identical assumptions

### Minimum sample-size considerations

- This proposal does NOT claim the owner MME-derived minimum trade count is satisfied.
- Owner planning references remain: MME `0.10R`, α `0.05`, power `0.80`; `≈785` is illustrative only pending `σ`, `DE`, `p_exec`. 150-floor and 349 planning references remain historical/planning context only.
- Proposed interpretability floor for this first experiment: **>= 30 closed trades** before any descriptive directional reading; below that, outcome is `insufficient_evidence`.
- All numeric floors are **proposed design choices**, not approved sufficiency thresholds.

### Outcome classification (proposed, not approved)

| Outcome | Proposed condition |
| --- | --- |
| Supporting evidence (descriptive, non-deployable) | Reconciliation passed, provenance verified, >=30 closed trades, mean net R > 0, break-even cost multiplier > 1.2, no hard contradictions |
| Contradictory evidence | Mean net R <= 0, or break-even cost multiplier <= 1.0, or materially worse than random/flat baseline under same costs |
| Inconclusive | Mixed metrics, high sensitivity to costs, regime concentration, or unresolved confounders |
| Insufficient evidence | <30 closed trades, missing provenance, failed reconciliation, unavailable dataset verification |
| Not assessable | Missing required artifacts or blocked authorization/data access |

---

## 8. Known Limitations and Unresolved Issues

1. **Decimal parameter transport unresolved**: Canonical string design proposed in Stage 3M but not implemented. No JSON-to-`Decimal` coercion exists at strategy boundary. Experiment configuration fingerprint stability depends on resolving this.
2. **Gap locations unverified**: 7 gaps and 14 missing bars across full 1h span; gap locations within the proposed interval cannot be verified without scanning restricted data.
3. **BTCUSDT ≠ BTC/IRT**: BTCUSDT is a different market from the original BTC/IRT proposal; results do not transfer to Nobitex execution economics. Owner has not explicitly approved BTCUSDT as the market.
4. **Cost assumptions unmeasured**: All cost values (fee, spread, slippage, latency) are frozen project assumptions, not measured venue facts. Owner must approve exact values and their currency/venue meaning.
5. **Runtime DB unavailable**: Local PostgreSQL at `127.0.0.1:5432` is not accessible; provenance and revision verification cannot be performed.
6. **Warm-up handling**: No automatic warm-up exclusion in the simple development backtest path; warm-up bars may enter reported performance. Explicit documentation required.
7. **Hypothesis binding not applied**: Stage 3L binding not invoked; experiment would be unbound to hypothesis version.
8. **No minimum trade count guarantee**: >= 30 closed trades is a proposed floor, not an approved sufficiency threshold.
9. **Source provenance incomplete**: Manifest has no source/provider/extraction-date field. Prior audit records extraction date missing and source as Binance, not Nobitex.
10. **No validation/OOS/Gate 2/Gate 5 path**: Deny-by-default remains correct; no execution path authorized.
11. **Instrument substitution unresolved**: BTCUSDT selected in Stage 3N per Path A; owner has not explicitly approved this substitution for the original BTC/IRT hypothesis.
12. **Strategy version identity**: Registry version is `"1"` (fallback); no `StrategyCapabilities` declared. Source SHA identity can be captured at run time but no run-time manifest exists yet.

---

## 9. Operational Prerequisites

The following must be completed by the owner before any experiment execution:

1. **Provide a development PostgreSQL instance** or authorize read-only revision verification. Local PostgreSQL at `127.0.0.1:5432` is unavailable. No service may be started, migrated, seeded, or reset by the agent.
2. **Approve or reject BTCUSDT as the market** (vs. original BTC/IRT proposal; BTCUSDT is a different market, not an approved substitution).
3. **Approve the decimal parameter transport design** (canonical strings per Stage 3M, or alternative) and ensure implementation before execution.
4. **Approve or modify cost assumptions** (fee, spread, slippage, latency, initial capital) and their currency/venue meaning.
5. **Approve or modify the development interval** (`[2021-01-01T00:00:00Z, 2024-01-01T00:00:00Z)` vs. broader authorized range).
6. **Approve or modify the warm-up handling** (explicit warm-up exclusion vs. current engine behavior).
7. **Explicitly confirm** that no experiment has been authorized until all conditions are met.
8. **Create an immutable hypothesis record** and apply Stage 3L binding before experiment creation.
9. **Verify runtime dataset presence** and provenance for the selected interval (requires PostgreSQL and bounded data read path).

---

## 10. Explicit Authorization Request

**Requested operation (if approved):** Create and execute a single fixed-parameter development-range experiment on BTCUSDT 1h candles within the authorized interval `[2021-01-01T00:00:00Z, 2024-01-01T00:00:00Z)`, using the `donchian_breakout` strategy with the exact parameters listed above, under the project cost model, with provenance verification and reconciliation.

**What this operation would produce:**
- One run manifest with dataset fingerprint and strategy identity
- One experiment record with frozen configuration
- One evaluation report with reconciliation status
- No validation, OOS, Gate 2, or Gate 5 analysis

**What this operation would NOT produce:**
- No validation, walk-forward, or OOS execution
- No Gate 2 or Gate 5 operations
- No reserved/restricted data access `[2024-07-01T00:00:00Z, 2026-09-01T00:00:00Z)`
- No paper trading, live trading, or exchange order execution
- No optimization, parameter search, automated discovery, or ML-based selection
- No change to the proposed strategy parameters
- No claim of profitability, edge, robustness, or validation
- No modification to historical research records
- No change to authorization gates or governance requirements

---

## 11. Explicitly Excluded Operations

The following are NOT requested and remain NOT AUTHORIZED:

- Temporal validation, walk-forward, or OOS execution
- Gate 2 or Gate 5 operations
- Reserved/restricted data access `[2024-07-01T00:00:00Z, 2026-09-01T00:00:00Z)`
- Paper trading, live trading, or exchange order execution
- Optimization, parameter search, automated discovery, or ML-based selection
- Any change to the proposed strategy parameters
- Any claim of profitability, edge, robustness, or validation
- Any modification to historical research records
- Any change to authorization gates or governance requirements
- Any access to data outside approved scope or requiring new credentials

---

## 12. Owner Decision Section

**IMPORTANT — corrected during Stage 3P code inspection:** The current codebase does **not** provide a registration-only operation. `POST /api/v1/experiments` calls `ExperimentOrchestrationService.submit()`, which loads candle data and calls `run_backtest(...)` in the same request: it **validates, executes and evaluates** the definition. There is no endpoint that freezes an immutable definition without executing a backtest. (Stage 3O documentation claimed a registration-only DRAFT workflow; that claim was inaccurate — see `docs/STAGE3P_FINAL_REVIEW.md` discrepancy table.) Therefore "approve registration only" is **not currently available as a distinct operation** unless a separate registration path is implemented first. The owner decisions below are stated accordingly.

### Option 1: Approve experiment registration only

- **NOT AVAILABLE in the current codebase.** There is no registration-only endpoint; any submission executes a backtest.
- To make this option available, a separate freeze-only registration path would have to be implemented and reviewed before it could be authorized. That implementation is explicitly out of scope for Stage 3P.
- If the owner wants registration without execution, that is a request for code changes (Option 3), not an approvable operation today.

### Option 2: Approve one specified backtest execution

- Triggers a single fixed-parameter development-range backtest on the approved configuration via `POST /api/v1/experiments` (which both registers and executes).
- Produces experiment record, run manifest, and evaluation report.
- Requires: all conditions in Section 9 resolved, hypothesis bound, explicit execution authorization.
- Does NOT authorize: validation, OOS, Gate 2, Gate 5, or any subsequent execution.

### Option 3: Do not approve; request changes

- No registration or execution occurs
- Owner provides specific changes to configuration, parameters, interval, or approach
- Changes require new hypothesis version and new experiment definition

---

**Owner decision required. No option has been selected by this document.**

---

**NOT AUTHORIZED — NOT EXECUTED**

*This document is a preparation and preflight artifact. It does not authorize any operation. No experiment, backtest, validation, or OOS execution has occurred. No reserved data has been accessed. No database was started, migrated, or queried.*