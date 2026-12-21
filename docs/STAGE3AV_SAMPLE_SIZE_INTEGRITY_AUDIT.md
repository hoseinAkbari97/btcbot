# Stage 3AV Sample-Size Integrity Audit (Finding B)

## Decision for this finding

**PARTIALLY RESOLVED — THREE SPECIFIC RESIDUAL ISSUES REMAIN (B1, B2, B3)**

The original caller-supplied `sample_size` override is removed, and counts are
normally derived from validated trade artifacts. However, adversarial artifact
manipulation can still inflate or misattribute counts in specific ways.

## Original Stage 3AT exploit

Stage 3AT demonstrated that a caller could pass fabricated sample counts into
evaluation (for example `SampleSize(total_trades=60, validation_trades=20,
entry_quarters=8)`) against a run with one actual trade, causing the G2
sample-size gate to reflect supplied values rather than actual validated output.

## Stage 3AU correction audited

- The public `sample_size` parameter was removed from public evaluation and
  combination APIs.
- G2 counts are derived from validated `candidate.trades` rows and entry
  execution timestamps.
- Artifact consistency checks reject mismatched `candidate.trade_count` or
  `statistics.trade.trade_count`, incomplete/missing trade fields, unreconciled
  final equity, wrong initial equity, out-of-period trades, exact duplicate
  rows/trade IDs, and empty/skipped outputs as zero completed trades.

## Independent reproduction attempts

1. **Original exploit.** Inspected signatures of `evaluate_candles`,
   `combine_period_results`, `run_authorized_evaluation`, and
   `run_authorized_development_and_validation`: no `sample_size` parameter.
   Passing `sample_size=SampleSize(60, 20, 8)` raises `TypeError`.
2. **One actual trade.** Target fixture produced 1 trade, G2 observed values
   `total_dev_val_trades=1`, `validation_trades=1`, `entry_quarters=1`, and G2
   status `INCONCLUSIVE`; overall decision `INCONCLUSIVE`.
3. **Floor boundaries.** Hand-built artifact pairs verified:
   - 40/20 with 8 distinct quarters → G2 PASS;
   - 39/20, 40/19, 40/20 with 7 quarters, 20/10, and 0/0 → G2 INCONCLUSIVE.
4. **Fake metadata ignored.** Injected `entry_quarter_count=99`, fake quarter
   lists, fabricated `gate_metrics` 60/20/8, and forged `G2=PASS` metadata into
   development artifacts; combined G2 still reflected actual derived counts.
   Moving validation timestamps into one quarter reduced derived count to the
   actual number of quarters used.
5. **Inconsistent/duplicate artifacts rejected.** Tested fabricated candidate
   `trade_count`, fabricated statistics count, missing `net_pnl` field,
   unreconciled final equity, changed candidate initial equity, out-of-period
   timestamps, exact duplicate row, and duplicate trade ID. Each raised
   `ValueError`.
6. **Skipped/empty outputs.** A synthetic gap-up entry produced zero trades and
   an `entry_skipped` event; G2 INCONCLUSIVE. Empty combined artifacts produce
   zero counts and INCONCLUSIVE.
7. **Formatting-variant duplicate (residual B1).** Appended a copy of an
   existing trade with a new trade ID and `quantity` formatted as
   `"3.7890790"` instead of `"3.789079"`. The raw-string signature check did
   not recognize the semantically identical row; `combine_period_results`
   accepted it and counted 31 trades instead of 30.
8. **Arbitrary split/validation label (residual B2).** Constructed a pair with
   development period `2021-01-01..2022-01-01` and validation period
   `2022-01-01..2023-01-01` with 40/20 trades and 8 quarters. Despite neither
   period matching the frozen Stage 3AP splits (`2021-01-01..2023-01-01` and
   `2023-01-01..2024-01-01`), `combine_period_results` accepted the artifacts
   and returned G2 PASS with observed 60/20/8. Its overall decision was FAIL on
   other gates, but the sample-size gate was bypassed.
9. **Injected trade contradicting skipped event (residual B3).** Took a
   skipped-entry output (0 trades plus `entry_skipped` event), relabeled it as
   development, injected one trade row and matching `trade_count=1`/summary
   count, paired it with a zero-trade validation artifact, and called
   `combine_period_results`. The injected trade was accepted and counted
   (combined trade count 1). `candidate.events` is not cross-checked.

## Regression tests

Passing direct assertions in `backend/tests/test_stage3av_independent_audit.py`:

- `test_finding_b_original_sample_size_override_exploit_is_removed`
- `test_finding_b_derived_counts_and_floor_boundaries` (6 cases)
- `test_finding_b_quarter_metadata_and_gate_metrics_are_ignored`
- `test_finding_b_inconsistent_fabricated_and_duplicate_artifacts_rejected`
- `test_finding_b_skipped_orders_and_empty_artifacts_never_count`

Strict xfail regressions documenting residuals:

- `test_residual_finding_b_formatting_variant_duplicate_inflates_count`
- `test_residual_finding_b_fabricated_split_and_validation_label_rejected`
- `test_residual_finding_b_injected_trade_contradicting_skipped_event_rejected`

## Audit result and remaining risk

- Removing the public override and deriving ordinary counts from validated trade
  rows blocks the original Stage 3AT exploit: **verified**.
- Residual B1 risk: duplicate signature comparison uses raw strings instead of
  canonicalized numeric/field values, allowing equivalent decimal formatting to
  inflate trade counts.
- Residual B2 risk: `combine_period_results` does not verify that source period
  labels, bars, and timestamps match the authoritative frozen development and
  validation split boundaries. Forged artifacts can claim a `"validation"`
  label for an arbitrary non-frozen range and produce G2 PASS if 60/20/8 rows
  are supplied.
- Residual B3 risk: combined validation does not require consistency between
  serialized events (for example `entry_skipped`) and trades; injected trades
  can contradict the run's own event log and still count.
- Until B1-B3 are corrected and re-audited, sample-size counts are not fully
  trustworthy for hostile artifacts.
