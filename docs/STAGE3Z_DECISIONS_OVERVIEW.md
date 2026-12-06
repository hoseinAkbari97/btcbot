# Stage 3Z — Decisions Overview

## The Five Independent Decisions

| # | Decision | Label | What it Approves |
|---|---|---|---|
| A | Hypothesis approval | `APPROVE` / `REJECT` / `NEEDS REVISION` | The exact hypothesis statement. |
| B | Immutable hypothesis record creation | `APPROVE` / `REJECT` / `NEEDS REVISION` | Creating version 1 hypothesis record. |
| C | Missing-bar policy | `C-strict` / `C-subperiod` / `C-tolerance` / `C-reject` | Gap handling policy. |
| D | Registration-only authorization | `D1` / `D2` / `D3` | Register experiment in `REGISTERED` state. |
| E | Backtest execution authorization | `E1` / `E2` / `E3` | Execute one backtest. |

## Key Properties

- **Independence**: Approving one does not approve any other.
- **Sequentiality**: B requires A; D requires A, B, C; E requires A, B, C, D.
- **Completeness**: All five must be completed before any real records are created.
- **Transparency**: Each decision has APPROVE, REJECT, and NEEDS REVISION options.

## Decision Flow

```
Owner reviews decision form → Completes all five decisions → Agent records decisions
→ If A–D approved: hypothesis + experiment registered → If E approved: execution authorized
```

## Status

All documentation is complete. Owner action is pending.
