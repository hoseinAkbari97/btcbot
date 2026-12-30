# Stage 3BB — Independent Adversarial Re-Audit of Stage 3BA

## Final decision

**FAIL — TRUST BOUNDARY OR MARKET-PRICE PROVENANCE UNSAFE**

Stage 3BA independently verifies as resolving STAGE3AZ-F1 (non-finite
numbers), STAGE3AZ-F3 (regime context), and most of STAGE3AZ-F4 (strict
schemas and immutability). The original STAGE3AZ-F2 mark-rewrite exploit is
blocked, and authoritative candles are now mandatory for
`validate_source_artifact` and `combine_period_results`.

However, the highest-priority F2 question fails: candle authenticity is **not**
independently established. The harness checks consistency between
caller-supplied candles and caller-supplied artifact metadata only. There is no
independent dataset fingerprint, dataset SHA-256, file identity, or trusted
fixture identity. A matching forged artifact/candle pair is accepted and
changes G7 and the combined decision. Two smaller residuals also remain (only
candle `close` is bound by artifact evidence; `gates`/`gate_metrics` report
fields are not schema-checked).

No historical or development/validation evaluation is authorized. No
implementation, frozen specification, candidate, or configuration was modified
by this audit.

## Baseline and repository provenance

- Branch: `main`
- Working tree before audit documents and tests: clean; `HEAD == origin/main`
- Pre-audit HEAD: `b89c16625d49ac13e135b4258444cb9eede3fd35`
- Stage 3BA final commit: `f47477a79fd91f7b4d41483bc35256d550f88597`
  (`fix(research): complete stage 3BA trust-boundary remediation`)
- Stage 3BA reports read:
  `docs/STAGE3BA_REMEDIATION_REPORT.md`,
  `docs/STAGE3BA_REMEDIATION_DECISION.md`,
  `docs/STAGE3BA_F1_NONFINITE_FLOAT_VALIDATION.md`,
  `docs/STAGE3BA_F2_MARKET_PRICE_PROVENANCE.md`,
  `docs/STAGE3BA_F3_REGIME_CONTEXT_VALIDATION.md`,
  `docs/STAGE3BA_F4_SCHEMA_AND_IMMUTABILITY.md`,
  `docs/STAGE3BA_REGRESSION_TEST_REPORT.md`,
  `docs/STAGE3BA_TRUST_BOUNDARY_TRACEABILITY.md`,
  `docs/research/stage3ba/remediation.json`
- Stage 3AZ audit read: `docs/STAGE3AZ_INDEPENDENT_REAUDIT.md` and companion
  reports.
- Implementation inspected: `backend/app/services/backtest/stage3as/`
  `integrity.py`, `harness.py`, `data.py`, `config.py`, `gates.py`,
  `metrics.py`, `execution.py`.

### Frozen hashes verified unchanged

| Artifact | SHA-256 |
| --- | --- |
| `docs/research/stage3ap/preregistration.json` | `a63a17f51c5ddd3c10c4380ba1fd61d13a2e03ba3a3358b5fdfc3922d995c484` |
| Frozen evaluation config hash (`FROZEN_CONFIG_HASH`) | `7da3ab21ddb0454fd601d7af19b987db640fc0746cf33c8e38f7ac732b465510` |
| `backend/app/services/backtest/stage3aq/btcusdt_4h_trend_pullback_continuation.py` | `6f3635715b4f65362b3019dcd0d22b3d237c121fb8777825eac714b08b40c8a6` |

### Audited source hashes (Stage 3BA final state)

| File | SHA-256 |
| --- | --- |
| `backend/app/services/backtest/stage3as/__init__.py` | `9b478beea450b445ce0bdb595f11168ae15510407b5057228e3292cfdbafd357` |
| `backend/app/services/backtest/stage3as/config.py` | `06941b82cf46056fbb6012e0f801ac41a53ad04812876cd3876580168658e80a` |
| `backend/app/services/backtest/stage3as/data.py` | `6e471e621f92b7b9660185053289729c1dcc0ab4eab5199fdffe409c098b77a5` |
| `backend/app/services/backtest/stage3as/execution.py` | `e178d7c09f3d4c69407ac994afcf980a17ecfdb06be04cfaecbb7188e80c7de8` |
| `backend/app/services/backtest/stage3as/gates.py` | `77ae4529a091776cc9dd7a872b46a41062f6c24bc1f59a6677c049cf83d19b76` |
| `backend/app/services/backtest/stage3as/harness.py` | `3e151222aff275205406b50a4392df3ad8830f362e6a24508d33b0e7c6be5888` |
| `backend/app/services/backtest/stage3as/integrity.py` | `561e4548efc7db14eacea8fd0667e2c261c09e4759dcfc5977a338352c1be01d` |
| `backend/app/services/backtest/stage3as/metrics.py` | `ab72d206e1d2f8acb7323c73deb6012fb53f3aa27cdac28dd40ea28d48846b57` |

