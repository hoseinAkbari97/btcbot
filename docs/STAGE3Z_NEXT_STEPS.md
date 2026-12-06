# Stage 3Z — Next Steps for Owner

## Required actions

The owner must complete the following steps to proceed:

### 1. Review the decision form

Read `docs/STAGE3Z_OWNER_DECISION_FORM.md` in full.

### 2. Complete all five decisions

For each decision, respond with one of:
- `APPROVE`
- `REJECT`
- `NEEDS REVISION` (with specified changes)

### 3. Submit the completed form

Provide the completed decision form to the agent. The agent will:

- Record the decisions.
- Recompute the package fingerprint.
- If A–D are approved, create the hypothesis record and register the experiment
  in `REGISTERED` state.
- If E is approved, authorize backtest execution in a future stage.

### 4. Await confirmation

The agent will confirm when all decisions are recorded and the system state is
updated.

## Decision quick reference

| Decision | What it approves |
| --- | --- |
| A | Hypothesis approval (the exact hypothesis statement). |
| B | Immutable hypothesis record creation (v1, fingerprint). |
| C | Missing-bar policy (gap handling). |
| D | Registration-only authorization (REGISTERED state). |
| E | Backtest execution authorization (future). |

## After approval

- If A–D approved: hypothesis + experiment registered, READY FOR E.
- If E approved: one backtest execution authorized (future stage).
- If any decision is REJECTED or NEEDS REVISION: the agent will record the
  rejection and specify what changes are needed.

## Contact

Provide the completed decision form to the agent. No other action is required.

Status: OWNER ACTION PENDING.
