# Stage 3BA Remediation Report

## Scope and objective

Stage 3BA remediates the four residual findings recorded by the Stage 3AZ
independent re-audit (`docs/STAGE3AZ_INDEPENDENT_REAUDIT.md`):

- **STAGE3AZ-F1 (medium)** — `NaN`/non-finite report floats were accepted by
  the comparison helper and could be republished in regime output.
- **STAGE3AZ-F2 (high)** — open-bar mark-to-market values were self-consistent
  but unbound to candle closes, allowing curve/mark rewrites to flip G7 and the
  combined decision without changing trades, events, cash, or candles.
- **STAGE3AZ-F3 (medium)** — regime context rows were not validated for derived
  metric values/group vocabulary/extra keys and were returned by reference.
- **STAGE3AZ-F4 (low)** — extra top-level/nested keys and a `decision` `str`
  subclass were accepted, and validated regime data aliased the raw input.

Stage 3BA is remediation-only. This report records deterministic synthetic
fixture verification only. No historical evaluation/backtest was run, no
historical OHLCV rows were loaded or evaluated, and development, validation,
2024H1 quarantine, and untouched-test data were not accessed. No frozen
specification, candidate, dataset, cost assumption, Docker, database, or
production/DEMO/LIVE state was changed.

## Baseline and repository provenance

- Branch: `main`
- Stage 3AZ audit commit / baseline: `5cfe17f6aeda765b05e81c721907e9401c59ac30`
- Stage 3BA implementation WIP commit:
  `cfbeb43ad4c299b1ddf84e52ed9f30be6acef21b`
- Final Stage 3BA commit: the commit containing this report.
- Working tree before Stage 3BA: clean at baseline except the Stage 3BA WIP
  commit described above; the earlier pre-existing `integrity.py` work was
  committed/pushed first as requested, then completed as Stage 3BA.

## Frozen identity verified unchanged

| Artifact | SHA-256 |
| --- | --- |
| `docs/research/stage3ap/preregistration.json` | `a63a17f51c5ddd3c10c4380ba1fd61d13a2e03ba3a3358b5fdfc3922d995c484` |
| Frozen Stage 3AS evaluation configuration hash | `7da3ab21ddb0454fd601d7af19b987db640fc0746cf33c8e38f7ac732b465510` |
| `backend/app/services/backtest/stage3aq/btcusdt_4h_trend_pullback_continuation.py` | `6f3635715b4f65362b3019dcd0d22b3d237c121fb8777825eac714b08b40c8a6` |

No strategy value, frozen config field/hash, candidate source, cost scenario,
or historical artifact was modified.

## Remediation summary

### F1 — non-finite float validation

`integrity.py` now pre-scans the complete artifact with `_assert_finite_json`
(exact JSON types only, finite every float, no non-string keys/nesting abuse),
adds explicit finite checks to all numeric helpers, and validates every report
path — scenario summaries, candidate/benchmark returns, cash drawdown,
statistics trade report, exposure, cost sensitivity, portfolio bootstraps, max
drawdown, gap report, and regime half-year/context rows — against derived exact
evidence. Details: `docs/STAGE3BA_F1_NONFINITE_FLOAT_VALIDATION.md`.

### F2 — market-price and mark-to-market provenance

Every artifact now carries scenario evidence schema
`stage3ba-scenario-evidence-v2`: canonical positive `candle_closes` for every
processed bar and a SHA-256 `market_data_sha256` using domain prefix
`stage3ba-candle-closes-v1`. Curve open-position `position_value` must equal
`q(quantity * candle.close)` on each bar; flat bars must report zero; ledger
cash/equity/final reconciliation is exact. Event signal closes and benchmark
entry/exit references are bound to candle evidence. `validate_source_artifact`,
`combine_period_results`, and `run_authorized_development_and_validation`
accept/thread authoritative candles; the authorized two-period entry point
loads each period's candles once and passes those exact candles into
combination. Wrong/missing/extra/reordered/non-positive/non-finite candles are
rejected. Details: `docs/STAGE3BA_F2_MARKET_PRICE_PROVENANCE.md`.

**Explicit residual limitation:** artifact-only callers that omit authoritative
candles can verify internal consistency and digest integrity of the embedded
close evidence but cannot prove the embedded closes originated from an external
market-data source. The authorized harness path binds supplied authoritative
candles; this distinction is stated rather than hidden.

