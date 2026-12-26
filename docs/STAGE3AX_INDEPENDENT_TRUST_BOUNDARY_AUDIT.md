# Stage 3AX Independent Trust-Boundary Audit

## Decision

**CONDITIONAL PASS — SPECIFIC ISSUES REMAIN**

The five Stage 3AV residual defects (`STAGE3AV-A1`, `STAGE3AV-A2`,
`STAGE3AV-B1`, `STAGE3AV-B2`, `STAGE3AV-B3`) were independently reproduced
against new synthetic fixtures and are resolved by the Stage 3AW re-freeze.
However, this adversarial re-audit also identified three additional specific
defects (`STAGE3AX-R1`, `STAGE3AX-R2`, `STAGE3AX-R3`) in the serialized
artifact trust boundary. Historical evaluation, development/validation
backtests, quarantine access, untouched-test access, and Stage 3AY are **not
authorized**.

## Audit target

- Branch: `main`
- Pre-audit HEAD / `origin/main`:
  `95420608cedf068138d07e5d08ddfb79cd335c7a` (Stage 3AW documentation and
  freeze commit)
- Stage 3AW remediation commit:
  `b5c9abb69c11469b8cb8cbbb848afb0cd73b9591`
- Stage 3AP preregistration SHA-256:
  `a63a17f51c5ddd3c10c4380ba1fd61d13a2e03ba3a3358b5fdfc3922d995c484`
- Stage 3AQ candidate SHA-256:
  `6f3635715b4f65362b3019dcd0d22b3d237c121fb8777825eac714b08b40c8a6`
- Frozen evaluation configuration hash:
  `7da3ab21ddb0454fd601d7af19b987db640fc0746cf33c8e38f7ac732b465510`
- New independent suite:
  `backend/tests/test_stage3ax_independent_audit.py` (99 tests: 95 direct
  passes, 4 strict xfails documenting residual findings)
- Suite SHA-256:
  `ad6f47c5466ad4f61575c780b0e264fc39591a2950c57015ba1421e16b543715`

No Stage 3AS source, Stage 3AQ candidate, frozen preregistration, protected
historical artifact, dataset, database, service, or DEMO/LIVE/production state
was modified.

## Trust-boundary design verified

The Stage 3AW unified pipeline order is enforced for
`validate_source_artifact` and `combine_period_results`:

1. exact-type frozen configuration validation (`validate_config` first);
2. artifact provenance/schema validation and complete embedded configuration
   reconstruction;
3. canonical trade/event parsing;
4. duplicate/conflicting trade rejection before counts;
5. frozen split validation and entry-timestamp membership derivation;
6. full execution-event lifecycle reconciliation;
7. derived counts, gates, and reports only after validation.

The forged-subclass test executed 17 public/lower-level entry-point attempts and
confirmed every one raised `FrozenConfigurationError` without invoking any
overridden property, `validate`, `canonical_dict`, `canonical_json`, or
`config_hash` method. Embedding a bad configuration in either source artifact
is rejected before period membership, counts, or gates are derived. A bad
embedded configuration also takes precedence over malformed trade payloads,
confirming fixed validation order.

## Finding A1 — forged EvaluationConfig subclass

- **Original exploit:** a forged `EvaluationConfig` subclass overriding
  `validate`, `canonical_dict`, `canonical_json`, and `config_hash` was accepted
  with altered initial equity and sample floors while publishing the copied
  frozen hash.
- **Independent reproduction:** a new synthetic subclass `Forged` recorded all
  accessor/method calls, supplied `initial_equity=1000000`, relaxed sample
  floors to 1, and was passed to 17 public and lower-level APIs. New synthetic
  4h candles were also passed to `evaluate_candles` with the forged object.
- **Stage 3AW correction:** module-level `validate_config` requires
  `type(config) is EvaluationConfig`, validates every exact frozen field from
  module literals, reconstructs canonical identity without instance overrides,
  and is called first by all public/lower-level entry points.
- **Independent verification:** all 17 attempts raised
  `FrozenConfigurationError`; the call recorder remained empty. All exact-field
  mutation variants (covering all 24 frozen fields, wrong types, and
  out-of-range RAM values) and nested shared-global mutations were rejected.
  Valid serialization round-trip was accepted.
