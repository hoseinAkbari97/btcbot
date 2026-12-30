# Stage 3BB — F1 Non-Finite Numeric Audit

## Verdict

**STAGE3AZ-F1 independently verified RESOLVED.**

Fresh synthetic attacks did not find a path where a non-finite number can
influence a gate, comparison, report, or combined result.

## Audited implementation

- `backend/app/services/backtest/stage3as/integrity.py:1137` — `_assert_finite_json`
  whole-artifact exact-JSON walker. Rejects `NaN`, `+/-Infinity`, non-JSON
  types (including `Decimal`, tuples, dict subclasses, float subclasses), and
  non-string mapping keys. Depth-limited.
- `backend/app/services/backtest/stage3as/integrity.py:1169` — `_close_float`.
  Rejects non-finite observed and expected values before `abs(...) > tol`;
  rejects exact-type violations (bool, numeric subclasses, Decimal, str).
- `backend/app/services/backtest/stage3as/integrity.py:1230` — `_close_float_or_none`.
- `backend/app/services/backtest/stage3as/integrity.py:180` — `canonical_decimal_string`.
  Rejects `NaN`, `sNaN`, `Infinity`, `-Infinity`, booleans, and non-exact types.
- Report paths validated by `_close_float` and exact recomputation include
  candidate `net_return`, scenario summaries, benchmark returns and drawdowns,
  `statistics.max_drawdown`, trade report ratios, exposure fractions, cost
  sensitivity, portfolio bootstraps, gap report, and regime half-year/context
  rows.

## Independent attacks and results

Test source: `backend/tests/test_stage3bb_independent_audit.py` (fresh fixtures
in `backend/tests/_stage3bb_independent_fixtures.py`, no Stage 3BA helper
imports).

| Attack | Test | Result |
| --- | --- | --- |
| NaN on observed side of `_close_float` | `test_stage3bb_f1_close_float_rejects_nonfinite_booleans_and_subclasses` | rejected |
| NaN/inf on expected side | same | rejected |
| `+Inf`, `-Inf` both sides | same | rejected |
| Booleans as numeric report/candle values | same; `test_stage3bb_f1_bools_and_numeric_subclasses_rejected_in_reports` | rejected |
| `int`/`float` subclasses, `Decimal`, `str`, `None` | same | rejected |
| Extremely small/large finite values | same (`5e-324`, `1.7976931348623157e308`) | accepted only when exactly equal; mismatched accepted values rejected |
| Arithmetic overflow to infinity / huge int | same (`1e308` vs `-1e308`, `10**400`) | rejected |
| Nested non-finite in reports (`candidate`, `statistics`, `benchmarks`, `trades`, `regime_analysis`) | `test_stage3bb_f1_nested_artifact_nonfinite_rejected` | rejected |
| Non-finite survives `json.dumps(allow_nan=True)` roundtrip | `test_stage3bb_f1_nonfinite_survives_json_roundtrip_but_is_rejected` | rejected after parse |
| `_assert_finite_json` coercions: float subclass, dict subclass, Decimal, tuple, non-string key, depth > 128 | `test_stage3bb_f1_exact_json_finiteness_walker_rejects_coercions` | rejected |
| `canonical_decimal_string`: `NaN`, `sNaN`, `Infinity`, strings, bools | `test_stage3bb_f1_decimal_and_optional_float_helpers_reject_nonfinite` | rejected |
| Optional float helper non-finite/None rules | same | rejected |

Positive control: exact finite JSON scalars/containers and strict
`json.dumps(..., allow_nan=False)` roundtrip of a clean artifact still
validate (`test_stage3bb_f1_exact_json_finiteness_walker_rejects_coercions`,
`test_stage3bb_f1_nonfinite_survives_json_roundtrip_but_is_rejected`).

## Residual risk

None identified for non-finite numeric handling. All numeric report
comparisons require exact built-in finite floats, and the whole artifact is
pre-scanned before any gate or report logic runs.