### F3 — regime context validation

Regime analysis now requires the exact schema and frozen trend/volatility/
combined group vocabulary, derives half-year and context-row counts/metrics
from canonical trades, rejects arbitrary groups, forged metrics, non-finite
values, extra/missing keys, and returns a deep-copied detached report.
Authoritative candles trigger recomputation of trend/volatility labels and
comparison with artifact evidence. Details:
`docs/STAGE3BA_F3_REGIME_CONTEXT_VALIDATION.md`.

### F4 — strict schemas and immutability

Exact top-level and nested key sets and exact built-in JSON types are enforced
throughout provenance, candidate, scenario evidence/results, statistics trade
report, portfolio, folds, exposure, cost sensitivity, ledger audit, benchmarks,
gap report, regime analysis, trades, and events. `decision` requires exact
`str` and `INCONCLUSIVE` for source-period artifacts; subclasses and extra keys
are rejected. Validated artifact fields (trades, events, curve, gap report,
regime analysis) are freshly constructed/detached, and the validated dataclass
is frozen. `metrics._trade_summary_row` now emits `entry_notional_sum`,
`planned_risk_sum`, and `win_count` matching the strict summary schema.
Details: `docs/STAGE3BA_F4_SCHEMA_AND_IMMUTABILITY.md`.

## Test and static verification

All pytest runs used one worker (`-o addopts='' -p no:xdist`), fresh synthetic
fixtures only, `PYTHONPATH=.:backend`. See
`docs/STAGE3BA_REGRESSION_TEST_REPORT.md` for the full matrix and
`docs/research/stage3ba/remediation.json` for machine-readable evidence.

| Verification | Result |
| --- | --- |
| Dedicated Stage 3BA suite `backend/tests/test_stage3ba_remediation.py` (39 tests) seeds `0`, `1`, `999` | `SEED_BA_RESULTS` |
| Required targeted suites seeds `0`, `1`, `999` (Stage 3BA + 3AZ/3AY/3AX/3AS/3AT/3AU/3AV/3AW/3AQ/3AR/3AL/3AM) | `SEED_TARGET_RESULTS` |
| Full relevant `backend/tests/test_stage3*.py` excluding unrelated `test_stage3q_operational_invariants.py`, seed `0` | `FULL_RELEVANT_RESULTS` |
| Ruff check (modified Stage 3AS source + affected tests/fixtures) | `RUFF_CHECK_RESULTS` |
| Ruff format check | `RUFF_FORMAT_RESULTS` |
| Strict mypy `backend/app/services/backtest/stage3as` | `MYPY_RESULTS` |
| Frozen hash reconstruction/verification | all three frozen SHA-256 values match |
| Excluded suite | `backend/tests/test_stage3q_operational_invariants.py` — unrelated Docker/PostgreSQL operational environment test, excluded for documented environment/scope reasons as in prior stages. |

No existing test was deleted, skipped, or weakened. Three Stage 3AZ strict
xfails were promoted to passing rejection/strict tests; prior vulnerable-
acceptance tests were converted to stronger rejection or gate-claim-ignored
assertions where exact schema validation now rejects forged report metadata.
Several older Stage 3AT/3AU/3AV/3AX tests that previously accepted forged
summary/quarter metadata under the older trust model now assert rejection of
forged metadata while retaining checks that source gate claims cannot influence
derived gates. Fixture builders were aligned to the new exact v2 schema and
derived evidence. The Stage 3AT source-hash pin was updated to the new Stage
3BA frozen source hashes without changing its assertions.

## Forbidden-data and safety confirmation

- Historical OHLCV rows accessed for evaluation: **0**
- Historical candidate evaluations / backtests / performance metrics run: **0**
- Development/validation evaluation run: **false**
- Quarantine accessed: **false**
- Untouched-test accessed: **false**
- Frozen spec/candidate/dataset/cost modifications: **none**
- Docker/DB/production/DEMO/LIVE changes: **none**
- Synthetic fixtures only: **true**
- Single worker; RAM target 4GB / hard limit 6GB: respected

## Decision

See `docs/STAGE3BA_REMEDIATION_DECISION.md`.