## Finding status summary

| ID | Severity | Status | Summary | Report |
| --- | --- | --- | --- | --- |
| STAGE3AZ-F1 | Medium | **RESOLVED** | Non-finite values, bools, numeric subclasses, overflow, nested/roundtrip cases all rejected; positive finite controls pass | `docs/STAGE3BB_NONFINITE_NUMERIC_AUDIT.md` |
| STAGE3AZ-F2 | High | **NOT RESOLVED (provenance)** | Original mark-rewrite exploit blocked, but candle authenticity is only caller self-consistency; forged pair accepted and flips G7/decision; full OHLCV not bound | `docs/STAGE3BB_AUTHORITATIVE_CANDLE_PROVENANCE_AUDIT.md`, `docs/STAGE3BB_MARK_TO_MARKET_AND_DRAWDOWN_AUDIT.md` |
| STAGE3AZ-F3 | Medium | **RESOLVED** | Regime schema, vocabulary, derived metrics, detachment, and candle recomputation all verified | `docs/STAGE3BB_REGIME_CONTEXT_AUDIT.md` |
| STAGE3AZ-F4 | Low | **PARTIALLY RESOLVED** | Exact schemas, exact types, duplicate rejection, detachment, immutability verified; `gates`/`gate_metrics`/`decision_reason` not revalidated | `docs/STAGE3BB_SCHEMA_AND_IMMUTABILITY_AUDIT.md` |

### New Stage 3BB findings

1. **3BB-1 (High):** No independent trusted candle anchor. Source:
   `integrity.py:3108-3134`, `integrity.py:2123-2177`,
   `integrity.py:2065-2104`, `harness.py:490-516`.
   Tests: `test_stage3bb_f2_caller_candle_pair_is_not_anchored_to_trusted_identity`,
   `test_stage3bb_f2_expected_trust_anchor_rejects_untrusted_forged_candles`
   (fails), `test_stage3bb_f2_combined_accepts_forged_source_and_changes_g7_and_decision`,
   `test_stage3bb_f2_expected_combined_trust_anchor_rejects_forged_source_pair`
   (fails).
2. **3BB-2 (Medium):** Only candle `close` is bound by artifact evidence;
   `open`/`high`/`low`/`volume` are only internally validated. Source:
   `integrity.py:2123-2177`. Tests:
   `test_stage3bb_f2_interior_ohlc_and_volume_not_bound_by_embedded_closes`,
   `test_stage3bb_f2_ohlc_at_trade_entry_exit_bars_not_bound`,
   `test_stage3bb_f2_expected_full_ohlcv_identity_rejection` (fails).
3. **3BB-3 (Low):** `gates`, `gate_metrics`, and `decision_reason` accepted
   without schema/derivation revalidation. Source:
   `integrity.py:2947-2972`, `integrity.py:3013`. Tests:
   `test_stage3bb_f4_gate_report_fields_currently_not_revalidated`,
   `test_stage3bb_f4_expected_gate_metrics_schema_enforced` (fails).

## Independent synthetic verification

Fresh fixtures: `backend/tests/_stage3bb_independent_fixtures.py`. This module
does not import any Stage 3BA test helper. It constructs synthetic BTCUSDT 4h
candles from closed-form arithmetic and independently recomputes accounting,
curve marks, drawdown, SMA200/ATR20 regime labels, and half-year summaries with
explicit `Decimal` arithmetic.

Covered cases:

- profitable synthetic long trade;
- losing gap-stop trade (`crash_bar` fixture);
- open-position mark-to-market sequence with `q6(quantity * close)`;
- drawdown sequence and G7 independent reconstruction;
- combined-period boundary and scaled validation curve/trades;
- regime-context example derived from candles;
- forged candle, forged mark, and post-validation mutation examples.

