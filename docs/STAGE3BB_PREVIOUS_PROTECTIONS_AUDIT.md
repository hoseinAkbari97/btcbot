# Stage 3BB — Previous Protections Audit

## Scope

Independent re-verification that earlier Stage 3AT/3AU/3AV/3AW/3AX/3AZ
protections still hold after the Stage 3BA remediation (HEAD at audit start:
`b89c16625d49ac13e135b4258444cb9eede3fd35`, after final Stage 3BA commit
`f47477a79fd91f7b4d41483bc35256d550f88597`).

## Dedicated Stage 3BB checks

| Protection | Test | Result |
| --- | --- | --- |
| Frozen preregistration/candidate/config hashes unchanged; exact frozen config returned | `test_stage3bb_previous_frozen_hashes_and_config_identity_unchanged` | pass |
| Stage 3AV A1 forged `EvaluationConfig` subclass rejected | `test_stage3bb_previous_config_mutations_and_subclasses_rejected` | pass |
| Stage 3AV A2 frozen field mutations rejected | same | pass |
| Stage 3AT/3AU forbidden periods rejected before file access | `test_stage3bb_previous_forbidden_periods_rejected_before_file_access` | pass |
| Forbidden/outside ranges; synthetic overlap with quarantine/untouched-test; mislabeled synthetic candles | `test_stage3bb_previous_unauthorized_ranges_and_synthetic_overlap_rejected` | pass |
| Authorized two-period entry point threads loaded candles and rejects contradictory candles | `test_stage3bb_previous_authorized_entrypoint_rejects_contradictory_candles` | pass |

Stage 3AV B1/B2/B3 and Stage 3AX R1/R2/R3 regressions are covered by the
existing suites `test_stage3av_independent_audit.py`,
`test_stage3ax_independent_audit.py`, `test_stage3aw_trust_boundary.py`,
`test_stage3ay_remediation.py`, and `test_stage3az_independent_audit.py`, all
executed in the required verification matrix. Stage 3AZ F1/F2/F3 original
exploits were independently re-run with fresh fixtures in this stage's
`test_stage3bb_f1_*`, `test_stage3bb_f2_*`, and `test_stage3bb_f3_*` tests.

## Result

- All prior exploit/protection suites pass (see
  `docs/STAGE3BB_INDEPENDENT_REAUDIT.md` verification matrix).
- No strict xfail was introduced for a prior security regression in this stage.
- Passwords/configuration: no frozen field or candidate source changed.

## Note on the 3BB suite failures

Four new Stage 3BB audit expectation tests fail because the current
implementation accepts the inputs they assert should be rejected (three F2
provenance/OHLC expectations and one F4 gate-report schema expectation). These
are new audit findings, not regressions in earlier protections.
