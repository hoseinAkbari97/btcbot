# Stage 3BA F3 — Regime Context Validation

## Finding

**STAGE3AZ-F3 (medium):** `_validate_regime_analysis` validated context rows
only for schema, count, gross/net/cost sums, `net == gross - cost`, and a
numeric `win_rate` range. Forged `gross_expectancy_bp` (including `NaN`),
`net_expectancy_r` (`"not-a-number"`), forged `win_rate`, arbitrary group
names, and extra top-level regime keys were accepted and published verbatim
into the combined `regime_analysis.period_context_reports` output.

## Root cause

Regime context rows were treated as auxiliary descriptive structures: their
individual metric values were not compared with values derived from canonical
trades, group names were not restricted to the frozen label vocabulary, and
the raw dictionary was returned to the validated artifact.

## Remediation implemented

`_validate_regime_analysis` and `_validate_regime_context_section` in
`integrity.py` now enforce full exact schema and derived-value checks:

1. **Exact top-level schema:** exactly `note`, `trend_context_definition`,
   `volatility_context_definition`, `by_calendar_half_year`,
   `by_trend_context`, `by_volatility_context`, and `by_combined_context`.
   Missing keys, extra keys, and non-exact `str` types are rejected.
2. **Half-year report derived from trades:** half-year keys must match the
   `YYYY-HN` grouping of canonical trade entry timestamps exactly; every
   summary metric, count, notional sum, planned-risk sum, win count, and
   `net == gross - cost` identity is recomputed and compared.
3. **Restricted context vocabulary:** trend groups must be from
   `{strong_uptrend, mild_uptrend, unavailable}`, volatility groups from
   `{high_volatility, lower_volatility, unavailable}`, and combined groups must
   be valid `trend|volatility` pairs. Arbitrary group names such as `"all"` are
   rejected.
4. **Per-row derived metrics:** every group summary row must have the exact
   summary schema and must match values derived from the actual trades in that
   group — trade count, gross/net/cost totals, notional and planned-risk sums,
   win count, win rate, gross expectancy basis points, and net expectancy R —
   with finite numeric checks and documented ratio tolerance. Rows must
   aggregate back to the period trade totals. Aggregate planned-risk equality
   permits only the unavoidable 6-decimal row-rounding accumulation: at most
   `0.000001 * number_of_groups` (each group's higher-precision
   per-trade `planned_risk_amount` values are rounded into 6-decimal row sums). Every individual
   row is still checked exactly against derived row values, and all other
   totals remain exact.
5. **Detachment:** the validated regime report is returned as a deep copy, so
   mutating the input artifact after `validate_source_artifact` cannot alter
   `ValidatedSourceArtifact.regime_analysis` or republished combined reports.
6. **Mandatory authoritative candle binding:** authoritative candles are
   required for every validation (and pass-through are mandatory in
   combination). The period's note/definitions and trend/volatility/combined
   grouping are recomputed from those candles using the frozen SMA200-slope
   and ATR20 definitions and compared exactly with the artifact report. A
   forged regime claim cannot be accepted through self-consistency alone.

## Regression coverage

Stage 3BA tests reject forged expectation values, string/non-finite values,
forged win rates and counts, arbitrary group names, invalid combined pairs,
extra top-level keys, missing keys, half-year key/value forgery, forged
note/definition strings, wrong-period regime sections, metric forgery against
valid artifacts, and `str` subclass values. They also assert validated regime
output detachment from post-validation input mutation. The promoted Stage 3AZ
F3 tests now pass as direct rejection tests, and a positive control verifies
valid fixtures still validate and publish the validated regime report.
