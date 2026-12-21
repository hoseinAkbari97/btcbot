# Stage 3AV Independent Remediation Audit

## Decision

**CONDITIONAL PASS — SPECIFIC ISSUES REMAIN**

The Stage 3AU remediation blocks the original Stage 3AT exploits through the
normal public API, and independent synthetic verification confirms that
Finding C (forbidden-period OHLCV parsing) is fully resolved. However, this
adversarial re-audit independently reproduced specific remaining validation gaps
in Findings A and B. Historical evaluation is therefore **not authorized** until
those issues are corrected and re-audited. This audit does not itself authorize
any backtest and does not start Stage 3AW.

## Audit target and baseline

- Branch: `main`
- Pre-audit HEAD (Stage 3AU final): `9b48df87479eaf1a1c9334dac41ef904409d277b`
- Stage 3AU remediation base commit: `33b4a841231934c9a9fd8fa355b6867848da6142`
- Stage 3AP preregistration SHA-256 verified unchanged:
  `a63a17f51c5ddd3c10c4380ba1fd61d13a2e03ba3a3358b5fdfc3922d995c484`
- Stage 3AQ candidate SHA-256 verified unchanged:
  `6f3635715b4f65362b3019dcd0d22b3d237c121fb8777825eac714b08b40c8a6`
- Frozen evaluation configuration hash verified unchanged:
  `7da3ab21ddb0454fd601d7af19b987db640fc0746cf33c8e38f7ac732b465510`
- Stage 3AU manifest/SHA256SUMS verified: all entries OK.
- Historical Stage 3AT documents and `independent_audit.json` remain unchanged;
  only the Stage 3AT test file hash intentionally differs because Stage 3AU
  promoted its xfail expectations to remediation assertions.

No Stage 3AS source, Stage 3AQ candidate, frozen preregistration artifact,
historical audit document, or protected Stage 3AL/3AM artifact was modified by
this audit.

## Method

This audit used independent synthetic 4-hour candles and temporary synthetic
JSON files only. Expected fills, fees, PnL, risk sizing, ledgers, drawdowns,
benchmarks, bootstrap intervals, gate thresholds, and decision precedence were
computed independently from the frozen economic specification rather than
copied from harness output.

The new independent suite is:

`backend/tests/test_stage3av_independent_audit.py`

SHA-256:

`c0a51090e059002042171876e865644572e4a1b70b46d1939dfe7dd297f3e39e`

It contains 58 tests: 53 direct passing tests and 5 strict xfail regression tests
documenting the remaining defects. Strict xfail mode means each residual test
asserts the safe behavior and will fail the suite if the behavior is later fixed
so that the test can be promoted.

## Finding-level result

### Finding A — frozen configuration enforcement

- Canonical frozen configuration values, canonical JSON, and hash were
  independently rebuilt and matched exactly.
- All 28 tested field mutation variants, nested shared-object mutations, and
  lower-level helper paths were rejected with `FrozenConfigurationError`.
- Invalid configuration was rejected before path, hash, loader, validation, or
  candidate-contract access.
- Primary `base` scenario and all three reporting scenarios (34/50/96 bp
  round-trip) were preserved.
- **Residual A1:** a forged `EvaluationConfig` subclass that overrides
  `validate`, `canonical_dict`, `canonical_json`, and `config_hash` is accepted
  by `evaluate_candles` with altered `initial_equity=1000000` and altered
  sample floors while reporting the copied frozen hash.
- **Residual A2:** `combine_period_results` accepts source artifacts whose
  serialized `config.initial_equity` and `config.workers` were altered when the
  copied `config_hash` is unchanged; a 40/20 artifact pair still yields G2 PASS
  and the combined report publishes the frozen hash.

### Finding B — sample-size integrity

- The public `sample_size` parameter is absent from all public evaluation
  APIs; supplying it raises `TypeError`.
- A single actual trade cannot pass G2 or the overall decision.
- Exact 60/20/8 boundaries produce G2 PASS; below-floor variants produce
  INCONCLUSIVE using derived counts.
- Fabricated metadata counts, mismatched artifact counts, incomplete rows,
  unreconciled ledgers, out-of-period timestamps, and exact duplicates are
  rejected.
- Empty artifacts and skipped entry signals do not count as completed trades.
- **Residual B1:** semantically duplicate rows with equivalent decimal text
  formatting (for example `"3.789079"` and `"3.7890790"`) bypass the raw-string
  signature check and are counted separately.
- **Residual B2:** `combine_period_results` accepts arbitrary adjacent
  development/validation split metadata and a fabricated `"validation"` label;
  a constructed 60/20/8 artifact pair with months in 2021-2022 (rather than the
  frozen 2021-2023 development and 2023-2024 validation splits) yields G2 PASS.