- **Regression test result:** passing (parametrized coverage in
  `test_a1_forged_subclasses_properties_and_side_effects_never_invoked`,
  `test_a1_modified_exact_config_fields_rejected`,
  `test_a1_nested_global_mutation_is_detected`,
  `test_a1_serialization_roundtrip_tampering_rejected`).
- **Residual risk:** arbitrary in-process interpreter monkeypatching after
  validation remains outside the Python trust model.

## Finding A2 — forged embedded artifact configuration

- **Original exploit:** `combine_period_results` accepted source artifacts whose
  serialized embedded configuration fields were changed while the copied
  top-level `config_hash` remained the frozen value.
- **Independent reproduction:** new synthetic artifact pairs were mutated in 14
  ways (initial equity, workers, floors, historical/test flags, cost table,
  split authorization/end boundary, period list, preregistration hash, missing
  field, extra field, and copied top-level hash). Tampering was applied
  separately to development and validation artifacts.
- **Stage 3AW correction:** artifacts contain the complete
  `artifact_config_dict`; `validate_artifact_config` requires the exact field
  set, validates every nested decimal/cost/split/period/authorization value,
  independently reconstructs canonical JSON/hash, compares it with the frozen
  identity, and validates both artifacts before combination.
- **Independent verification:** all embedded-config mutations raised
  `ValueError` or `FrozenConfigurationError`. Both development and validation
  artifacts were validated independently. Nested global mutation was detected.
  Configuration validation occurred before trade-field processing.
- **Regression test result:** passing
  (`test_a2_embedded_config_tampering_rejected_even_with_copied_hash`,
  `test_a2_both_artifacts_validated_before_combination`,
  `test_trust_boundary_rejects_forged_config_before_artifact_trade_fields`).
- **Residual risk:** **STAGE3AX-R1** — a top-level artifact
  `config_hash: null` is accepted because `validate_artifact_config` treats
  `declared_config_hash=None` as absent. The embedded configuration fields are
  still independently validated against the frozen identity, so this does not
  permit altered configuration values, but it violates the strict required
  hash-provenance contract. Strict xfail:
  `test_a2_null_declared_config_hash_must_be_rejected`.

## Additional trust-boundary findings

- **STAGE3AX-R1 (low):** missing/null source-artifact `config_hash` accepted
  while all embedded config fields remain valid.
- **STAGE3AX-R2 (high):** `combine_period_results` consumes unvalidated source
  report claims (`statistics.scenario_summaries`, `statistics.risk_limits_ok`,
  `ledger_audit`, `benchmarks`, `mark_to_market_curve`) in combined gates and
  risk/accounting evidence. Tampered claims are accepted. Strict xfail:
  `test_r2_tampered_source_summaries_must_be_rejected`.
- **STAGE3AX-R3 (high):** trade/event validation does not enforce economic
  signs or ledger/fee/risk identities. Negative quantity and zero-cost
  impossible trades are accepted, and together with forged report claims can
  produce a false all-gates `PASS`. Strict xfails:
  `test_r3_economically_impossible_artifacts_must_not_yield_pass`,
  `test_r3_negative_quantity_trade_must_be_rejected`.

See `docs/STAGE3AX_AUDIT_DECISION.md` for required remediation before any next
stage.

## Regression and safety record

- Targeted required suites (3AS/3AT/3AU/3AV/3AW/3AQ/3AR/3AL/3AM/3AX):
  **445 passed, 4 strict xfailed** under each of
  `PYTHONHASHSEED=0`, `1`, and `999`, single worker.
- Full Stage 3* suites excluding the pre-existing unrelated local
  `test_stage3q_operational_invariants.py` Postgres-port test:
  **503 passed, 4 strict xfailed**.
- Ruff check: passed. Ruff format check: 14 files formatted. Mypy on Stage 3AS:
  `Success: no issues found in 8 source files`.
- Historical OHLCV rows accessed for evaluation: **0**
- Historical candidate evaluations performed: **0**
- Quarantine accessed: **false**
- Untouched-test accessed: **false**
- DEMO/LIVE/production state modified: **false**
- Synthetic fixtures only, workers: **1**, frozen RAM target **4 GB** / hard
  cap **6 GB**.
