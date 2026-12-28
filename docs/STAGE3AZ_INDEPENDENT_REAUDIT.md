# Stage 3AZ Independent Re-Audit of Stage 3AY Remediation

## Final decision

**CONDITIONAL PASS — SPECIFIC ISSUES REMAIN**

Stage 3AY independently verifies as resolving the three original Stage 3AX
findings (R1 configuration provenance, R2 source-report trust, R3 economic/
accounting/risk invariants) and preserves the five Stage 3AV exploit protections.
However, fresh adversarial fixtures found three new trust-boundary residuals and
one minor schema/aliasing residual (F1–F4 below). In particular, F2 allows a
serialized mark-to-market curve to flip gate G7 and the combined decision
without changing any trade, event, cash flow, or candle, because open-bar marks
are validated for arithmetic self-consistency but are not bound to candle data.
The harness is therefore **not yet authorized for historical or
development/validation evaluation**. A targeted remediation and another fresh
independent re-audit are required before evaluation authorization.

## Audit objective and scope

This was an audit-only Stage 3AZ re-audit of the Stage 3AY remediation. No
implementation, specification, frozen configuration, candidate, or economic
assumption was modified. No historical OHLCV row was loaded, parsed, or
evaluated; no candidate backtest or performance evaluation was run; quarantine
and untouched-test periods were never accessed; no database, Docker, volume,
service, DEMO, LIVE, or production state was touched.

Only two new files were added:

- `backend/tests/_stage3az_independent_fixtures.py`
- `backend/tests/test_stage3az_independent_audit.py`

The fixture builder is fresh for Stage 3AZ and deliberately does not import
the Stage 3AY test helper `_stage3ay_artifact_helpers.py`. It constructs
synthetic 4h candle arrays and canonical artifacts from explicit `Decimal`
formulas and frozen constants, then computes trades, events, curves, ledger
audit, scenarios, benchmarks, gap reports, regime reports, and scenario
summaries independently.

## Baseline and frozen identity

- Branch: `main`
- Pre-audit `HEAD == origin/main`:
  `8f636fbc92cd6351596d7325be1d3f939f2e8400`
- Stage 3AY commits verified present:
  - `54b0fca7b76a2caf3cd0fd7f6fd2f064bfe77022` (WIP)
  - `8f636fbc92cd6351596d7325be1d3f939f2e8400` (final)
- Pre-audit working tree: clean (only the two new audit test files were
  created during the audit).
- Frozen SHA-256 values independently recomputed and unchanged:
  - Stage 3AP preregistration
    `docs/research/stage3ap/preregistration.json`:
    `a63a17f51c5ddd3c10c4380ba1fd61d13a2e03ba3a3358b5fdfc3922d995c484`
  - Stage 3AS evaluation configuration hash:
    `7da3ab21ddb0454fd601d7af19b987db640fc0746cf33c8e38f7ac732b465510`
  - Stage 3AQ candidate
    `backend/app/services/backtest/stage3aq/btcusdt_4h_trend_pullback_continuation.py`:
    `6f3635715b4f65362b3019dcd0d22b3d237c121fb8777825eac714b08b40c8a6`
- Stage 3AY source hashes match `docs/research/stage3ay/remediation.json` and
  the Stage 3AY implementation was not modified by this audit.

Immutable source hashes observed during this audit:

| File | SHA-256 |
| --- | --- |
| `backend/app/services/backtest/stage3as/__init__.py` | `9b478beea450b445ce0bdb595f11168ae15510407b5057228e3292cfdbafd357` |
| `backend/app/services/backtest/stage3as/config.py` | `06941b82cf46056fbb6012e0f801ac41a53ad04812876cd3876580168658e80a` |
| `backend/app/services/backtest/stage3as/data.py` | `6e471e621f92b7b9660185053289729c1dcc0ab4eab5199fdffe409c098b77a5` |
| `backend/app/services/backtest/stage3as/execution.py` | `e178d7c09f3d4c69407ac994afcf980a17ecfdb06be04cfaecbb7188e80c7de8` |
| `backend/app/services/backtest/stage3as/gates.py` | `77ae4529a091776cc9dd7a872b46a41062f6c24bc1f59a6677c049cf83d19b76` |
| `backend/app/services/backtest/stage3as/harness.py` | `622a4895a9e6b197c73703033341b90e65afeba7051347a422214d1b3e3fd318` |
| `backend/app/services/backtest/stage3as/integrity.py` | `e70c436389301fc201e3157ed92cfbdc29eda53b3c2ddb10cede7ee9bb9fa29a` |
| `backend/app/services/backtest/stage3as/metrics.py` | `c339abf146194c5d991456b3e17979d4b7c6fadb3571f57ce58432782e1563cd` |

## Independent verification summary

