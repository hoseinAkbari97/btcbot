# Stage 3AW Period Membership Integrity (Finding B2)

## Finding

`STAGE3AV-B2`: `combine_period_results` accepted arbitrary adjacent
development/validation split metadata and a fabricated validation label.  A
constructed 60/20/8 artifact pair dated 2021-2022 and 2022-2023 instead of the
frozen Stage 3AP splits could yield a G2 PASS.

## Original exploit

Stage 3AV built synthetic artifacts with adjacent custom windows
(`2021-01-01..2022-01-01` labeled development and
`2022-01-01..2023-01-01` labeled validation) and 4380 bars each.  The only
relationship checked was `development.end_exclusive == validation.start`, so
the fabricated pair was accepted.

## Root cause

Period membership was checked only for internal artifact consistency relative to
self-declared start/end metadata.  The harness did not pin artifact labels,
boundaries, bar counts, and trade timestamps to the frozen Stage 3AP splits.

## Trust-boundary correction

`backend/app/services/backtest/stage3as/config.py` retains the exact frozen
splits:

| Label | Start inclusive | End exclusive | Bars |
| --- | --- | --- | --- |
| `development` | `2021-01-01T00:00:00+00:00` | `2023-01-01T00:00:00+00:00` | 4380 |
| `validation` | `2023-01-01T00:00:00+00:00` | `2024-01-01T00:00:00+00:00` | 2190 |
| `quarantine` | `2024-01-01T00:00:00+00:00` | `2024-07-01T00:00:00+00:00` | forbidden |
| `test_untouched` | `2024-07-01T00:00:00+00:00` | `2026-09-01T00:00:00+00:00` | forbidden |

`backend/app/services/backtest/stage3as/integrity.py` enforces:

- `extract_period_metadata`: artifact must have an object `period`, label must
  equal the expected artifact label, start/end must be valid UTC-aware
  timestamps, `bars_processed` must be a positive exact integer,
  `authorized_historical_period` must be `True`, and `test_period_touched` and
  `quarantine_touched` must be `False`.
- `validate_period_window`: artifact start/end must equal the frozen
  `SPLITS[expected_label]` boundaries, `bars_processed` must equal
  `EXPECTED_PERIOD_BARS[expected_label]`, and frozen start + 4h * bars must
  equal frozen end.  Forbidden labels are not accepted by the pipeline.
- `validate_trade_time_and_bar`: for each canonical trade, entry execution
  timestamp must satisfy `start <= entry_time < end_exclusive` using only the
  frozen boundaries.  Exit time must be within the frozen window with
  end-of-data liquidation on the final bar using `start + 4h * bars`; signal
  and entry must obey one-bar latency; bar indices must be valid,
  non-negative, ordered, and consistent with timestamps; holding bars must
  match; stop-loss must have no exit signal timestamp; non-stop exits must have
  matching signal/execution timestamps; exit cannot precede entry.
- `combine_period_results` still requires the frozen windows to be adjacent
  (`development.end_exclusive == validation.start`), which is guaranteed by the
  frozen pins, and both artifacts are fully validated before any pooled results
  are produced.

Metadata counts or labels cannot alter membership; membership is derived from
canonical entry execution timestamps and frozen boundaries.

## Regression tests

Promoted from strict xfail to passing in
`backend/tests/test_stage3av_independent_audit.py`:

- `test_residual_finding_b_fabricated_split_and_validation_label_rejected`

Added in `backend/tests/test_stage3aw_trust_boundary.py`:

- `test_trade_at_end_boundary_outside_source_period_rejected`
- `test_forbidden_period_label_cannot_masquerade_as_development`
- `test_validation_trade_in_development_window_rejected`
- `test_valid_frozen_synthetic_artifacts_combine_and_short_sample_is_inconclusive`
  (frozen development/validation windows yield G2 INCONCLUSIVE at 1+1 trades
  and PASS at 40+20 trades)
- `test_artifact_provenance_mismatch_rejected` (including schema/strategy)
- `test_non_object_artifact_and_embedded_config_rejected`

Existing Stage 3AU/3AV tests that construct valid frozen-period fixtures were
updated to use exact frozen boundaries/bar counts and coherent execution events
without weakening assertions.

## Independent verification evidence

- Fabricated adjacent windows and wrong validation bar counts are rejected.
- A quarantine label masquerading as development is rejected even with
  `authorized_historical_period` set true.
- Trades at the exact exclusive end boundary or in the other frozen split are
  rejected.
- Valid development/validation artifacts built on frozen windows combine and
  produce derived G2 results consistent with actual unique trades and quarters.

## Residual risk

Date-based membership assumes valid UTC-aware timestamps and frozen 4h bar
spacing, which are enforced.  No Stage 3AW code accesses historical data to
re-check candle contents; historical evaluation with real data remains
separately unauthorized and must validate candles through the existing loader
when eventually authorized.
