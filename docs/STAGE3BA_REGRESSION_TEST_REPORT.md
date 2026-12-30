# Stage 3BA Regression Test Report

## Scope and test-only guarantees

Stage 3BA tests and fixtures are deterministic synthetic 4h candles or
synthetic serialized artifacts. No historical OHLCV row was loaded, parsed, or
evaluated. No development/validation backtest, quarantine row, or untouched-test
row was accessed. No database, Docker, production, DEMO, or LIVE state was
modified. All pytest runs used one worker with `-o addopts='' -p no:xdist`.

## Dedicated Stage 3BA suite

`backend/tests/test_stage3ba_remediation.py` contains **39 deterministic
tests** covering F1–F4 and positive controls:

- **Frozen identity and positive controls (4):** preregistration/config/
  candidate hashes unchanged; clean fixture pair validates with matching
  authoritative candles and combines; v2 scenario evidence schema/length/
  positivity/digest; independent digest prefix/canonical-decimal checks.
- **F1 non-finite and exact-type validation (4 parameterized groups):**
  `NaN`, `+Infinity`, `-Infinity` injected into candidate net return, scenario
  summary return, benchmark drawdown/return/exposure, statistics max drawdown/
  trade report/exposure/cost sensitivity/portfolio bootstrap, and regime
  half-year/context rows; wrong JSON types (`str`, `bool`, `Decimal`, float
  close, list regime section); all rejected.
- **F2 curve/market provenance (8 test functions):** open-mark rewrites
  (`0.000001`, `1000000`, 1-tick) rejected; event signal close tampering
  rejected; digest/schema/canonical/zero/negative/NaN/length mutations
  rejected; authoritative-candle close/timestamp/length/positive-finite/open/
  benchmark-reference mutations rejected; combine with supplied authoritative
  candles accepts matching and rejects tampered validation candles; authorized
  two-period entry point threads externally loaded candles and rejects
  contradiction before publishing.
- **F3 regime validation and detachment (4):** forged expectation/R/win-rate/
  count values, arbitrary/invalid group names, extra/missing top-level keys,
  half-year forgery, exact-string subclass; validated regime/trades/events/
  curve detachment from post-validation input mutation.
- **F4 exact schema and immutability (16 parameterized/standalone):**
  unexpected/missing top-level keys; extra nested keys across trade report,
  cost sensitivity, ledger audit, candidate, scenario evidence/result,
  benchmarks, portfolio bootstraps, folds, exposure, gap report; exact JSON
  types; `str` subclass decision rejection; source decision must be
  `INCONCLUSIVE`; frozen validated dataclass.

## Promoted Stage 3AZ strict xfails

The three Stage 3AZ strict-xfail regression markers were removed and converted
to direct passing assertions:

1. `test_r2_nan_in_source_report_fields_must_be_rejected` (all six
   source-field parameter cases) — now passes as direct `NaN`/non-finite
   rejection.
2. `test_r2_regime_context_metrics_must_be_rejected_when_forged` — now passes
   as direct rejection of forged regime context metrics.
3. `test_stage3az_f2_gate_decision_must_not_depend_on_unbound_curve_marks` —
   now asserts the mark-rewrite artifact is rejected and the unmodified
   positive control remains `PASS`.

Related Stage 3AZ adversarial tests were updated from documenting old
acceptance to asserting strict rejection/detachment:
`test_r2_regime_context_forgery_rejected`,
`test_r2_extra_top_level_key_and_decision_str_subclass_rejected`,
`test_stage3az_f2_curve_mark_rewrite_rejected`,
`test_toctou_aliasing_of_regime_analysis_and_output_isolation`,
`test_r2_ignored_statistics_and_extra_nested_keys_rejected`.

## Fixture and prior-test alignment

