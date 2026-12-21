# Stage 3AU Remediation Report

## Mission

Resolve the three blocking findings from the Stage 3AT independent audit of the
frozen Stage 3AS evaluation harness, add regression tests, document the
corrections, and re-freeze the corrected harness for independent re-audit.

Stage 3AT audit commit:
`95542c970fd76fecc9c5d7a9cf249af2d1928149`

Stage 3AT decision at audit:
**CONDITIONAL PASS — SPECIFIC ISSUES REQUIRE RESOLUTION**

## Preflight verification

- Branch: `main`
- Stage 3AT audit commit present and published.
- Stage 3AP preregistration SHA-256 verified unchanged:
  `a63a17f51c5ddd3c10c4380ba1fd61d13a2e03ba3a3358b5fdfc3922d995c484`
- Stage 3AS frozen artifacts and checksums inspected.
- Stage 3AQ candidate source and Stage 3AR audit record unchanged.
- Stage 3AT historical documents under `docs/research/stage3at/` unchanged.
- Working tree contained only previously started Stage 3AS harness corrections;
  those were committed and pushed before continuing.

## Finding A — Frozen configuration not enforced

- **Original exploit:** `replace(FROZEN_CONFIG, default_cost_scenario="optimistic")`
  and `replace(FROZEN_CONFIG, initial_equity=Decimal("1000000"))` validated and
  were accepted by `evaluate_candles`.
- **Root cause:** `EvaluationConfig.validate()` checked scenario membership and
  positive equity rather than exact frozen values; no canonical configuration
  identity was enforced.
- **Correction:** explicit literal frozen field map, canonical JSON/hash
  identity, explicit `FrozenConfigurationError`, exact value checks, full
  canonical comparison, and validation at every public evaluation entry point
  and lower-level public helper that accepts configuration. Frozen
  configuration is validated before any dataset path/hash/row access.
- **Regression tests:** 8 tests in `test_stage3au_remediation.py` plus promoted
  Stage 3AT finding tests.
- **Verification:** PASS. Modified, nested-mutated, and hash-mismatched
  configurations are rejected. Frozen initial equity 1000 USDT, primary `base`
  scenario, and all three reporting scenarios remain intact.

See `STAGE3AU_CONFIGURATION_INTEGRITY.md`.

## Finding B — Sample-size override bypass

- **Original exploit:**
  `evaluate_candles(..., sample_size=SampleSize(60, 20, 8))` reported G2 PASS
  on a one-trade artifact.
- **Root cause:** public `sample_size` parameter trusted verbatim for G2; source
  artifact counts were not validated against actual trade rows.
- **Correction:** removed `sample_size` from public evaluation API; counts are
  derived solely from generated/validated trade artifacts and entry timestamps;
  source artifact counts, schemas, duplicates, period bounds, and final-equity
  reconciliation are validated; metadata claims cannot alter derived gates.
- **Regression tests:** 8 tests (with parametrized floor cases) in
  `test_stage3au_remediation.py` plus promoted Stage 3AT finding test.
- **Verification:** PASS. Exploit raises `TypeError`; one-trade and other
  below-floor artifacts yield G2 INCONCLUSIVE; exact 60/20/8 boundary yields G2
  PASS; duplicate/fake/empty/incomplete artifacts cannot pass.

See `STAGE3AU_SAMPLE_SIZE_INTEGRITY.md`.

## Finding C — Forbidden-period OHLCV parsing

- **Original exploit:** `load_authorized_candles` executed
  `json.loads(actual_path.read_text())` on the whole dataset before filtering.
- **Root cause:** whole-file JSON decoding necessarily parsed every
  forbidden-period OHLCV value before timestamp filtering.
- **Correction:** incremental binary JSON scanner that decodes only object key
  names and the top-level `open_time` value, skips all other values structurally
  without `json.loads`/`Decimal`, and re-parses only authorized rows after
  classification. Authorized malformed OHLCV now raises an explicit `ValueError`.
- **Regression tests:** 7 tests in `test_stage3au_remediation.py` using
  temporary synthetic JSON files and a `json.loads` spy, plus promoted Stage 3AT
  finding test.
- **Verification:** PASS. Forbidden OHLCV values, nested payloads, and malformed
  forbidden numeric tokens are never parsed or validated; mixed-period and
  boundary cases behave correctly; authorized data parses and validates.

See `STAGE3AU_FORBIDDEN_DATA_PARSING_AUDIT.md`.

## Preserved frozen assumptions

Unchanged:

- Stage 3AP preregistration and strategy specification.
- Stage 3AQ candidate implementation (hash unchanged).
- Stage 3AR audit document (hash unchanged).
- Stage 3AS strategy/economics/gates thresholds/splits/costs/sample floors.
- Stage 3AT audit findings and historical documents.
- Stage 3AS test file `backend/tests/test_stage3as_harness.py` (hash unchanged).

## Tests and static checks

- Core + related suites: **185 passed** (single worker).
- Stage 3AL/3AM suites: **61 passed** (single worker).
- Hash-seed determinism: Stage 3AS **68 passed** with seed 1; Stage 3AU **28
  passed** with seed 999.
- Ruff check: pass.
- Ruff format check: pass.
- Mypy (7 source files): pass.

Full details in `STAGE3AU_REGRESSION_TEST_REPORT.md`.

## Data-access and safety record

- Historical OHLCV rows accessed for evaluation: **0**
- Historical candidate evaluations performed: **0**
- Historical backtests, metrics, or optimizations run: **none**
- Quarantine accessed: **false**
- Untouched-test accessed: **false**
- Real dataset rows loaded: **0**
- Datasets, database, persistent volumes, production, DEMO, LIVE modified:
  **false**
- Docker build performed: **false**
- Workers: **1**
- RAM target below 4 GB, hard cap 6 GB respected.

## Decision

**PASS — ALL STAGE 3AT FINDINGS RESOLVED; HARNESS RE-FROZEN FOR INDEPENDENT RE-AUDIT**

This PASS does not authorize historical evaluation. Independent re-audit is
required before any development/validation evaluation authorization.