Positive controls (clean synthetic pair validation, zero-volume candle,
combined reconstruction, strict JSON roundtrip) all pass. Independently
computed cash, holdings, quantity, gross PnL, fees, total cost, net PnL,
equity, marks, drawdown, and gate inputs match the harness output exactly.

## Test and static verification

All pytest runs used one worker (`-o addopts='' -p no:xdist`), fresh synthetic
fixtures only, `PYTHONPATH=.:backend`. Commands are recorded in
`docs/research/stage3bb/independent_audit.json`.

| Verification | Result |
| --- | --- |
| Stage 3BB suite `test_stage3bb_independent_audit.py`, seeds `0`, `1`, `999` | 41 collected; **37 passed, 4 failed** under each seed |
| Stage 3BA suite `test_stage3ba_remediation.py`, seeds `0`, `1`, `999` | 54 passed under each seed |
| Targeted required suites (3BB + 3BA + 3AZ/3AY/3AX/3AS/3AT/3AU/3AV/3AW/3AQ/3AR/3AL/3AM), seeds `0`, `1`, `999` | 812 collected; **808 passed, 4 failed** under each seed |
| Full relevant `backend/tests/test_stage3*.py` excluding `test_stage3q_operational_invariants.py`, seed `0` | 870 collected; **866 passed, 4 failed** |
| Ruff check (`stage3as`, 3BB test/fixtures) | `All checks passed!` |
| Ruff format check | `10 files already formatted` |
| Strict mypy `backend/app/services/backtest/stage3as` | `Success: no issues found in 8 source files` |
| Frozen hash verification | all three frozen values match |
| Excluded suite | `backend/tests/test_stage3q_operational_invariants.py` — unrelated Docker/PostgreSQL operational environment test, excluded as in prior stages |

### Failures (honestly reported)

The four Stage 3BB expectation tests fail because the current implementation
does not meet the asserted security property:

1. `test_stage3bb_f2_expected_full_ohlcv_identity_rejection` — mutating an
   interior candle `open` with unchanged `close` is accepted.
2. `test_stage3bb_f2_expected_trust_anchor_rejects_untrusted_forged_candles` —
   a matching forged artifact/candle pair is accepted.
3. `test_stage3bb_f2_expected_combined_trust_anchor_rejects_forged_source_pair` —
   `combine_period_results` accepts a forged source pair.
4. `test_stage3bb_f4_expected_gate_metrics_schema_enforced` — `gates=None`
   and forged `gate_metrics` are accepted.

These are new audit findings, not regressions. No test was deleted, skipped,
weakened, or converted to xfail. All prior Stage 3AS–3AZ regression suites
pass.

## Previous protections

All Stage 3AV (A1/A2/B1/B2/B3), Stage 3AX (R1/R2/R3), and Stage 3AZ
protections pass in the required suites. Frozen configuration enforcement,
sample-floor enforcement, forbidden OHLCV parsing boundary, forbidden period
and range rejection before file access, and synthetic overlap rejection are
verified. See `docs/STAGE3BB_PREVIOUS_PROTECTIONS_AUDIT.md`.

## Forbidden data boundary

Confirmed respected: zero historical OHLCV rows loaded, zero backtests or
candidate evaluations run, no development/validation evaluation,
quarantine untouched, untouched-test untouched. Only source inspection and
fresh synthetic fixtures were used. See
`docs/STAGE3BB_FORBIDDEN_DATA_BOUNDARY_AUDIT.md`.

## Remaining risks and limitations

- The central unresolved risk is that market-price provenance is caller
  self-consistent rather than independently authenticated. Any consumer that
  trusts a validated artifact or combined result produced from forged
  artifact/candle pairs receives an unsafe G7/decision.
- Full OHLCV identity is not bound; only close evidence is compared. Execution
  bar opens are not re-derived.
- Report-only gate fields are not revalidated.
- This audit did not modify implementation or frozen files. Corrections must
  occur in a separate remediation stage and be followed by a fresh independent
  audit.
- A PASS was not possible; this audit does not authorize historical
  evaluation, development/validation evaluation, quarantine/untouched-test
  access, or Stage 3BC.
