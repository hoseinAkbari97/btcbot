# Stage 3Z — Frequently Asked Questions

## Q: Why can't the agent just run the experiment?

A: The agent cannot make owner decisions. Decisions A–E require explicit
owner approval. Technical readiness is not owner approval.

## Q: What happens if I approve all five decisions?

A: If A–D are approved, the hypothesis record is created and the experiment is
registered in `REGISTERED` state. If E is also approved, a future stage may
authorize backtest execution. No backtest runs in Stage 3Z.

## Q: Can I approve only some decisions?

A: Yes. Each decision is independent. You can approve A and C but reject B,
for example. The agent will respect your decisions and proceed accordingly.

## Q: What is the difference between registration and execution?

A: Registration creates an immutable experiment definition in `REGISTERED`
state. It does not execute the backtest. Execution is a separate, explicit
action that requires its own authorization (decision E).

## Q: What if I want to change a parameter?

A: Respond with `NEEDS REVISION` for the relevant decision and specify the
changes. The agent will update the configuration and resubmit for approval.

## Q: Is the 14-bar gap policy safe?

A: Option B (documented tolerance) is BLOCKED because the current gate
rejects all gaps. Options A (strict completeness) and C (contiguous
subperiod) are available alternatives.

## Q: What does "fingerprint" mean?

A: A fingerprint is a cryptographic hash (SHA-256) of the exact configuration,
dataset, or hypothesis. It ensures immutability and traceability.

## Q: How do I know no real records were created?

A: The agent verified: 0 hypotheses, 0 experiments, 0 backtests, 0 reserved
rows in PostgreSQL. All tests use ephemeral SQLite.

Status: FAQ COMPLETE.
