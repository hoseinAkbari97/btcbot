# Stage 3AA — Delegated Owner Decisions

**Version:** 3AA.0 — 2026-12-07 — fingerprint: pending

This document records the five delegated Stage 3Z decisions made by the owner on 2026-12-07,
as requested in the governance framework. These decisions authorize the creation of an immutable
hypothesis record and the registration of a single experiment in REGISTERED state without
execution.

---

## 1. Delegated Decision Authority

The owner has explicitly delegated the five Stage 3Z decisions (A–E) to the coding agent,
with the request that these decisions be implemented as recorded below. No decision is made
independently by the coding agent; each is sourced from the owner's instruction.

### Decision A — Hypothesis approval
- **Verdict:** **APPROVE**
- **Scope and conditions:** Approve the exact proposed hypothesis as a research question
  to be tested, not as a claim that the strategy is profitable.
- **Source:** Owner's explicit instruction, delegated to the assistant on 2026-12-07.

### Decision B — Immutable hypothesis record creation
- **Verdict:** **APPROVE**
- **Scope and conditions:** Create one immutable hypothesis record/version containing the
  approved hypothesis. The record receives version 1, a stable `hy_<fingerprint[:32]>` ID,
  and a definition fingerprint. No registration or execution is authorized.
- **Source:** Owner's explicit instruction, delegated to the assistant on 2026-12-07.

### Decision C — Missing-bar policy
- **Verdict:** **APPROVE — CONDITIONAL**
- **Scope and conditions:** Approve Option B only: tolerate the 14 specifically documented
  missing bars, never arbitrary or newly introduced gaps. All known gaps must be visible in
  provenance. The strategy and engine must safely handle them; unexpected gaps must fail closed.
- **Source:** Owner's explicit instruction, delegated to the assistant on 2026-12-07.

### Decision D — Registration-only workflow
- **Verdict:** **APPROVE**
- **Scope and conditions:** Create one immutable experiment definition in `REGISTERED` state.
  Registration must not execute a backtest or invoke evaluation/validation.
- **Source:** Owner's explicit instruction, delegated to the assistant on 2026-12-07.

### Decision E — Backtest execution
- **Verdict:** **NOT APPROVED**
- **Scope and conditions:** Do not execute the experiment. A separate future authorization
  is required. Decision E remains **NOT APPROVED** throughout this stage.
- **Source:** Owner's explicit instruction, delegated to the assistant on 2026-12-07.

---

## 2. Important Distinction

A–D approval authorizes creation of the hypothesis record and registration of the experiment
only. It does **not** authorize backtest execution, validation, OOS evaluation, paper trading,
or live trading.

---

## 3. Recorded Decisions Summary

| Decision | Verdict | Source |
|----------|---------|--------|
| A — Hypothesis approval | APPROVE | Owner instruction 2026-12-07 |
| B — Immutable hypothesis record creation | APPROVE | Owner instruction 2026-12-07 |
| C — Missing-bar policy | APPROVE — CONDITIONAL | Owner instruction 2026-12-07 |
| D — Registration-only authorization | APPROVE | Owner instruction 2026-12-07 |
| E — Backtest execution authorization | NOT APPROVED | Owner instruction 2026-12-07 |

---

## 4. Technical Safeguards

- No backtest execution is authorized by these decisions.
- No evaluation or validation service is invoked.
- No reserved data `[2024-07-01T00:00:00Z, 2026-09-01T00:00:00Z)` is accessed.
- The experiment remains in `REGISTERED` state with `backtest_run_id=None` and
  `evaluation_report_id=None`.
- `execute_registered()` remains deny-by-default.
- The 14 documented missing bars are the only gaps covered by decision C.
- Warm-up: `warmup_bars = 0`; candle limit: `max_candles = 26,280`.
- Hypothesis text is preserved exactly as approved; no modifications.

---

## 5. Next Steps

After these decisions are recorded, the coding agent will:

1. Create the immutable hypothesis record with the approved text.
2. Register exactly one experiment definition in `REGISTERED` state.
3. Create the remaining Stage 3AA documentation files.
4. Verify that no execution has occurred.
5. Document all findings in `docs/STAGE3AA_FINAL_ACCEPTANCE.md`.

**Stop after Stage 3AA. The next stage must be a separate execution-authorization review.**