# Stage 3AU Sample-Size Integrity Remediation

## Scope

This document records resolution of Stage 3AT **Finding B**: a caller-supplied
sample-size override could bypass the preregistered G2 sample-size floors.

The frozen sample-size requirements remain unchanged:

- At least 60 combined development + validation trades.
- At least 20 validation trades.
- At least 8 distinct entry quarters.
- A missing floor yields `INCONCLUSIVE`, never `PASS`.

No preregistered economic threshold or strategy rule was changed.

## Original Stage 3AT exploit

Stage 3AT demonstrated that:

```python
evaluate_candles(
    candles,
    period_label="synthetic",
    sample_size=SampleSize(total_trades=60, validation_trades=20, entry_quarters=8),
)
```

could report `G2 = PASS` while the generated artifact contained only one actual
trade. `evaluate_candles` trusted the caller-supplied `SampleSize` verbatim for
the G2 gate counts.

## Root cause

- The public `evaluate_candles` API accepted an arbitrary `sample_size` object.
- Gate metrics copied those caller-supplied counts directly.
- `combine_period_results` did not validate that serialized trade counts and
  statistics matched the actual trade rows.

## Correction

1. The public `sample_size` parameter was removed from `evaluate_candles` and is
   absent from `combine_period_results`, `run_authorized_evaluation`, and
   `run_authorized_development_and_validation`. Callers now receive `TypeError`
   if they attempt to pass it.
2. `evaluate_candles` derives sample-size counts exclusively from the generated
   base-scenario `RunResult` trade artifacts and from entry-quarter clusters
   computed from those trades' entry timestamps.
3. `combine_period_results` derives:
   - combined trade count from validated development + validation trade rows;
   - validation trade count from validated validation trade rows;
   - distinct entry-quarter count from the combined trades' entry timestamps.
4. Source artifact validation (`_validated_source_trades`) rejects:
   - `candidate.trade_count` differing from the actual trade row count;
   - `statistics.trade.trade_count` differing from the actual trade row count;
   - duplicate `trade_id` values;
   - duplicate economic/timestamp signatures;
   - missing, extra, malformed, or type-invalid trade fields;
   - invalid bar indices or indices outside `bars_processed`;
   - trades whose entry or exit timestamps fall outside their source period;
   - artifact initial equity differing from the frozen config;
   - final equity that does not reconcile to initial equity plus trade net P&L.
5. Serialized quarter metadata and input `gate_metrics` are ignored for gate
   derivation; gates are rebuilt from the validated trade rows.
6. Empty trade lists produce zero counts and therefore `INCONCLUSIVE` under G2.
7. Rejected entry orders (`entry_skipped` events) and non-filled signals are not
   present in the candidate's completed `trades` artifact and therefore cannot
   be counted as completed trades.
8. The `SampleSize` dataclass remains exported only as an internal/reporting
   carrier; it cannot be supplied to any evaluation entry point.

## Regression tests

Added in `backend/tests/test_stage3au_remediation.py`:

- `test_finding_b_public_api_exposes_no_sample_size_override`
- `test_finding_b_one_trade_cannot_pass_g2_or_overall_decision`
- `test_finding_b_combined_g2_uses_actual_artifact_trades_only` (parametrized
  across exact PASS floor boundary and each missing-floor variant)
- `test_finding_b_fake_summary_and_report_counts_are_ignored_or_rejected`
- `test_finding_b_duplicate_trades_cannot_inflate_counts`
- `test_finding_b_incomplete_and_inconsistent_trade_artifacts_cannot_pass`
- `test_finding_b_quarter_count_is_derived_from_entry_timestamps`
- `test_finding_b_rejected_orders_and_empty_artifacts_never_count_as_trades`

The Stage 3AT finding test
`test_finding_b_caller_sample_size_cannot_override_actual_counts` was promoted
to assert that the override is rejected by the public API and that a one-trade
artifact does not yield G2 PASS.

## Verification result

All listed tests pass. The exact Stage 3AT exploit now raises `TypeError`.
Exact floor boundaries (60/20/8) yield G2 PASS; each below-floor variant yields
G2 INCONCLUSIVE. Fabricated counts, duplicate rows, incomplete rows, inconsistent
final equity, out-of-period trades, empty artifacts, and rejected orders cannot
produce a G2 PASS or an overall PASS.
