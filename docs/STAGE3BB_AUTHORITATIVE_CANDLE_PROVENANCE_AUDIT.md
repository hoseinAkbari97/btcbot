# Stage 3BB — Authoritative Candle Provenance Audit

## Verdict

**HIGH-SEVERITY FINDING REMAINS: candle authenticity is NOT independently
established.** The implementation enforces consistency between two
caller-supplied objects (the artifact and the candle sequence). It does not
establish that either object came from the frozen authoritative dataset or an
independently trusted fixture identity.

Secondary finding: only candle `close` is bound by embedded artifact evidence;
`open`, `high`, `low`, and `volume` are checked for internal OHLC validity
only.

## What the implementation actually checks

Source locations:

- `backend/app/services/backtest/stage3as/integrity.py:3108`
  `validate_source_artifact` requires a non-None sequence of candles
  (line 3128), then calls `_validate_authoritative_candles`.
- `backend/app/services/backtest/stage3as/integrity.py:2123`
  `_validate_authoritative_candles` requires, per bar:
  - exact `CandleData` instance (not subclass), exact `Decimal` OHLC/volume;
  - `symbol == "BTCUSDT"`, `timeframe == H4`, `is_closed is True`;
  - exact `open_time`/`close_time` at the expected 4h grid;
  - finite positive open/high/low/close, finite non-negative volume;
  - `high >= max(open, close)`, `low <= min(open, close)`, `high >= low`;
  - `close == canonical_closes[index]` from the artifact's
    `scenario_evidence.candle_closes`.
- `backend/app/services/backtest/stage3as/integrity.py:2065`
  `_validate_candle_closes` validates the artifact's own `candle_closes` and
  recomputes `market_data_sha256` with domain prefix
  `stage3ba-candle-closes-v1` (digest helper at `integrity.py:234`).
- `backend/app/services/backtest/stage3as/harness.py:490`
  `combine_period_results` requires both candle sequences and validates both
  source artifacts through the same path.
- `backend/app/services/backtest/stage3as/harness.py:778`
  `run_authorized_development_and_validation` loads candles via
  `_load_authorized_period_candles` and threads those objects into
  `evaluate_candles` and `combine_period_results`.

The artifact contains **no** dataset fingerprint, dataset SHA-256, file
identity, or fixture identity. It carries only `market_data_sha256`, a hash
computed over the artifact's own `candle_closes` list. A digest recomputed from
caller-supplied data is self-reported metadata, not an independent trust
anchor.

## Independent reproduction

Fixtures: `backend/tests/_stage3bb_independent_fixtures.py`
(`make_synthetic_candles`, `synthetic_period`). All candles are closed-form
synthetic arithmetic starting at the frozen split start; no historical row is
read.

### Attack 1 — complete forged pair with matching schema

`test_stage3bb_f2_expected_trust_anchor_rejects_untrusted_forged_candles`
(fails against current implementation):

- `synthetic_period("development", crash_bar=260, crash_divisor=6)` builds a
  fresh synthetic candle sequence and an artifact generated from that exact
  sequence.
- `validate_source_artifact(artifact, expected_label="development",
  candles=candles)` **accepts** the pair even though no trusted dataset or
  fixture identity was checked.
- `test_stage3bb_f2_caller_candle_pair_is_not_anchored_to_trusted_identity`
  confirms the artifact JSON has no `dataset`/`fingerprint`/`fixture` key.

### Attack 2 — forged pair changes G7 and value

The same forged base-vs-crash pair is accepted twice and produces different
results (`test_stage3bb_f2_expected_trust_anchor_rejects_untrusted_forged_candles`,
`test_stage3bb_f2_combined_accepts_forged_source_and_changes_g7_and_decision`):

- clean development pair: G7 `PASS`, final equity differs;
- crash-bar pair: G7 `FAIL`, `max_drawdown > 0.40`, different final equity.

Because validation checks only consistency between artifact and supplied
candles, an attacker who controls both can choose the economic outcome.

### Attack 3 — interior OHLC/volume not bound

`test_stage3bb_f2_interior_ohlc_and_volume_not_bound_by_embedded_closes`
(**accepted**):

- mutate `candles[260].open`, `.high`, `.low`, or `.volume` while keeping
  `close` and valid OHLC ordering;
- `validate_source_artifact` accepts all four mutations.

`test_stage3bb_f2_ohlc_at_trade_entry_exit_bars_not_bound` (**accepted**):

- mutate the `open` of the trade entry bar, or `open`/`low`/`high` of the
  exit bar;
- validation accepts because execution prices are not re-derived from OHLC and
  only `close` is embedded.

`test_stage3bb_f2_expected_full_ohlcv_identity_rejection` (fails against
current implementation) asserts the desired rejection.

### Attacks that ARE correctly rejected

`test_stage3bb_f2_authoritative_candle_schema_attacks_rejected`:

- missing/None/string/mapping/wrong-length/extra candles;
- wrong `close`, symbol, timeframe, open flag, timestamps;
- zero open, `NaN` close, invalid high/low, negative/`Infinity` volume;
- `Decimal`/`CandleData` subclasses and raw dict/object;
- reordered, duplicated, adjacent-swapped candles;
- wrong-period candles (validation-period candles against development
  artifact).

`test_stage3bb_f2_self_consistent_embedded_closes_forgery_rejected_by_candles`:

- rewrite embedded close and recompute `market_data_sha256` consistently;
  rejected because it contradicts the supplied candles.

`test_stage3bb_f2_combined_rejects_tampering_missing_and_wrong_period_candles`
(cross-references):
- forged validation artifact with untouched trusted validation candles rejected;
- forged development mark with trusted development candles rejected;
- mark tampering on either side rejected;
- swapped/wrong-period candles and duplicate boundary candle rejected.

## Assessment

| Question | Answer |
| --- | --- |
| Is candle evidence mandatory? | Yes, for `validate_source_artifact` and both periods of `combine_period_results`. |
| Is full candle schema/identity checked? | Schema, symbol, timeframe, timestamps, OHLC ordering, exact Decimal, close equality. Full OHLC/volume identity is not bound. |
| Is candle authenticity established? | **No.** Only consistency between caller-supplied candles and caller-supplied artifact metadata. There is no independent dataset/fixture identity anchor. |
| Does the content hash help? | Only for internal consistency. The digest is recomputable from the same caller-supplied closes; it is not self-authenticating. |
| Can a forged pair change G7/decision? | **Yes**, as shown by the crash-pair reproduction. |

## Required correction (separate remediation stage)

1. Bind validation to an independently trusted identity: e.g. a pinned dataset
   SHA-256/fingerprint or trusted fixture identity supplied out-of-band, or
   reconstruct/verify the full candle set from the authoritative frozen dataset
   at validation time (within the permitted data boundary).
2. Bind full OHLCV identity, or explicitly document and enforce that only
   close/execution fields are in the trust boundary; reject mutations that
   affect execution references.
3. Re-audit after correction; this audit does not modify implementation.
