# Stage 3BB — Combined-Period Trust Audit

## Verdict

**Combined-period arithmetic and tamper rejection are verified, but the
combined path inherits the F2 provenance gap**: a forged source
artifact/candle pair for either period is accepted, and the combined G7 and
decision change accordingly.

## Audited implementation

- `backend/app/services/backtest/stage3as/harness.py:490`
  `combine_period_results`:
  - requires both `development_candles` and `validation_candles` (rejects if
    either is `None`);
  - validates both complete artifacts through `validate_source_artifact`
    before deriving anything;
  - requires `development.window.end_exclusive == validation.window.start`
    (no gap/overlap);
  - scales validation pooled monetary fields by
    `development_final / 1000`; re-derives combined curve, daily curve,
    portfolio bootstraps, trade statistics, folds, drawdown, scenario returns,
    benchmark chaining, sample counts, gate metrics, gates, decision;
  - returns a deep copy detached from the source objects.
- `backend/app/services/backtest/stage3as/harness.py:778`
  `run_authorized_development_and_validation` loads each period's candles once
  and threads those exact objects into evaluation and combination.

## Independent attacks and results

| Attack | Test | Result |
| --- | --- | --- |
| Independent reconstruction of combined curve, scaling, trade counts, final equity, pooled PnL, drawdown | `test_stage3bb_f2_combined_period_independent_reconstruction` | exact match |
| Missing either candle sequence | `test_stage3bb_f2_combined_rejects_tampering_missing_and_wrong_period_candles` | rejected |
| Forged validation artifact with valid validation candles | same | rejected |
| Forged development mark with valid development candles | same | rejected |
| Mark/cash tampering on either side | same | rejected |
| Wrong-period/swapped candles; duplicate boundary candle | same | rejected |
| Valid source A + valid source B with incompatible candle identities | same cases cover wrong period/duplicate boundary | rejected |
| Mutation between validation and combination (artifact/candle) | `test_stage3bb_f4_mutation_between_validation_and_combine_rejected` | rejected |
| Combined result detached from source object mutation | `test_stage3bb_f2_combined_result_is_detached_from_source_objects` | verified |
| Combined regime half-year re-derived; source regime forged rejected | `test_stage3bb_f3_regime_detached_and_combined_half_year_rederived` | verified |
| **Forged source pair accepted and changes combined G7/decision** | `test_stage3bb_f2_combined_accepts_forged_source_and_changes_g7_and_decision` | **accepted** (finding) |
| **Expectation: forged source pair must be rejected** | `test_stage3bb_f2_expected_combined_trust_anchor_rejects_forged_source_pair` | **fails** |

## Why the forged pair is accepted

`combine_period_results` delegates to `validate_source_artifact`, which
validates consistency between the supplied artifact and the supplied candles.
Neither the artifact nor the candle sequence is anchored to an independently
trusted dataset or fixture identity. In the failing expectation test:

- `crash_dev` is a synthetic development candle sequence with a crash bar and
  its matching artifact (G7 `FAIL`, different final equity);
- `base_val` is a valid validation pair;
- `combine_period_results(crash_artifact, val_artifact,
  development_candles=crash_candles, validation_candles=val_candles)` is
  accepted;
- `test_stage3bb_f2_combined_accepts_forged_source_and_changes_g7_and_decision`
  shows the combined G7 flips PASS -> FAIL and an alternative forged sample
  pair changes the combined decision (`FAIL` vs `INCONCLUSIVE`).

## Assessment

- Pooled arithmetic, chronology boundary, and tamper detection relative to
  supplied evidence are correct and independently reproduced.
- Chronology/identity compatibility across periods is enforced only through
  exact timestamps and candle length; two independently valid synthetic pairs
  with different prices are compatible. There is no trusted dataset identity
  binding "period A candles" and "period B candles" to the same frozen
  dataset.
- Combined processing therefore cannot guarantee that G7 or the decision is
  derived from authoritative market data.
