# Stage 3AX Audit Decision

## Final decision

**CONDITIONAL PASS — SPECIFIC ISSUES REMAIN**

The Stage 3AW re-frozen evaluation harness independently blocks all five Stage
3AV residual exploits on new synthetic fixtures and satisfies the frozen
configuration, trade/event reconciliation, period/sample, forbidden-data
boundary, gate, accounting, and determinism checks that were tested. However,
independent adversarial re-audit found three additional serialized-artifact
trust-boundary defects, including two that can contribute to a false all-gates
PASS. The harness is therefore **not authorized for historical or
development/validation evaluation** and is not yet an unqualified PASS.

## Audit baseline and preserved provenance

- Pre-audit HEAD and `origin/main` before this audit:
  `95420608cedf068138d07e5d08ddfb79cd335c7a`
- Stage 3AW remediation commit:
  `b5c9abb69c11469b8cb8cbbb848afb0cd73b9591`
- Stage 3AP preregistration SHA-256:
  `a63a17f51c5ddd3c10c4380ba1fd61d13a2e03ba3a3358b5fdfc3922d995c484`
  (unchanged)
- Stage 3AQ candidate SHA-256:
  `6f3635715b4f65362b3019dcd0d22b3d237c121fb8777825eac714b08b40c8a6`
  (unchanged)
- Stage 3AS frozen configuration hash:
  `7da3ab21ddb0454fd601d7af19b987db640fc0746cf33c8e38f7ac732b465510`
  (unchanged)
- Protected Stage 3AR audit SHA-256:
  `5b7e4fbeae5ab420dbc5fbb7e9b589c0a30adf1462dd604602e0cea45189343a`
- Protected Stage 3AT audit SHA-256:
  `ad25f2d34b74c8f28f254fa96d319902373953a89668dfdff7077bdba7e19931`
- Protected Stage 3AV audit SHA-256:
  `9cac84f4eff3a5f25d263a76fbf412c98df264d54c71ac8621f797a229ac0d9b`
- Protected Stage 3AU remediation manifest SHA-256:
  `963b7f9683757a72a270d0124b0a6355cc08addd0aa31e26b5c41ef106a1ae35`
- Protected Stage 3AS harness manifest SHA-256:
  `be42e50e5277dcc91f56ade330e15361bdb1c5c5e78c5cd10d85e5b7f2a61151`
- Protected Stage 3AW remediation manifest SHA-256:
  `69ecacd230374f6d5f8a1ed1eeaf2a90dd29b13b81ad8957bb3fb245883a0d33`

No Stage 3AS source file, Stage 3AQ candidate, preregistration, dataset, frozen
threshold, strategy logic, cost, sample floor, split, gate, benchmark
definition, database, service, or DEMO/LIVE/production state was modified.
Only the new Stage 3AX audit test, documentation, audit JSON, and checksums
were added.

## Five Stage 3AV findings — independent verification

| ID | Original exploit | Independent reproduction | Stage 3AW correction | Independent verification | Regression test result | Residual risk |
| --- | --- | --- | --- | --- | --- | --- |
| **STAGE3AV-A1** | Forged `EvaluationConfig` subclass overrode validation/identity methods, altering equity/floors while publishing copied frozen hash. | New `Forged` subclass with call recorder and altered fields passed to 17 public/lower-level APIs and fresh synthetic evaluation. | Exact-type module-level `validate_config`; frozen literal field validation; module-level canonical hash; validate-first in every entry point; nested-global detection. | All 17 attempts raised `FrozenConfigurationError`; zero override/property invocations; all 24 frozen fields' mutation variants and nested-global mutations rejected. | **PASS** — `test_a1_forged_subclasses_properties_and_side_effects_never_invoked`, `test_a1_modified_exact_config_fields_rejected`, `test_a1_nested_global_mutation_is_detected`. | In-process Python monkeypatching after validation is outside threat model. |
| **STAGE3AV-A2** | `combine_period_results` accepted modified embedded artifact config fields with copied top-level hash. | 14 embedded-config mutations applied to new synthetic development/validation artifact pairs; both sides tested. | Complete embedded config emitted; exact field/type/nested-value validation; independent canonical identity reconstruction; both artifacts validated before combining. | All 14 mutations raised `ValueError`/`FrozenConfigurationError`; validation occurred before trade checks; valid round-trip accepted. | **PASS** — `test_a2_embedded_config_tampering_rejected_even_with_copied_hash`, `test_a2_both_artifacts_validated_before_combination`, `test_trust_boundary_rejects_forged_config_before_artifact_trade_fields`. | **STAGE3AX-R1 (low):** top-level `config_hash: null` accepted; embedded config still frozen. |
| **STAGE3AV-B1** | Formatting-variant duplicate trades bypassed raw-string duplicate check and inflated counts. | New artifacts with decimal/timestamp formatting duplicates, conflicting execution identities, duplicate IDs, invalid/extra/missing fields and binary floats. | Exact Decimal normalization without rounding; canonical UTC timestamps; exact typed schema; duplicate/conflicting semantic identities rejected before counts. | Formatting variants normalized equal; conflicting/duplicate IDs rejected; genuine distinct trades remained separate and counted correctly; precision preserved. | **PASS** — `test_b1_decimal_canonicalization_exact_and_non_rounding`, `test_b1_semantic_decimal_and_timestamp_duplicates_rejected`, `test_b1_conflicting_same_identity_and_duplicate_ids_rejected`, and related B1 checks. | **STAGE3AX-R3:** economic signs/ledger identities are not validated. |
| **STAGE3AV-B2** | Arbitrary adjacent split metadata and fabricated validation label allowed invented 60/20/8 sample counts to yield G2 PASS. | New synthetic pairs mutated with fabricated split dates, wrong bars, quarantine label, boundary/moved-window trades, forged report counts, and full sample-floor matrix. | Exact frozen split/bar validation; entry-timestamp half-open membership; bar/timestamp latency rules; counts/sample floors derived only from canonical trades; report metadata cannot override. | Fabricated metadata/labels/trades/counts rejected; exact 40/20/8 and below-floor boundaries yielded expected G2/INCONCLUSIVE behavior; report claims could not override counts. | **PASS** — `test_b2_fabricated_splits_labels_and_bar_counts_rejected`, `test_b2_membership_derived_from_entry_timestamp_and_half_open_window`, `test_b2_sample_floors_derived_from_trades`, `test_b2_report_metadata_cannot_override_derived_counts`. | No B2-specific residual; R3 still allows economically impossible trades to count. |
| **STAGE3AV-B3** | Injected trade contradicting recorded `entry_skipped` event was accepted and counted. | New artifacts attacked with skipped contradiction plus 12 other lifecycle mutations, reused fills, injected trade beside skip, and valid/non-final end-of-data liquidation. | Canonical event schema; full state-machine lifecycle reconciliation; skipped/unfilled cannot become trades; entry/exit fill uniqueness and field/reason/timing match; final-bar end-of-data rule. | All 13 lifecycle attacks, reused-fill, and skipped contradiction rejected with `ValueError`; valid lifecycle accepted; end-of-data accepted only on final bar. | **PASS** — `test_b3_event_lifecycle_violations_rejected`, `test_b3_reused_fill_cannot_support_two_completed_trades`, `test_b3_entry_skipped_artifact_with_injected_trade_rejected`, `test_b3_valid_synthetic_event_lifecycle_passes`, `test_end_of_data_liquidation_is_accepted_only_on_final_bar`. | Reconciliation does not re-execute candidate/economic identities; **STAGE3AX-R3**. |

