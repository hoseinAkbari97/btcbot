# Stage 3W — Owner Decision Resolution & Experiment Readiness Closure

**STATUS: READY FOR OWNER DECISIONS — READ-ONLY AUDIT — NOTHING AUTHORIZED — NOTHING EXECUTED**

This document resolves the open questions from Stage 3V against the actual
implementation and the already-imported PostgreSQL development dataset. It is a
decision package only. It creates no hypothesis record, registers no
experiment, executes no backtest, reads no reserved data, and changes no
authorization gate.

Labels used throughout:

- `VERIFIED` — confirmed against source code, database, or document.
- `RECOMMENDED — NOT APPROVED` — an agent recommendation; not an owner
  decision.
- `OWNER DECISION REQUIRED` — cannot proceed without an explicit owner answer.
- `BLOCKED` — currently impossible under the verified state.
- `NOT EXECUTED` — deliberately not performed.

---

## 1. Verified baseline

| Item | Value | Status |
| --- | --- | --- |
| Repository | `/home/hakbari/projects/btcbot` | VERIFIED |
| Branch | `main` | VERIFIED |
| HEAD | `0d91b9f403ca2475ab98f28adc9f4e2b8b1b7664` | VERIFIED |
| `origin/main` | identical to HEAD | VERIFIED |
| Worktree | clean | VERIFIED |
| Alembic code head | `20261206_0013` (single head) | VERIFIED |
| Runtime PostgreSQL revision | `20261206_0013` | VERIFIED |
| PostgreSQL service | running, healthy (`btcbot-postgres-1`) | VERIFIED |
| Database / user | `btcbot` / `btcbot` | VERIFIED |
| Hypotheses / experiments / backtests | none | VERIFIED |
| Reserved rows stored | 0 | VERIFIED |

No discrepancy with the reported Stage 3V baseline was found.

---

## 2. Source documents read

| Document | Used for |
| --- | --- |
| `docs/STAGE3V_FINAL_ACCEPTANCE.md` | Import/reconciliation evidence, owner decisions |
| `docs/STAGE3V_DATASET_IMPORT_AND_RECONCILIATION.md` | Source identity, gap list, commands |
| `docs/STAGE3R_OWNER_DECISION_PACKAGE.md` | Decisions A–E, dependency graph |
| `docs/STAGE3U_DATA_INTEGRITY_IMPLEMENTATION.md` | Gate order, warm-up, limit semantics |
| `docs/STAGE3U_FINAL_ACCEPTANCE.md` | Stage 3U boundary and non-claims |
| `docs/STAGE3T_DATA_INTEGRITY_AUDIT.md` | Truncation finding, 26,280 count |
| `docs/STAGE3M_STRATEGY_AND_PARAMETER_COMPATIBILITY.md` | Donchian warm-up semantics |
| `docs/STAGE3K_FIRST_EXPERIMENT_PROPOSAL.md` | Proposed configuration |
| `docs/STAGE3N_EXPERIMENT_PREFLIGHT.md` | Preflight expectations |

Code inspected: `backend/app/services/backtest/runner.py`,
`backend/app/services/data_integrity/preflight.py`,
`backend/app/services/data_integrity/policy.py`,
`backend/app/services/experiment/service.py`,
`backend/app/services/provenance/source.py`,
`backend/app/services/backtest/baselines.py`,
`backend/app/services/backtest/engine.py`.

---

## 3. Stage 3V import and reconciliation status

VERIFIED against the running PostgreSQL instance:

| Item | Value |
| --- | --- |
| Source ID | `40170187-3205-4609-819e-4b02ad467a7c` |
| Source name | `dataset_file:BTCUSDT-1h-20210101-20260901.json` |
| Source `provider_type` | `dataset_file` |
| Source enabled | true |
| Dataset file SHA-256 (stored) | `52e9ce9b8924bbcb9ed9c69a25017ec5547f7dce6dc79fd70657d9cc7ea8fe69` |
| First ingestion ID | `4dc31910-9e3a-44df-b396-ba2f4348c13e` |
| Idempotent re-run ID | `77955dfa-c43c-4641-aeed-0e70cffe8178` |
| Importer version | `3v.1` |
| Report `import_kind` | `dataset_file` |
| Report `reconciliation_status` | `passed_with_gaps` |
| Report `passed` | `false` |
| Stored rows (development) | 30,634 |
| Distinct open times | 30,634 |
| Missing intervals | 14 (7 gaps) |
| Duplicate open times | 0 |
| Reserved rows stored | 0 |
| Content fingerprint (`3h.1`) | `4686678701372973a2a20640e8dc4b4dacc5d03e3381560d79928ea11945d98f` |
| Independent PostgreSQL row digest | `05447e9018af5102ffd8ed9f303e442e` |