| Area | Result | Evidence report |
| --- | --- | --- |
| R1 configuration provenance | **RESOLVED** — 11 malformed top-level hash cases, 14 embedded-config mutations, top-level cost-table alterations, 24 frozen-field mutations, and forged `EvaluationConfig` subclass across public APIs all rejected | `docs/STAGE3AZ_CONFIGURATION_PROVENANCE_AUDIT.md` |
| R2 source-report trust | **ORIGINAL DEFECT RESOLVED, NEW RESIDUALS F1/F3/F4** — 25 tampered report variants rejected; source gates ignored; NaN report floats accepted; unvalidated regime context metrics/keys republished; extra top-level/nested keys and decision subclass accepted; raw regime reference aliased | `docs/STAGE3AZ_SOURCE_REPORT_TRUST_AUDIT.md` |
| R3 economic/accounting/risk invariants | **ORIGINAL DEFECT RESOLVED, NEW RESIDUAL F2** — 28 economic mutations, 9 event mutations, 6 curve mutations rejected; all three scenarios recomputed exactly; independent accounting examples match; unbound curve marks still flip G7/decision | `docs/STAGE3AZ_ECONOMIC_ACCOUNTING_AUDIT.md` |
| Stage 3AV A1/A2/B1/B2/B3 and alternate bypasses | **ALL FIVE PRIOR EXPLOITS REJECTED**; new bypass attempts rejected except F1/F2/F3/F4 above | `docs/STAGE3AZ_TRUST_BOUNDARY_BYPASS_AUDIT.md` |
| Prior Stage 3AT/3AU/3AV/3AW/3AX/3AY protections | **PRESERVED** — prior regression suites pass, Stage 3AX strict xfails promoted to direct passing tests | `docs/STAGE3AZ_PREVIOUS_PROTECTIONS_AUDIT.md` |
| Forbidden data boundary | **ENFORCED** — forbidden periods/ranges rejected before file/hash/loader access; synthetic scanner never decodes forbidden OHLCV payloads; no historical data accessed by audit | `docs/STAGE3AZ_FORBIDDEN_DATA_BOUNDARY_AUDIT.md` |

## New Stage 3AZ residual findings

| ID | Severity | Source location | Independent reproduction and effect |
| --- | --- | --- | --- |
| **STAGE3AZ-F1** | Medium | `backend/app/services/backtest/stage3as/integrity.py:974-979` (`_close_float`) | `abs(float(nan) - expected) > tol` is false, so `NaN` is accepted in source report float fields: scenario summary `net_return`, candidate `net_return`, benchmark `total_return`, cash `max_drawdown`, regime half-year `gross_expectancy_bp`, and ignored `statistics.trade` report floats. Most are recomputed in combination, but a NaN in `regime_analysis` is republished and makes strict JSON serialization fail. Strict xfails: `test_r2_nan_in_source_report_fields_must_be_rejected[summary|candidate|benchmark|cash|regime-half|trade-stat]`. |
| **STAGE3AZ-F2** | High | `backend/app/services/backtest/stage3as/integrity.py:1271-1363` (`_validate_curve_ledger`), `:1616-1827` (`_validate_benchmark_row`/`_validate_benchmarks`), `harness.py:468-477`, `:566`; gate G7 at `gates.py:272-292` | Curve open-bar `position_value` / implied mark must be positive and satisfy `equity == cash + position_value`, but it is not bound to any candle close or execution price. Rewriting open marks consistently in both base scenario evidence and `candidate.mark_to_market_curve` and updating derived benchmark exposure metadata passes `validate_source_artifact`; combined `max_drawdown` changes from `0.0` to `0.47338183947570334` (marks `0.000001`) or `0.9989840551880911` (marks `1000000`), flipping G7 PASS→FAIL and decision PASS→FAIL while trades/events/cash/final equity are unchanged. Strict xfail: `test_stage3az_f2_gate_decision_must_not_depend_on_unbound_curve_marks`; direct reproduction: `test_stage3az_f2_curve_mark_rewrite_flips_g7_and_combined_decision`. |
| **STAGE3AZ-F3** | Medium | `backend/app/services/backtest/stage3as/integrity.py:1933-2028` (`_validate_regime_analysis`), `harness.py:686-695` | Regime context rows are checked for schema, count, gross/net/cost sum, `net == gross - cost`, and `win_rate` numeric range only. Forged `gross_expectancy_bp` (including `NaN`), `net_expectancy_r` (`"not-a-number"`), forged `win_rate`, arbitrary group names, and extra top-level regime keys are accepted and published verbatim into combined `regime_analysis.period_context_reports`. Strict xfail: `test_r2_regime_context_metrics_must_be_rejected_when_forged`; direct reproduction: `test_r2_regime_context_forgery_is_accepted_and_published`. |
| **STAGE3AZ-F4** | Low | `integrity.py:2029-2101` (`_validate_artifact_provenance`), `:2104-2120`, `:2267-2270`; `_validate_cost_sensitivity` `:1516-1558`; `_validate_ledger_audit` `:1560-1614` | Extra top-level artifact keys are accepted despite the traceability claim of exact required top-level keys; `decision` membership is tested before exact `str` type so a `str` subclass is accepted; extra keys in `statistics.trade`, `cost_sensitivity`, and `ledger_audit` are ignored or accepted; `validate_source_artifact` returns the raw `regime_analysis` reference, so post-validation mutation aliases `ValidatedSourceArtifact.regime_analysis` (combination deep-copies final output and validates within one call). Repro: `test_r2_extra_top_level_key_and_decision_str_subclass_accepted_schema_gap`, `test_toctou_aliasing_of_regime_analysis_and_output_isolation`, `test_r2_ignored_statistics_and_extra_nested_keys_do_not_influence_combined_output`. |

