# Stage 3AV Independent Audit Decision

## Final decision

**CONDITIONAL PASS — SPECIFIC ISSUES REMAIN**

## Basis

The Stage 3AU remediation successfully blocks the original three Stage 3AT
exploits through the ordinary public paths, preserves the frozen preregistration
and summary economic configuration, and fully resolves Finding C. Independent
synthetic regression testing confirms accounting, execution, statistics, gates,
period isolation, and determinism.

However, adversarial re-audit reproduced specific remaining validation defects
in Findings A and B:

| ID | Finding | Verified residual defect | Strict xfail regression |
| --- | --- | --- | --- |
| A1 | A | Forged `EvaluationConfig` subclass overriding identity methods accepted with altered initial equity/floors while reporting frozen hash | `test_residual_finding_a_forged_configuration_object_with_copied_hash` |
| A2 | A | `combine_period_results` ignores altered embedded source-artifact config fields when copied `config_hash` is unchanged | `test_residual_finding_a_serialized_artifact_config_mutation_rejected` |
| B1 | B | Semantically duplicate trade rows with equivalent decimal text formatting are counted separately | `test_residual_finding_b_formatting_variant_duplicate_inflates_count` |
| B2 | B | Arbitrary adjacent split metadata and fabricated `validation` label accepted; fabricated 60/20/8 artifacts can yield G2 PASS | `test_residual_finding_b_fabricated_split_and_validation_label_rejected` |
| B3 | B | Injected trades contradicting recorded `entry_skipped` events are accepted and counted | `test_residual_finding_b_injected_trade_contradicting_skipped_event_rejected` |

Because these defects mean frozen configuration and sample-size derivation are
not yet fully enforceable against modified Python objects or serialized
artifacts, the audit cannot issue an unqualified PASS and cannot treat the
harness as safe for historical evaluation until they are corrected and
re-audited. The original exploits on ordinary inputs are resolved and no
regression defect was found in the economic/accounting engine, so the result is
a conditional pass rather than a failure of the existing harness behavior.

## Verification summary

- Stage 3AV independent suite: 58 tests — 53 passed, 5 strict xfailed (all five
  xfails are the documented residuals above).
- Combined Stage 3AS/3AT/3AU/3AQ/3AR/3AV plus protected Stage 3AL/3AM suites:
  **299 passed, 5 xfailed** under `PYTHONHASHSEED=0`, `1`, and `999`, single
  worker.
- Ruff check, Ruff format check, and mypy on Stage 3AS: all passed.
- Preregistration SHA-256 unchanged:
  `a63a17f51c5ddd3c10c4380ba1fd61d13a2e03ba3a3358b5fdfc3922d995c484`.
- Frozen configuration hash unchanged:
  `7da3ab21ddb0454fd601d7af19b987db640fc0746cf33c8e38f7ac732b465510`.
- Stage 3AQ candidate and protected historical artifacts unchanged.

## Required remediation before any historical evaluation

1. Enforce frozen configuration identity without trusting overridable instance
   methods (A1).
2. Validate embedded source-artifact configuration fields against the frozen
   canonical identity in `combine_period_results` (A2).
3. Canonicalize trade signatures for duplicate detection (B1).
4. Enforce authoritative frozen split boundaries/labels/bar metadata when
   combining artifacts (B2).
5. Cross-check serialized events against trades and reject contradictory
   skipped/injected trade artifacts (B3).
6. Promote the five strict xfail tests, re-freeze under an isolated remediation
   stage, and obtain a fresh independent re-audit.

## Authorization and safety status

- Historical evaluation authorized: **false**
- Development/validation historical backtest authorized: **false**
- Quarantine access: **false**
- Untouched-test access: **false**
- Historical OHLCV rows accessed for evaluation: **0**
- Historical candidate evaluations: **0**
- Historical trade counts/performance calculated: **none**
- Stage 3AW started: **false**

This decision does not itself authorize any backtest.
