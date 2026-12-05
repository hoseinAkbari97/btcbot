# Stage 3R — Owner Decision Package

**STATUS: AWAITING OWNER DECISIONS — NOTHING AUTHORIZED — NOTHING EXECUTED**

This document prepares five **separate** owner decisions. It does not approve a
hypothesis, create a hypothesis record, implement registration-only support,
authorize a backtest, start PostgreSQL, or apply a migration. No hypothesis or
experiment record was created. No market data was read, scanned, decoded or
queried. No persistent service was started, stopped or migrated. No strategy
parameter, cost assumption, threshold or authorization gate was changed.

---

## 0. Verification Basis

| Item | Value |
| --- | --- |
| Repository | `/home/hakbari/projects/btcbot` |
| Branch | `main` |
| Review base HEAD | `852692238a218ee1e758eeef662ef05e3e88e817` |
| `origin/main` at review base | identical to HEAD |
| Worktree at review base | clean |
| Alembic code head | `20261201_0011` (single head) |
| Runtime PostgreSQL revision | not verified — no btcbot PostgreSQL instance is running |
| Stage 3Q final acceptance | `READY WITH CONDITIONS` |
| Stage 3R scope | documentation, code inspection, and synthetic-fixture tests only |

Stage 3R treats the Stage 3P and Stage 3Q conclusions as claims and re-checks
them against the current code. The verification record is in
`docs/STAGE3R_FINAL_REVIEW.md`. This package states the decisions; that review
states what was verified and what remains unverified.

---

## 1. Decision Index

| ID | Decision | Current state | Depends on |
| --- | --- | --- | --- |
| **A** | Approve or reject the proposed hypothesis content | proposed only | none |
| **B** | Authorize creation of the immutable hypothesis record | no record exists | A, E |
| **C** | Decide whether registration-only support is required | not implemented | none |
| **D** | Authorize exactly one fixed research backtest | not authorized | A, B, E, and an explicit `max_candles` |
| **E** | Authorize PostgreSQL startup and migration | service not running | none |

> **No combined approval.** Each decision has its own options and its own
> response line. A reply that approves one item does not approve any other item.
> Do not replace the five answers with a single "approved" checkbox.

---

## A. Hypothesis Approval

### A.1 Question

Does the owner approve the research content of the proposed hypothesis,
including its market substitution, falsification rule, and evaluation intent?

### A.2 Proposed content for approval

| Field | Proposed content |
| --- | --- |
| **H1 (proposed)** | For BTCUSDT on `1h` candles, entering long on a breakout above the prior 20-bar Donchian high and exiting by the existing strategy exit rule produces mean net `R` > 0 after configured fee/spread/slippage/latency costs over the proposed development sample, with enough closed trades to be interpretable. |
| **H0 (proposed)** | Mean net `R` <= 0 after costs; observed performance is indistinguishable from no edge or is worse than flat/random controls under identical assumptions. |
| **Primary metric (proposed)** | Mean net `R` per closed trade after all configured costs, from the reconciled trade ledger. |
| **Falsification (proposed)** | Contradicted if mean net `R` <= 0, break-even cost multiplier <= 1.0, trade count is below the approved interpretability floor, reconciliation fails, or provenance fails. Gross PnL alone is not support. |
| **Proposed interpretability floor** | At least 30 closed trades before any descriptive directional reading. This is a proposed design choice, not an approved sufficiency threshold. |
| **Market** | BTCUSDT. The original Stage 3K hypothesis named BTC/IRT. The Stage 3N substitution to BTCUSDT has not been explicitly approved by the owner. |
| **Status** | Proposed only. No hypothesis record exists. No lifecycle transition has been made. |

### A.3 Criteria requirement

The hypothesis schema requires at least one `Criterion` before a record can be
created. The prior documents do not contain an owner-approved criterion set. A
hypothesis approval therefore also needs a decision on the criterion or criteria
to freeze. Stage 3R does not invent a threshold; the proposed `>= 30` trade
interpretability floor and `mean net R > 0` reading remain proposals until the
owner approves or replaces them.

### A.4 Options

- **A1 — Approve as proposed.** Approve H1, H0, the BTCUSDT substitution, the
  primary metric, the falsification rule, and the proposed criterion basis
  described above.
- **A2 — Approve with changes.** Approve the research direction but specify
  changes to the statement, null hypothesis, market, metric, thresholds, or
  criteria. Changes require a new reviewed hypothesis version before record
  creation.
- **A3 — Reject.** Do not approve the hypothesis. Decisions B and D do not
  become applicable.

### A.5 Effect and limits

Approval under A is **research-content approval only**. It does not create a
hypothesis record, start PostgreSQL, run a migration, register an experiment,
execute a backtest, or authorize validation/OOS access.

**A response:** `A: [ ] A1   [ ] A2 (changes: ______)   [ ] A3`

<!-- APPEND -->
