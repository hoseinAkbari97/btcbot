# Stage 3Z — Constraints

## Strict restrictions (from Stage 3Z spec)

### Allowed:
- Read-only code inspection.
- Read-only PostgreSQL verification.
- Documentation changes.
- Focused tests for any changed audit helper or registration safeguard.
- Keep workers at 1.
- Respect the 4 GiB RAM target and 6 GiB hard ceiling.
- Do not claim runtime verification based only on SQLite fixtures or static configuration.

### Prohibited:
- Making A–E decisions on the owner's behalf.
- Creating a real hypothesis record.
- Registering a real experiment.
- Executing a backtest.
- Running validation or OOS evaluation.
- Accessing reserved data [2024-07-01T00:00:00Z, 2026-09-01T00:00:00Z).
- Modifying imported market data.
- Changing strategy parameters or the proposed hypothesis.
- Weakening authorization gates.
- Starting/stopping unrelated services or modifying unrelated containers.

### If PostgreSQL is unavailable:
- State the limitation. Do not attempt broad environment repair.

## Enforcement

These constraints are documented in the Stage 3Z specification and are
reinforced by the governance audit. Violations would require restarting the
stage from a clean state.

Status: CONSTRAINTS DOCUMENTED.
