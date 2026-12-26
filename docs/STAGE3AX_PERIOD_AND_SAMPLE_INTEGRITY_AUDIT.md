# Stage 3AX Period and Sample Integrity Audit

## Scope and result

This audit independently re-tested Stage 3AV B2 (fabricated split metadata and
sample counts) and verified frozen period membership, half-open boundary
handling, sample-size derivation from canonical trades, and G2 gate boundaries.
The Stage 3AV exploit is blocked by Stage 3AW. No new period-membership defect
was found; the economic-trade gap `STAGE3AX-R3` still allows fabricated
economically impossible trades to satisfy sample counts.

## B2 — frozen split and sample derivation

- **Original exploit:** `combine_period_results` accepted arbitrary adjacent
  development/validation split metadata and fabricated validation labels, so
  invented 60/20/8 artifact counts could yield a G2 PASS outside the frozen
  Stage 3AP windows.
- **Independent reproduction:** fresh synthetic artifacts with 40 development
  and 20 validation trades were prepared from new synthetic candles and mutated
  with fabricated development split dates (`2021-01-01` to `2022-01-01`), wrong
  bar count, quarantine label, boundary entry timestamp at the development end,
  validation trade moved into the development window, and G2 sample-boundary
  matrices. Reports and `gate_metrics` were also tampered to claim 60/20/8
  counts while canonical trades contained fewer rows.
- **Stage 3AW correction:** `extract_period_metadata` requires exact label,
  timestamp types, authorized flag true, test/quarantine touched false, and
  positive integer bars. `validate_period_window` requires exact frozen split
  start/end and exact frozen bar counts (`development=4380`,
  `validation=2190`). `validate_trade_time_and_bar` derives membership solely
  from the canonical entry execution timestamp in the half-open interval
  `[start, end_exclusive)`, enforces bar indices, one-bar signal-to-entry
  latency, holding bars, signal/entry/exit timestamps, `end_of_data_liquidation`
  on the final bar only, and stop-loss signal timestamp rules. Sample
  `trade_count`, `validation_trade_count`, and `entry_quarter_count` are derived
  from canonical validated trades; caller sample-size overrides are absent.
- **Independent verification:** fabricated period metadata, wrong bar count,
  and forbidden labels all raised `ValueError`. A trade entering exactly at the
  development end boundary was rejected; a validation trade placed in the
  development window was rejected. Independent 40/20/8 artifacts produced
  G2 `PASS`; fabricated report/gate counts could not override canonical counts.
  Lower sample counts always produced G2 `INCONCLUSIVE` and combined decision
  `INCONCLUSIVE`.
- **Regression test result:** passed
  (`test_b2_fabricated_splits_labels_and_bar_counts_rejected`,
  `test_b2_membership_derived_from_entry_timestamp_and_half_open_window`,
  `test_b2_report_metadata_cannot_override_derived_counts`).
- **Residual risk:** no residual defect found specifically in B2 period
  membership or sample derivation. Serialized artifacts still rely on R3
  economic validation to prevent impossible trades from counting.

## Independently verified sample-floor boundaries

The audit derived expected gate behavior from the frozen thresholds and
checked all boundary classes:

| Total trades | Validation trades | Entry quarters | Expected G2 | Combined decision in test |
| ---: | ---: | ---: | --- | --- |
| 0 | 0 | 0 | INCONCLUSIVE | INCONCLUSIVE |
| 40 | 0 | 4 | INCONCLUSIVE | INCONCLUSIVE |
| 64 | 14 | 8 | INCONCLUSIVE (below admissibility) | INCONCLUSIVE |
| 65 | 15 | 8 | INCONCLUSIVE (admissible, below PASS floor) | INCONCLUSIVE |
| 69 | 19 | 8 | INCONCLUSIVE (below PASS floor) | INCONCLUSIVE |
| 70 | 20 | 8 | PASS | not constrained to INCONCLUSIVE |
| 59 | 20 | 8 | INCONCLUSIVE (total below 60) | INCONCLUSIVE |
| 60 | 20 | 8 | PASS | not constrained to INCONCLUSIVE |
| 60 | 1 | 5 | INCONCLUSIVE (validation below 15) | INCONCLUSIVE |
| 59 | 20 | 8 | INCONCLUSIVE (39+20 total 59) | INCONCLUSIVE |
| 60 | 20 | 7 | INCONCLUSIVE (quarters below 8) | INCONCLUSIVE |

Additional gate-table boundary checks independently confirmed:

- G2 uses admissibility floors 40/15 and PASS floors 60/20/8; unmet floors are
  always `INCONCLUSIVE`, never `FAIL`.
- G2 non-PASS takes decision precedence over non-critical `FAIL` gates, while
  critical G1/G14 `FAIL` takes precedence over G2 `INCONCLUSIVE`.
- G4 requires strictly `> 50` bp; G5 requires point estimate and lower CI
  strictly `> 0`; G6 requires base and conservative returns strictly `> 0`;
  G7 accepts drawdown `<= 0.40`; G9 requires candidate strictly greater than
  both cash and exposure-matched benchmark; G11 accepts top-1 share `<= 0.50`.
- G10 disagreement between block and clustered bootstrap sign/significance
  yields `INCONCLUSIVE`, not `FAIL`.

## Regression test result summary

- Stage 3AX period/sample tests: all direct assertions passed; sample-floor
  matrix full run as part of 95 passing tests plus 4 strict xfails.
- Required combined suites: **445 passed, 4 strict xfailed** under hash seeds
  `0`, `1`, and `999`, single worker.
- Protected Stage 3AL/3AM suites passed unchanged.

## Safety record

All fixtures were synthetic deterministic 4h candles or synthetic artifact
objects; no historical dataset file was loaded or parsed for evaluation.
Historical OHLCV rows accessed for evaluation: **0**; historical candidate
evaluations performed: **0**; quarantine accessed: **false**; untouched-test
accessed: **false**; DEMO/LIVE/production state modified: **false**.
