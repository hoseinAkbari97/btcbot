# Stage 3AW Regression Test Report

## Scope

All tests use deterministic synthetic 4h candles or synthetic serialized
artifacts.  No historical OHLCV row was loaded, parsed, or evaluated.  No
quarantine or untouched-test data was accessed.  No Docker build, database,
service, production, DEMO, or LIVE change was made.  One worker was used.

The five Stage 3AV strict-xfail residual regressions were promoted to passing
direct assertions with their original intent:

1. `test_residual_finding_a_forged_configuration_object_with_copied_hash`
2. `test_residual_finding_a_serialized_artifact_config_mutation_rejected`
3. `test_residual_finding_b_formatting_variant_duplicate_inflates_count`
4. `test_residual_finding_b_fabricated_split_and_validation_label_rejected`
5. `test_residual_finding_b_injected_trade_contradicting_skipped_event_rejected`

## New independent adversarial suite

`backend/tests/test_stage3aw_trust_boundary.py` contains 46 deterministic tests
covering:

- Forged `EvaluationConfig` subclasses whose overridden methods are never
  invoked across all public/lower-level entry points.
- Exact frozen configuration values and noncanonical nested values.
- Complete embedded artifact configuration tampering despite copied
  `config_hash`, both artifacts validated before combination, provenance
  mismatches, missing sections, and non-object artifacts.
- Exact decimal/timestamp canonicalization; rejection of binary floats,
  NaN/Infinity, naive timestamps, invalid categories, and unexpected fields;
  acceptance and normalization of valid UTC-offset timestamps.
- Duplicate and conflicting semantic trade identities, duplicate trade IDs, and
  formatting-variant duplicates.
- Frozen split boundaries, forbidden labels, wrong bar counts, out-of-period
  entries, end-boundary exclusion, and validation trades in development.
- Full execution-event lifecycle contradictions: skipped vs completed, missing
  or duplicate fills, reused fills, quantity/price/PnL mismatch, reversed event
  order, missing schedules, unfilled pending signals, and schema violations.
- Valid frozen synthetic artifacts producing G2 INCONCLUSIVE for short samples
  and G2 PASS for exact 60/20/8 sample floors.

Existing synthetic combine fixtures in Stage 3AS/3AT/3AU/3AV tests were adapted
to valid frozen-window artifacts with coherent trades and events; assertions
were preserved, and the Stage 3AT authoritative source hash check was updated to
the Stage 3AW re-frozen source hashes.

## Results

All suites were executed with `PYTHONPATH=.` and single-worker
`-o addopts='' -p no:xdist`.

| Command | Result |
| --- | --- |
| Full Stage 3* suites excluding unrelated Stage 3Q docker-compose runtime test (`PYTHONHASHSEED=0`) | **408 passed** |
| Stage 3AS/3AT/3AU/3AV/3AW suites (`PYTHONHASHSEED=1`) | **225 passed** |
| Stage 3AS/3AT/3AU/3AV/3AW suites (`PYTHONHASHSEED=999`) | **225 passed** |
| `ruff check` on Stage 3AS package and affected/new tests | **All checks passed** |
| `ruff format --check` on Stage 3AS package and affected/new tests | **all formatted** |
| `mypy backend/app/services/backtest/stage3as` (strict) | **Success: no issues found in 8 source files** |

Per-suite counts at the Stage 3AW re-freeze:

- `test_stage3as_harness.py`: 68 passed
- `test_stage3at_independent_audit.py`: 25 passed
- `test_stage3au_remediation.py`: 28 passed
- `test_stage3av_independent_audit.py`: 58 passed (all five prior xfails now
  pass directly)
- `test_stage3aw_trust_boundary.py`: 46 passed
- Protected earlier Stage 3AQ/3AR/3AL/3AM suites included in the 408-test run.

The only observed failure in the wider repository test glob was the pre-existing
unrelated `test_stage3q_operational_invariants.py::test_postgres_compose_configuration_matches_runtime_settings`,
where the local environment's `Settings` database URL uses port 5433 instead of
the test's expected 5432.  No Stage 3AW files affect that test or configuration.

## Determinism

The same suites produced identical pass counts under `PYTHONHASHSEED=0`, `1`,
and `999`, demonstrating order/hash-seed independence for the validated
pipeline and tests.

## Safety record

- Historical OHLCV rows accessed for evaluation: **0**
- Historical candidate evaluations: **0**
- Historical backtests/performance metrics run: **0**
- Quarantine accessed: **false**
- Untouched test period accessed: **false**
- Dataset/database/services/production/DEMO/LIVE modified: **false**
- Docker build performed: **false**
- Workers: **1**
- Synthetic data only: **true**
