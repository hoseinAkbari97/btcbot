# Stage 3BA F1 — Non-Finite Float Validation

## Finding

**STAGE3AZ-F1 (medium):** the Stage 3AZ re-audit demonstrated that
`_close_float` accepted `NaN` report floats because `abs(float(nan) - expected)
> tolerance` evaluates to false. The acceptance spanned scenario summary
`net_return`, candidate `net_return`, benchmark `total_return`, cash
`max_drawdown`, regime half-year `gross_expectancy_bp`, and ignored
`statistics.trade` report floats. A `NaN` in `regime_analysis` could then be
republished into the combined regime context report and break strict JSON
serialization.

## Root cause

The prior numeric helper validated the observed value's type but compared with a
floating-point expression that does not reject non-finite operands. Validation
was also scattered across individual report sections rather than enforced over
the complete serialized artifact before any report field was consumed.

## Remediation implemented

`backend/app/services/backtest/stage3as/integrity.py` now provides layered
non-finite protection:

1. **Whole-artifact exact-JSON pre-scan.** `_assert_finite_json` recursively
   validates the complete input artifact before provenance or report
   processing. Every `float` must satisfy `math.isfinite`; only exact JSON types
   (`dict`, `list`, `str`, `int`, `float`, `bool`, `None`) are permitted;
   non-string object keys, deep nesting, and non-JSON objects are rejected.
2. **Explicit finite check in numeric helpers.** `_close_float`,
   `_close_float_or_none`, `_assert_finite_float_or_none`,
   `_require_float_or_none`, and exact-decimal helpers reject non-finite or
   wrong-typed values before comparison. Exact `int`/`float` types are
   required, so `bool`, strings, `Decimal`, and subclasses do not masquerade as
   report numbers.
3. **Every report path is reached and checked.** Validation now covers
   candidate/scenario returns, scenario summaries, benchmark returns and
   drawdowns, exposure fractions, statistics trade-report expectation and CI
   fields, cost-sensitivity returns, portfolio bootstrap values, max drawdown,
   gap report, and every regime half-year/context row. A non-finite value is
   rejected regardless of whether the final combined report would later
   recompute that field.
4. **Derived exact evidence replaces trust.** Trade reports, folds, portfolio
   counts, scenario summaries, benchmark arithmetic, daily curve, exposure,
   ledger audit, and regime summaries are recomputed from canonical trades,
   events, candle closes, and frozen formulas and compared with the serialized
   values. The prior Stage 3AZ reproduction values (`NaN`, `Infinity`,
   `-Infinity`) cannot pass any report path.

## Regression coverage

`backend/tests/test_stage3ba_remediation.py` includes a parametrized
`NaN`/`+Infinity`/`-Infinity` matrix over report sections, exact-type mutation
cases, and the promoted Stage 3AZ strict-xfail suite
(`test_r2_nan_in_source_report_fields_must_be_rejected`) which now passes as a
direct rejection test. Stage 3BA also tests that valid finite fixtures still
validate and combine.

## Verification result

All F1 regression tests pass under `PYTHONHASHSEED=0,1,999`. No historical
OHLCV data or evaluation was accessed.