Limitations (VERIFIED, not waived):

1. The report is `passed = false`. `resolve_ingestion_identity` requires
   `report.passed` to be true, so the pinned ingestion **cannot currently
   resolve** and the experiment path refuses it. This is the intended
   fail-closed behaviour, not a bug.
2. The preflight treats any gap as a failure (`no_missing_intervals` check).
   The 14 missing bars therefore block the proposed experiment even if the
   ingestion identity were resolved.
3. Reconciliation proves the database matches the file, not that the file
   matches Binance.

---

## 4. Exact details of the 14 missing bars

VERIFIED by read-only query against the imported development rows. All 14 fall
inside the proposed experiment interval `[2021-01-01T00:00:00Z,
2024-01-01T00:00:00Z)` and inside the authorized development interval. None
is in the reserved interval. None is at the lower or upper boundary of the
proposed interval. None overlaps a warm-up prefix because no warm-up is
currently declared (`warmup_bars = 0`).

| # | Missing bar (UTC) | Gap size | Consecutive? | Inside proposed interval? |
| --- | --- | --- | --- | --- |
| 1 | `2021-02-11T04:00:00Z` | 1 bar | isolated (single) | yes |
| 2 | `2021-03-06T02:00:00Z` | 1 bar | isolated | yes |
| 3 | `2021-04-20T02:00:00Z` | 2 bars | consecutive with #4 | yes |
| 4 | `2021-04-20T03:00:00Z` | 2 bars | consecutive with #3 | yes |
| 5 | `2021-04-25T05:00:00Z` | 3 bars | consecutive with #6, #7 | yes |
| 6 | `2021-04-25T06:00:00Z` | 3 bars | consecutive with #5, #7 | yes |
| 7 | `2021-04-25T07:00:00Z` | 3 bars | consecutive with #5, #6 | yes |
| 8 | `2021-08-13T02:00:00Z` | 4 bars | consecutive with #9–#11 | yes |
| 9 | `2021-08-13T03:00:00Z` | 4 bars | consecutive with #8, #10, #11 | yes |
| 10 | `2021-08-13T04:00:00Z` | 4 bars | consecutive with #8, #9, #11 | yes |
| 11 | `2021-08-13T05:00:00Z` | 4 bars | consecutive with #8–#10 | yes |
| 12 | `2021-09-29T07:00:00Z` | 2 bars | consecutive with #13 | yes |
| 13 | `2021-09-29T08:00:00Z` | 2 bars | consecutive with #12 | yes |
| 14 | `2023-03-24T13:00:00Z` | 1 bar | isolated | yes |

### 4.1 Effect on the strategy

VERIFIED from `backend/app/services/backtest/baselines.py`:

- `DonchianBreakoutStrategy.__call__` returns `HOLD` until
  `len(history) >= lookback + 1` = 21 bars.
- Entry uses the highest high of the previous 20 bars; exit uses the lowest
  low of the previous 10 bars.
- The strategy is index-based: it counts bars, not wall-clock hours. A missing
  bar does not by itself raise an error; the strategy simply sees the next
  available bar as the next index.
- A 1–4 bar gap can skip a potential breakout or exit that would have occurred
  on the missing bar, and it slightly shortens the effective lookback window
  around the gap (the 20-bar channel is taken from whatever bars exist).
- No gap touches the first 21 bars of the interval, so the initial warm-up is
  unaffected.

### 4.2 Effect on the engine

VERIFIED from `backend/app/services/backtest/engine.py`:

- The engine iterates bars in order, marks to market on each bar's close, and
  force-liquidates any open position at the final bar (`end_of_data`).
- A gap does not crash the engine. The equity curve has one point per stored
  bar; a missing bar produces no point, so the curve is slightly shorter than a
  complete series.