- **Residual B3:** `combine_period_results` does not cross-check
  `candidate.events` against `candidate.trades`; a skipped-output artifact with
  an injected trade contradicting its `entry_skipped` event is accepted and
  counted.

### Finding C — forbidden-period OHLCV parsing

- Temporary adversarial JSON fixtures placed forbidden rows before, within,
  and at both boundaries of authorized periods, including nested payloads,
  malformed bare JSON tokens, malformed timestamps, and malformed JSON
  structures.
- `json.loads` and `Decimal` instrumentation showed forbidden OHLCV marker
  values were never passed to the parser or conversion functions while
  authorized rows parsed and validated normally.
- JSON structure keys and `open_time` are intentionally read structurally;
  forbidden payload values are skipped without decoding.
- Forbidden periods (`quarantine`, `test_untouched`, `all`, `full_history`)
  were rejected before file, hash, loader, or harness access.
- Authorized malformed OHLCV failed validation.
- **No residual issue found for Finding C.**

## Full harness regression result

Independent regression checks passed for signal timing/next-open execution,
indicator lookahead, stop/target precedence, gap-through stop fills, sizing and
risk, cash/exposure constraints, micro-unit rounding, fee accounting, ledger
reconciliation, drawdown/returns, concentration measures, four-fold stability,
bootstrap confidence intervals including 14/28/56-day sensitivity, cost
scenarios, buy-and-hold/cash benchmarks, gate thresholds and decision
precedence, end-of-period liquidation, period isolation, and determinism.

Key independently derived base-scenario fixture values were reproduced exactly:
target-trade net `21.692515`, final equity `1021.692515`, entry price
`131.958160`, stop trigger `129.503160`, stop fill `129.347756`, quantity
`3.789079`, entry fee `0.650000`, exit fee `0.679929`, gross `24.250106`, and
realized R `2.169252`. Optimistic net `22.528932` and conservative net
`17.543701` also matched.

## Verification results

Single-worker execution (`-p no:xdist`, `-o addopts=''`):

| Suite | Collected | Result |
| --- | ---: | --- |
| `test_stage3as_harness.py` | 68 | 68 passed |
| `test_stage3at_independent_audit.py` | 25 | 25 passed |
| `test_stage3au_remediation.py` | 28 | 28 passed |
| `test_stage3aq_trend_pullback_continuation.py` | 41 | 41 passed |
| `test_stage3ar_independent_audit.py` | 23 | 23 passed |
| `test_stage3av_independent_audit.py` | 58 | 53 passed, 5 xfailed |
| `test_stage3al_btcusdt_4h_donchian_55_20.py` | 19 | 19 passed |
| `test_stage3am_harness_audit.py` | 42 | 42 passed |
| **Combined** | **304** | **299 passed, 5 strict xfailed** |

Determinism was verified with the combined suite under
`PYTHONHASHSEED=0`, `PYTHONHASHSEED=1`, and `PYTHONHASHSEED=999`: identical
results (`299 passed, 5 xfailed`) each time.

Static checks on the audited Stage 3AS package and relevant Stage 3AS/3AT/3AU/
3AV tests:

- Ruff check: `All checks passed!`
- Ruff format check: `11 files already formatted`
- Mypy on `backend/app/services/backtest/stage3as`: `Success: no issues found
  in 7 source files`

## Residual issue disposition

| ID | Finding | Residual defect | Strict xfail test |
| --- | --- | --- | --- |
| A1 | A | Overridable config methods allow forged config with copied hash | `test_residual_finding_a_forged_configuration_object_with_copied_hash` |
| A2 | A | Embedded artifact config fields are ignored by combine | `test_residual_finding_a_serialized_artifact_config_mutation_rejected` |
| B1 | B | Decimal-formatting duplicate rows inflate counts | `test_residual_finding_b_formatting_variant_duplicate_inflates_count` |
| B2 | B | Arbitrary split metadata and validation label accepted | `test_residual_finding_b_fabricated_split_and_validation_label_rejected` |
| B3 | B | Injected trade contradicting skipped event accepted | `test_residual_finding_b_injected_trade_contradicting_skipped_event_rejected` |

## Security and data-access record

- Historical OHLCV rows accessed for evaluation: **0**
- Historical candidate evaluations: **0**
- Historical trade counts/performance calculated: **none**
- Quarantine accessed: **false**
- Untouched-test accessed: **false**
- Development/validation backtests run: **none**
- Docker build: **false**
- Dataset/database/service/DEMO/LIVE/production modification: **false**
- Workers: **1**
- RAM: synthetic-only suite well below the 4 GB target and 6 GB hard cap.

## Required next action

Correct residuals A1-A2 and B1-B3 in the Stage 3AS harness (without changing
frozen economic assumptions or preregistration), promote the five strict xfail
regressions, re-freeze, and perform a follow-up independent re-audit. Historical
development/validation evaluation remains unauthorized until then.
