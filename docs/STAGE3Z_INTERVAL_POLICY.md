# Stage 3Z — Interval Policy Verification

## Measured interval

`[2021-01-01T00:00:00Z, 2024-01-01T00:00:00Z)`

## Validation

`validate_interval_policy()` checks the measured interval against the frozen
policy. The interval must:

1. Start no earlier than the development data boundary (2021-01-01).
2. End before the reserved interval start (2024-07-01).
3. Be within the available development data range.
4. Not cross into the reserved interval `[2024-07-01, 2026-09-01)`.

## Reserved interval

`[2024-07-01T00:00:00Z, 2026-09-01T00:00:00Z)` — strictly excluded.

No data from the reserved interval may be read, fingerprinted, or used in any
experiment.

## Verification

- Proposed interval `[2021-01-01, 2024-01-01)` is within the development range.
- Proposed interval ends before the reserved interval start (2024-07-01).
- No reserved data is accessed.
- `validate_interval_policy()` is called during registration.

Status: VERIFIED.
