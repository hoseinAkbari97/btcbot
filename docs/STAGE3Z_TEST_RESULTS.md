# Stage 3Z — Test Results

## Tests run

| Test file | Tests | Passed | Failed |
| --- | --- | --- | --- |
| `tests/test_experiment_registration.py` | 6 | 6 | 0 |
| `tests/test_stage3q_operational_invariants.py` | 6 | 6 | 0 |

## Registration tests

| Test | Result |
| --- | --- |
| `test_registration_does_not_invoke_runner` | PASSED |
| `test_registration_idempotent` | PASSED |
| `test_registration_missing_source_rejected` | PASSED |
| `test_registration_truncation_rejected` | PASSED |
| `test_execute_registered_denies_by_default` | PASSED |
| `test_registered_not_executed` | PASSED |

## Static checks

| Check | Result |
| --- | --- |
| Ruff | All checks passed |
| MyPy (strict) | No issues |

## Notes

- Tests use ephemeral SQLite; no real persistence.
- No PostgreSQL integration test was run (no real records created).
- Workers: 1 (as required).

Status: ALL CHECKS PASSED.
