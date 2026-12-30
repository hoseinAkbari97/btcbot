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
bind source artifacts to externally loaded authoritative candles during
two-period combination.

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
- Benchmark entry/exit reference prices are validated arithmetically and, when
  authoritative candles are supplied, must equal the first candle `open` and
  final candle `close`.
- Trend/volatility context reports are recomputed from authoritative candles
  when supplied, including the SMA200 slope and ATR20 context labels.

### 4. Authoritative candle binding through the harness

`validate_source_artifact(..., candles=...)`,
`combine_period_results(..., development_candles=..., validation_candles=...)`,
and `run_authorized_development_and_validation` support authoritative candle
sequences. The authorized two-period entry point now loads each period's
candles once, evaluates from those exact candles, and threads them into
combination. Supplied authoritative candles must match length, bar timestamps,
open and close prices, positivity/finiteness, curve marks, event signal closes,
benchmark references, and regime context evidence. Wrong, missing, extra,
reordered, duplicate, zero, negative, or non-finite values are rejected.

## Residual limitation (explicit)

Artifact-only callers that do not supply authoritative candles can validate
internal consistency against the artifact's own signed-in-artifact close
evidence and digest, but cannot prove those close strings came from an external
market-data source. The authorized harness path supplies the authoritative
candles and closes that gap for real evaluation entry points; artifact-only
uploads remain bounded to internal self-consistency. This is documented in the
remediation report and decision rather than hidden.

## Regression coverage

Stage 3BA tests cover rewrite of open marks to `0.000001`, `1000000`, and a
1-tick perturbation; event signal-close rewriting; digest/schema/length/
canonicality/positivity mutations; authoritative candle mismatch, reorder,
missing/extra, non-positive, non-finite, and benchmark-reference mutation; and
the authorized two-period entry point with matching and tampered external
candles. The promoted Stage 3AZ F2 tests now assert rejection of the previous
mark-rewrite reproduction.