- `sample_span_seconds` (used for annualisation) is derived from the first and
  last close times, which span the gaps as elapsed wall-clock time. Annualised
  statistics are therefore not artificially inflated by the gaps, but the bar
  count is lower than the nominal interval.
- Average holding time and time-in-market are computed from persisted trade
  timestamps, not bar indices, so they are unaffected by missing bars except
  through trade timing.

### 4.3 Effect on statistical validity

- 14 missing bars out of 26,280 expected = 0.053% of the series. The sample
  size loss is negligible for point estimates but the gaps are clustered in
  early 2021 and one in 2023.
- The main risk is not sample size but **unobserved price action**: a breakout
  or stop-out that occurred on a missing bar is invisible, so the trade ledger
  may omit a trade or record a different entry/exit.
- Because the gaps are short (1–4 hours) and the strategy's holding period is
  typically longer than a few bars, the probability of a missed decisive bar is
  low but not zero. This cannot be quantified from the available data.

---

## 5. Gap-policy alternatives

### Option A — Strict completeness

- Reject the dataset until every missing bar is recovered from an authoritative
  source (Binance).
- No code change to the gates; they already enforce this.
- **Implications:** keeps the fail-closed design and the strongest data-integrity
  claim. Blocks the first experiment until the 14 bars are sourced, which may be
  impossible or require a new authorized data-access step. Sample size and
  interval unchanged if recovered.
- **Status:** available today; no implementation needed.

### Option B — Explicit gap tolerance

- Permit the 14 documented gaps only, with an explicit allow-list and a gate
  change so that `passed_with_gaps` becomes an acceptable ingestion status and
  the preflight accepts gaps that are on the allow-list.
- **Implications:** preserves the pre-registered 3-year interval (26,266 stored
  bars) and avoids a parameter change. Requires (a) owner documentation that
  each gap is a legitimate exchange outage, (b) a reviewed code change to
  `resolve_ingestion_identity` and `run_preflight`, and (c) a new
  `report.passed` semantics or a separate "approved gaps" field. The engine
  already handles gaps by index, so no engine change is needed, but the
  integrity claim weakens from "complete" to "complete except for 14 documented
  outages."
- **Status:** RECOMMENDED — NOT APPROVED. Requires owner approval of the
  documentation and the code change.

### Option C — Contiguous subperiod

- Restrict the experiment to a gap-free sub-interval, e.g.
  `[2021-09-29T09:00:00Z, 2023-03-24T12:00:00Z)` (~12,600 bars, ~1.5
  years) or `[2023-03-24T14:00:00Z, 2024-01-01T00:00:00Z)` (~6,600 bars).
- No gate change needed; the existing gates pass on a clean window.
- **Implications:** smallest code change (none) but changes the hypothesis
  interval, which is a D2 modification, and roughly halves the sample. The
  largest contiguous block (~1.5 years) is still large enough for a first
  experiment but materially weaker than 3 years.
- **Status:** available today; requires owner approval of the new interval.

### Recommendation

**RECOMMENDED — NOT APPROVED: Option B**, because it is the only option that
keeps the pre-registered 3-year interval and full sample size while still
making every gap explicit and auditable. Option A is the strictest and is
acceptable if the owner prefers no relaxation. Option C is the
zero-implementation alternative if the owner does not want a gate change.

The recommendation is not an approval. It becomes applicable only if the owner
explicitly approves (i) the documentation of each of the 14 bars as a
legitimate outage, and (ii) the reviewed gate change.

---

## 6. Warm-up semantics and recommendation

VERIFIED against `backend/app/services/backtest/baselines.py`,
`backend/app/services/backtest/runner.py`, `backend/app/services/experiment/service.py`,
and `backend/app/services/data_integrity/policy.py`:

1. **Does the runner load candles before the measured interval?** Yes, when
   `warmup_bars > 0`: `load_experiment_selection` requests
   `[warmup_start, end)` and counts bars with `open_time < start` as warm-up.
   With `warmup_bars = 0` it requests only `[start, end)`.
2. **Does the strategy initialise rolling windows using those candles?** The
   Donchian strategy uses `context.history`, which for bar `i` is
   `candles[:i+1]`. It returns `HOLD` until `len(history) >= lookback + 1`
   = 21 bars. There is no separate capability-declared warm-up; the strategy
   handles its own.