## Test and static verification

All pytest runs used one worker (`-o addopts='' -p no:xdist`), fresh synthetic
fixtures only, and `PYTHONPATH=.:backend`.

| Verification | Result |
| --- | --- |
| New Stage 3AZ suite `test_stage3az_independent_audit.py` (148 collected) seeds `0`, `1`, `999` | **140 passed, 8 strict xfailed** for each seed |
| Targeted Stage 3AZ/3AY/3AX/3AS/3AT/3AU/3AV/3AW/3AQ/3AR/3AL/3AM suites (713 collected: 148 new + 565 prior) seeds `0`, `1`, `999` | **705 passed, 8 strict xfailed** for each seed (prior 565 all passed; all 8 xfails are the new Stage 3AZ residual tests) |
| Full relevant Stage 3* excluding unrelated `test_stage3q_operational_invariants.py`, seed `0`, final state | **763 passed, 8 strict xfailed** (771 collected) |
| Ruff check (`stage3as`, new test/fixture) | `All checks passed!` |
| Ruff format check | `10 files already formatted` |
| Strict mypy `backend/app/services/backtest/stage3as` | `Success: no issues found in 8 source files` |
| Excluded suite | `backend/tests/test_stage3q_operational_invariants.py` — unrelated Docker/PostgreSQL environment test; locally fails on Settings database port 5433 vs compose 5432, as previously documented in Stage 3AY. No Stage 3 harness code is involved. |

No test was deleted, skipped, weakened, or converted from a failure into an
xfail. The 8 strict xfails are new Stage 3AZ tests that assert desired
hardening (reject NaN, reject forged regime context metrics, bind curve marks);
they xfail strictly because the current implementation accepts those inputs.
Direct tests separately document the current acceptance and evidence.

## Frozen hashes, safety, and non-actions

- Preregistration SHA-256 unchanged:
  `a63a17f51c5ddd3c10c4380ba1fd61d13a2e03ba3a3358b5fdfc3922d995c484`
- Frozen evaluation config hash unchanged:
  `7da3ab21ddb0454fd601d7af19b987db640fc0746cf33c8e38f7ac732b465510`
- Candidate SHA-256 unchanged:
  `6f3635715b4f65362b3019dcd0d22b3d237c121fb8777825eac714b08b40c8a6`
- Historical OHLCV rows accessed for evaluation: **0**
- Historical candidate evaluations / backtests run: **0**
- Development/validation evaluation run: **false**
- Quarantine accessed: **false**
- Untouched test period accessed: **false**
- Dataset/database/volumes/services/Docker/DEMO/LIVE/production modified:
  **false**
- Implementation/specification changes: **none**
- Synthetic deterministic fixtures only: **true**

## Limitations and next gate

The artifact trust boundary cannot independently verify benchmark reference
prices or trend/volatility context regrouping without re-reading candles; these
were already documented artifact-only limitations. Stage 3AZ additionally shows
that mark-to-market open-position marks are self-consistent but not candle-bound
(F2), so they are not a complete market-data integrity boundary either.

Required before evaluation authorization:

1. Reject non-finite report floats in `_close_float` (F1).
2. Bind mark-to-market marks (or verify the curve against candle closes/execution
   replay) so curve `position_value`, exposure metrics, drawdown, and G7 cannot
   be changed by rewriting marks (F2).
3. Validate or remove unvalidated regime context metric/extra-key publication,
   and enforce exact top-level/nested schemas, exact `str` decision type, and
   defensive copying (F3/F4).
4. Promote the Stage 3AZ strict-xfail regressions to direct passing tests and
   obtain a fresh independent re-audit before any historical or
   development/validation evaluation.

This Stage 3AZ decision does not authorize evaluation, quarantine or
untouched-test access, or Stage 3BA.
