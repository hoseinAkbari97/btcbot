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

<!-- APPEND -->