3. **Are warm-up candles excluded from measured performance?** No. The simple
   development path does not exclude a warm-up window from the equity curve or
   `bars_processed`. A `warmup_bars > 0` selection includes those bars in the
   loaded series and the engine marks to market on every bar, including warm-up
   bars. The preflight counts them separately but the engine does not drop them.
4. **Is `warmup_bars = 0` safe under the actual implementation?** Yes. The
   strategy warms up on the first 20 in-window bars and emits `HOLD`; no trade
   is opened until bar 21. No boundary is crossed. The first 20 bars contribute
   flat equity but no trade. This is safe but means the de-facto 20-bar
   warm-up is inside the measured interval and counted in `bars_processed`.
5. **Do the 14 missing bars overlap any required warm-up period?** No. With
   `warmup_bars = 0` there is no warm-up prefix. With `warmup_bars = 20` the
   prefix would be `2020-12-31T04:00:00Z .. 2021-01-01T00:00:00Z`, entirely
   before the development lower bound, which the policy refuses.

### 6.1 Boundary arithmetic

- `warmup_bars = 20` ⇒ `warmup_start = 2021-01-01T00:00:00Z − 20h =
  2020-12-31T04:00:00Z`, which is before `2021-01-01T00:00:00Z`. The policy
  raises `DataPolicyError("warm-up interval starts before the authorized
  development interval")`.
- To use `warmup_bars = 20` legally the owner must authorise a later start,
  e.g. `start = 2021-01-02T00:00:00Z` gives `warmup_start =
  2021-01-01T04:00:00Z`, inside development. That changes the interval by
  24 hours (24 bars, 0.09% of the sample) and is a D2 modification.
- `warmup_bars = 0` keeps the interval exactly as pre-registered.

### 6.2 Recommendation

**RECOMMENDED — NOT APPROVED: `warmup_bars = 0`** with the explicit acceptance
that the strategy's first 20 in-window bars are non-trading warm-up included in
measured performance. This is the minimum safe configuration supported by the
implementation and available data, and it requires no policy or interval change.

Alternative, also NOT APPROVED: `warmup_bars = 20` with
`start = 2021-01-02T00:00:00Z`, which makes the warm-up an explicit, separately
counted prefix at the cost of 24 bars and a D2 interval change. The owner may
prefer this for cleaner attribution.

---

## 7. `max_candles` analysis

VERIFIED independently:

| Question | Finding |
| --- | --- |
| Exact expected hourly observations in `[2021-01-01, 2024-01-01)` | **26,280** (3 years × 365 days × 24, no leap day in 2021–2023) |
| Stored bars in that interval | **26,266** (14 missing) |
| Is the limit applied before or after interval filtering? | After. `load_experiment_selection` filters `[warmup_start, end)` first, then requests `warmup_bars + max_candles + 1` rows and rejects overflow. |
| Do warm-up candles count against `max_candles`? | No. They use a separate `warmup_bars` budget (`maximum_rows = warmup_bars + max_candles`). |
| Does truncation affect the beginning or the end? | The Stage 3U loader rejects overflow instead of truncating (verified in `tests/test_data_integrity_selection.py`). The legacy helper truncated the beginning; it is no longer on the experiment path. |
| Does the manifest record the exact consumed population? | Yes — `market.data_integrity.preflight` records `max_candles`, `warmup_bars`, `warmup_count`, `evaluation_count`, `expected_total_count`, `observed_total_count`, first/last open time, duplicate count and the consumed fingerprint. |
| Is a limit smaller than the required population rejected or silently accepted? | Rejected (`CandleLimitExceeded`, "refusing to truncate the window"). |
| Schema bounds | `100`–`100,000` (`ExperimentSubmission.max_candles`). |

### 7.1 Recommendation

**RECOMMENDED — NOT APPROVED: `max_candles = 26,280`.**

Rationale: it covers the complete expected population (26,280) with headroom for
the 14 missing bars if they are later recovered under Option A, and it matches
the expected count so that a future full-interval run with all bars present
passes the preflight without a limit change. It is far above the default 5,000
that would otherwise be silently (now loudly) insufficient.

With `warmup_bars = 0` and the current stored population (26,266), a value of
26,266 would also pass today; 26,280 is preferred so the value does not need
to change if the gaps are filled.

---

## 8. Status of decisions A–E