## New Stage 3AX residual findings

| ID | Severity | Defect and independent evidence | Strict xfail test |
| --- | --- | --- | --- |
| **STAGE3AX-R1** | Low | `validate_artifact_config` treats `declared_config_hash=None` as absent; artifact `config_hash: null` accepted though embedded config is frozen. | `test_a2_null_declared_config_hash_must_be_rejected` |
| **STAGE3AX-R2** | High | `combine_period_results` reads unvalidated source `statistics.scenario_summaries`, `statistics.risk_limits_ok`, `ledger_audit`, `benchmarks`, and `mark_to_market_curve` into gates/risk/accounting evidence; tampered values accepted. | `test_r2_tampered_source_summaries_must_be_rejected` |
| **STAGE3AX-R3** | High | Trade/event validation omits economic signs, fee/cost/PnL/R/risk/ledger identities; impossible zero-cost trades and negative quantity accepted. Combined with forged source claims, produces false all-gates PASS. | `test_r3_economically_impossible_artifacts_must_not_yield_pass`, `test_r3_negative_quantity_trade_must_be_rejected` |

## Required remediation before any historical or development/validation evaluation

1. Require source artifact `config_hash` to be an exact non-null string equal
   to the independently reconstructed frozen hash (R1).
2. Validate or independently recompute source report claims used by combination
   and gates, or otherwise make them integrity-bound so tampered scenario
   summaries, risk/ledger flags, benchmarks, and curves cannot influence or
   fabricate combined gate outcomes (R2).
3. Enforce economic identities during source-artifact validation: positive
   prices/quantities/stops/targets, exact fee/cost/gross/net/realized-R and risk
   identities, and recomputed risk/ledger consistency instead of trusting
   booleans (R3).
4. Promote the four strict xfail regressions to direct passing assertions,
   re-freeze in an isolated remediation stage, and obtain a fresh independent
   re-audit before authorizing any evaluation.

## Verification summary

- New independent Stage 3AX suite:
  `backend/tests/test_stage3ax_independent_audit.py`
  SHA-256 `ad6f47c5466ad4f61575c780b0e264fc39591a2950c57015ba1421e16b543715`
  — **99 collected, 95 passed, 4 strict xfailed**.
- Required Stage 3AS/3AT/3AU/3AV/3AW/3AQ/3AR/3AL/3AM/3AX combined:
  **449 collected, 445 passed, 4 strict xfailed** identically under
  `PYTHONHASHSEED=0`, `1`, and `999`, single worker.
- Full Stage 3* suites excluding the pre-existing unrelated local
  `test_stage3q_operational_invariants.py` Postgres-port test:
  **503 passed, 4 strict xfailed** under `PYTHONHASHSEED=0`.
- Ruff check: `All checks passed!`
- Ruff format check: `14 files already formatted`.
- Mypy Stage 3AS: `Success: no issues found in 8 source files`.
- Workers: **1**; RAM target **4 GB**, hard cap **6 GB**.

## Authorization and safety status

- Historical OHLCV rows accessed for evaluation: **0**
- Historical candidate evaluations performed: **0**
- Historical backtests/performance metrics run: **0**
- Quarantine accessed: **false**
- Untouched-test accessed: **false**
- Development/validation evaluation authorized: **false**
- Historical evaluation authorized: **false**
- Quarantine access authorized: **false**
- Untouched-test access authorized: **false**
- Stage 3AY started: **false**
- DEMO/LIVE/production state modified: **false**
- Dataset/database/volumes/services modified: **false**
- Docker build performed: **false**
- Synthetic deterministic fixtures only: **true**
