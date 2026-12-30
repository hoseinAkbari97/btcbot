# Stage 3BA F2 — Market-Price and Mark-to-Market Provenance

## Finding

**STAGE3AZ-F2 (high):** the Stage 3AZ re-audit showed that open-bar curve
`position_value` marks were checked only for positivity and the accounting
identity `equity == cash + position_value`. Rewriting marks consistently in
both the base scenario evidence and `candidate.mark_to_market_curve` (with
derived benchmark exposure metadata updated) passed validation and changed
`max_drawdown`, flipping gate G7 and the combined decision from `PASS` to
`FAIL` without changing any trade, event, cash flow, or candle. In addition,
benchmark reference prices and trend/volatility context labels were
artifact-only and not bound to market closes.

## Root cause

The serialized artifact did not carry canonical market close evidence. Curve
marks were self-consistent but unbound to any candle, and the harness did not
require or bind source artifacts to externally loaded authoritative candles
during two-period combination. External candle binding was optional, so
artifact-only uploads could still establish mark, benchmark, and regime
validity solely through self-consistency.

## Remediation implemented

### 1. Versioned candle-close evidence in every artifact

`harness.py:evaluate_candles` now emits scenario evidence schema
`stage3ba-scenario-evidence-v2` with:

- `candle_closes`: one canonical exact decimal string per processed bar,
  positive and finite, validated against the artifact's frozen period length;
- `market_data_sha256`: SHA-256 over the canonical close sequence using the
  explicit domain prefix `b"stage3ba-candle-closes-v1\n"` and a newline after
  each close (`market_data_closes_digest` in `integrity.py`);
- `scenarios`: the complete per-cost-scenario trade, event, curve, and
  reconciliation evidence.

The schema key set is exact. Non-canonical decimal spellings, floats, zero or
negative closes, wrong-length arrays, malformed digests, and digest mismatches
are rejected.

### 2. Curve marks are bound to candle closes

`_validate_curve_ledger` replays every bar of every cost scenario from
initial equity `1000` using canonical trades and events. On every open-position
bar it requires:

```
position_value == q(quantity * candle_closes[bar])   (6dp, ROUND_HALF_UP)
```

Flat bars must report zero position value; cash, equity identity, final cash,
and final equity must reconcile exactly. Candidate `mark_to_market_curve` must
equal the base scenario curve. Exposure fractions, average/max exposure,
benchmark exposure fractions, drawdown, G7, and the combined decision are
therefore derived from candle-bound marks rather than rewriteable raw marks.

### 3. Event and benchmark references are bound

- Every `entry_signal` event `close` is checked against
  `candle_closes[signal bar]`, and the signal bar timestamp crosses the trade
  lifecycle.
- Benchmark entry/exit reference prices must equal the first authoritative
  candle `open` and final authoritative candle `close`.
- Trend/volatility context reports are recomputed from authoritative candles,
  including the SMA200 slope and ATR20 context labels.

### 4. Mandatory authoritative candle binding through the harness

Authoritative candles are now **mandatory** at both validation entry points:

- `validate_source_artifact(output, expected_label=..., candles=...)` rejects
  `candles=None`, strings/bytes, mappings, non-sequences, and wrong-length
  sequences. There is no artifact-only validation path.
- `combine_period_results(dev, val, development_candles=...,
  validation_candles=...)` rejects missing either candle sequence before any
  artifact result is imported or combined.
- `run_authorized_development_and_validation` loads each period's candles once,
  evaluates from those exact candles, and threads them into combination.

Every authoritative candle must be an exact `CandleData` instance (subclasses
and duck-typed objects are rejected) with exact `Decimal` OHLC/volume fields,
`symbol == "BTCUSDT"`, `timeframe == 4h`, `is_closed is True`, expected
`open_time` and `close_time`, finite positive open/high/low/close, non-negative
finite volume, valid high/low ordering, and a close exactly equal to the
artifact's embedded `candle_closes` entry. Curve marks, event signal closes,
benchmark references, and regime context evidence are all derived from or
checked against these mandatory authoritative candles. Wrong, missing, extra,
reordered, duplicate, zero (except volume), negative, non-finite, wrong-symbol,
wrong-timeframe, open-candle, wrong-timestamp, or inconsistent OHLC values are
rejected.

Self-consistent forged embedded closes and digests therefore cannot establish
mark validity or gate G7; they are rejected because they contradict the
mandatory external candles. The combined processing path cannot import
unverified marks.

## Regression coverage

Stage 3BA tests cover rewrite of open marks to `0.000001`, `1000000`, and a
1-tick perturbation; event signal-close rewriting; digest/schema/length/
canonicality/positivity mutations; self-consistent forged embedded closes and
digest with valid G7 claim; mandatory candle omission rejection; authoritative
candle schema/identity/OHLC/volume/subclass mismatches; quantity/cash/equity/
position/missing/reordered/duplicate-timestamp mark mutations; combined
tampering on either period and wrong-period candles; and the authorized
two-period entry point with matching and tampered external candles. Prior
test callers that invoked these functions without candles were updated to pass
explicit synthetic authoritative candles as test plumbing, not production
weakening. The promoted Stage 3AZ F2 tests now assert rejection of the previous
mark-rewrite reproduction.