The Stage 3AZ and Stage 3AY fixture builders were updated from v1 to v2
scenario evidence (`stage3ba-scenario-evidence-v2`) with length-matched
canonical positive `candle_closes`, `market_data_sha256` digests, curve marks
derived from candle closes, complete statistics sections (trade report,
portfolio bootstraps, folds, exposure, cost sensitivity), daily equity curves,
exact summary-row keys, and legal regime group names. No Stage 3BA production
test was weakened or removed.

Older tests that previously asserted forged summary/quarter metadata was
accepted were strengthened to assert rejection of forged report metadata while
retaining assertions that forged source `gate_metrics`/`gates` claims cannot
override derived counts/statuses:
`test_finding_b_fake_summary_and_report_counts_are_ignored_or_rejected`,
`test_finding_b_quarter_count_is_derived_from_entry_timestamps`,
`test_finding_b_quarter_metadata_and_gate_metrics_are_ignored`,
`test_b2_report_metadata_cannot_override_derived_counts`.
The Stage 3AT source-hash pin was updated to the Stage 3BA frozen source
hashes; all other assertions in that test remain unchanged.

## Required verification matrix

Commands use `PYTHONPATH=.:backend`, `.venv/bin/pytest -q -o addopts='' -p
no:xdist`, and one worker.

- Dedicated Stage 3BA suite, `PYTHONHASHSEED=0`: `DED0`
- Dedicated Stage 3BA suite, `PYTHONHASHSEED=1`: `DED1`
- Dedicated Stage 3BA suite, `PYTHONHASHSEED=999`: `DED999`
- Required targeted suites under each seed:
  `test_stage3ba_remediation.py`,
  `test_stage3az_independent_audit.py`,
  `test_stage3ay_remediation.py`,
  `test_stage3ax_independent_audit.py`,
  `test_stage3as_harness.py`,
  `test_stage3at_independent_audit.py`,
  `test_stage3au_remediation.py`,
  `test_stage3av_independent_audit.py`,
  `test_stage3aw_trust_boundary.py`,
  `test_stage3aq_trend_pullback_continuation.py`,
  `test_stage3ar_independent_audit.py`,
  `test_stage3al_btcusdt_4h_donchian_55_20.py`,
  `test_stage3am_harness_audit.py`:
  - seed `0`: `TARGET0`
  - seed `1`: `TARGET1`
  - seed `999`: `TARGET999`
- Full relevant Stage 3* suites excluding unrelated Stage 3Q operational
  Docker/PostgreSQL test, seed `0`: `FULLRESULTS`

### Per-suite counts (seed 0)

| Suite | Tests |
| --- | --- |
| `backend/tests/test_stage3ba_remediation.py` | 39 passed |
| `backend/tests/test_stage3az_independent_audit.py` | 152 passed |
| `backend/tests/test_stage3ay_remediation.py` | 116 passed |
| `backend/tests/test_stage3ax_independent_audit.py` | 99 passed |
| `backend/tests/test_stage3as_harness.py` | 68 passed |
| `backend/tests/test_stage3at_independent_audit.py` | 25 passed |
| `backend/tests/test_stage3au_remediation.py` | 28 passed |
| `backend/tests/test_stage3av_independent_audit.py` | 58 passed |
| `backend/tests/test_stage3aw_trust_boundary.py` | 46 passed |
| `backend/tests/test_stage3aq_trend_pullback_continuation.py` | 41 passed |
| `backend/tests/test_stage3ar_independent_audit.py` | 23 passed |
| `backend/tests/test_stage3al_btcusdt_4h_donchian_55_20.py` | 19 passed |
| `backend/tests/test_stage3am_harness_audit.py` | 42 passed |

## Static analysis and formatting

- Ruff check: `RUFFCHECK`
- Ruff format check: `RUFFFORMAT`
- Strict mypy: `MYPY`
- Excluded suite: `backend/tests/test_stage3q_operational_invariants.py`
  (unrelated Docker/PostgreSQL environment test; excluded as documented in
  prior stages; no Stage 3AS/3BA harness code involved).