| Decision | Question | Status | Evidence |
| --- | --- | --- | --- |
| A | Has the proposed research hypothesis been explicitly approved? | **BLOCKED — NOT APPROVED** | No hypothesis record exists. BTC/IRT → BTCUSDT substitution not approved. Criteria not approved. |
| B | Has creation of an immutable hypothesis record/version been approved? | **BLOCKED — NOT APPROVED** | Depends on A and E. No record exists. |
| C | Is registration-only support required before execution? | **OWNER DECISION REQUIRED** | Not implemented. Owner must choose C1/C2/C3. |
| D | Has execution of the proposed development backtest been explicitly authorized? | **BLOCKED — NOT APPROVED** | Depends on A, B, E, explicit `max_candles`, and verified data presence. None resolved. |
| E | Have PostgreSQL startup/migration and runtime verification been authorized and completed? | **VERIFIED — COMPLETED** | Postgres running and migrated to `20261206_0013` (Stage 3V). No destructive action. |

Distinguish: E is the only decision with VERIFIED completion. A, B, D are
BLOCKED because their preconditions are unmet. C is an independent owner
choice.

---

## 9. Recommended decisions (all NOT APPROVED)

| # | Decision | Recommended value | Evidence basis | Consequence if approved |
| --- | --- | --- | --- | --- |
| 1 | Gap policy | Option B (documented 14-bar tolerance) | §4, §5 | Keeps 3-year interval; requires reviewed gate change. |
| 2 | Warm-up | `warmup_bars = 0` | §6 | No boundary crossing; de-facto 20-bar internal warm-up counted in performance. |
| 3 | Candle limit | `max_candles = 26,280` | §7 | Covers full expected population; overflow still rejected. |
| 4 | Hypothesis content (A) | A1 as proposed, or A2 with changes | `STAGE3R_OWNER_DECISION_PACKAGE.md` §A | Unblocks B. |
| 5 | Record creation (B) | B1 after A and E | `STAGE3R_OWNER_DECISION_PACKAGE.md` §B | Creates one immutable record; no execution. |
| 6 | Registration-only (C) | C1 (accept current model) | `STAGE3R_OWNER_DECISION_PACKAGE.md` §C | No new implementation; D uses execute-on-submit. |
| 7 | Backtest execution (D) | D1 with `max_candles = 26,280` | `STAGE3R_OWNER_DECISION_PACKAGE.md` §D | One research backtest only. |
| 8 | PostgreSQL (E) | Already completed (E2-equivalent) | §1 | No action needed. |

None of these is approved by this document.

---

## 10. Decisions requiring explicit owner approval

1. **Gap policy** — Option A, B, or C (§5). If B, also approve the
   documentation of each of the 14 bars and the reviewed gate change.
2. **Warm-up** — `warmup_bars = 0` or `20` with a later start (§6).
3. **Candle limit** — `max_candles` value (recommended 26,280) (§7).
4. **Decision A** — hypothesis content approval (A1/A2/A3).
5. **Decision B** — hypothesis record creation (B1/B2/B3).
6. **Decision C** — registration-only (C1/C2/C3).
7. **Decision D** — backtest execution (D1/D2/D3), with explicit
   `max_candles`.

A reply that only says "approved" or "proceed" does not resolve these and must
not be treated as authorization.

---

## 11. Explicit restrictions (remain in force)

None of the above decisions, if approved, authorizes any of:

- validation, walk-forward, temporal validation, OOS, Gate 2, or Gate 5;
- access to the reserved interval `[2024-07-01T00:00:00Z, 2026-09-01T00:00:00Z)`;
- reading, scanning, decoding or querying market data beyond the bounded run
  explicitly authorized under D;
- optimization, parameter search, automated discovery or ML-based selection;
- a second backtest, a replay, a batch or a comparison run;
- paper trading, live trading, exchange connectivity or order submission;
- changing strategy parameters, cost assumptions, thresholds, authorization
  gates or governance requirements;
- claiming profitability, edge, robustness or deployment readiness.

The research-only authorization gate remains deny-by-default.

---

## 12. Non-claims

- This document does not approve any decision.
- The 14 missing bars were not waived, filled, interpolated or removed.
- The recommended `max_candles` and `warmup_bars` are not owner-approved.
- Synthetic tests are evidence about control logic, not market data.
- No hypothesis, experiment, backtest, validation/OOS, or reserved-data access
  occurred during Stage 3W.
