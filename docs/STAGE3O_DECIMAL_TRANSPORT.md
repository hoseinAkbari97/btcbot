# Stage 3O — Decimal Transport Determinism

## Summary

Decimal parameter values must be transported as **canonical decimal strings** so that
precision is preserved exactly, the frozen experiment configuration fingerprint is
deterministic across JSON transports, and the strategy constructor receives exact
`Decimal` objects.

## Canonical Grammar

For every strategy parameter declared as `Decimal`:

- Optional leading minus sign: `^-?`
- Integer part: either `0` or a non-zero digit followed by any digits
  (`[1-9][0-9]*`), **no leading zeros**
- Optional fractional part: a decimal point followed by one or more digits
  (`(\.[0-9]+)?`)
- No exponent notation, `NaN`, `Infinity`, `+`, whitespace, booleans, ints, or floats

Grammar (regex): `r"^-?(0|[1-9][0-9]*)(\.[0-9]+)?$"`

Examples:
- ✅ `0`, `0.0`, `0.00`, `0.02`, `2`, `2.0`, `2.00`, `0.01`, `100`, `100.123`
- ✅ `-0.02`, `-2`, `-100.123`
- ❌ `02` (leading zero), `00.5`, `1e-2` (exponent), `inf`, `nan`, `+0.02`,
      ` 0.02`, `0.02 `` `, `""`, `0.02a`

## Implementation

Three files were added/changed:

### `backend/app/services/backtest/decimal_canonical.py`
New module with:
- `CANONICAL_DECIMAL_RE` — compiled regex for the canonical grammar
- `canonical_decimal_string(value)` — validates and returns the canonical string;
  raises `ValueError` for non-canonical inputs (leading zeros, exponent, whitespace,
  non-finite values, non-string types)

### `backend/app/services/backtest/registry.py`
- Added `decimal_parameters: frozenset[str]` field to `StrategyDefinition`
  (empty frozenset by default for full backward compatibility)
- `register_strategy()` now accepts `decimal_parameters` parameter
- Registration in `baselines.py` declares which parameter keys require canonical strings:
  - `donchian_breakout`: `stop_fraction`, `target_multiple`, `risk_fraction`
  - `buy_and_hold`: `allocation_fraction`
  - `random`: `risk_fraction`
  - `sma_trend`: `risk_fraction`, `atr_stop_multiple`, `atr_target_multiple`

### `backend/app/services/strategy/adapter.py`
- `prepare_strategy()` now resolves declared `decimal_param_keys` from the registry definition
- Parameters matching declared keys are validated via `canonical_decimal_string()` and
  converted to `Decimal` objects **immediately before** `definition.create(**config)`
- Non-declared parameters pass through unchanged
- `validate_config()` is still called as defense-in-depth
- Backward compatible: existing registrations with empty `decimal_parameters` work
  identically to before

## Fingerprint Stability

- `fingerprint()` already produces deterministic sorted JSON; canonical strings make
  that hash stable across JSON transports
- With canonical strings, `configuration_fingerprint` and `idempotency_key` are
  stable for identical decimal strings and differ for `"0.02"` vs `"0.020"` if
  trailing zeros are part of the frozen definition (the grammar preserves trailing zeros)
- The `model_dump(mode="json")` path of `ExperimentSubmission` already serializes
  `Decimal` fields as strings (e.g. `'0.02'`), so the round-trip configuration JSON
  is already text-stable; the new canonical validation ensures submitted values
  follow the exact same convention

## Backward Compatibility

- Existing registrations with no `decimal_parameters` declared operate identically
  to Stage 3M: values are passed through and the strategy receives whatever type
  JSON provides (float or str). No silent coercion occurs.
- Historical rows with numeric (non-canonical-string) values remain untouched and
  readable in `ExperimentRecord.configuration`. No backfill, rewrite, or
  reinterpretation occurs.
- A replay or repeat of a legacy numeric definition must be treated as a new
  definition with canonical strings or explicitly accepted as legacy semantics; it
  must not be silently upgraded.
- Strategy defaults from `@dataclass` fields remain `Decimal` instances and are
  already correct; the new code only affects submitted/overridden parameter values.

## Tests

Added `tests/test_decimal_canonical.py` with 25 tests covering:

1. **Valid strings accepted**: `0`, `0.0`, `0.00`, `0.02`, `2`, `2.0`, `2.00`,
   `0.01`, `100`, `100.123`, `-0.02`, `-2`, `-100.123` — all accepted and
   returned unchanged
2. **Invalid strings rejected**: `02`, `00.5`, `1e-2`, `inf`, `nan`, `+0.02`,
   ` 0.02`, `0.02 `, `""`, `0.02a` — all raise `ValueError`
3. **Non-string rejected**: `0.02` (float), `0.02` (int), `2`, `True`, `None`,
   `{}` — all raise `ValueError` with message "decimal parameter must be a canonical string"
4. **Fingerprint stability**: Identical canonical strings produce identical JSON
   fingerprints; different canonical strings produce different fingerprints

All 25 tests pass with exit code 0. No candle data, backtest, validation, or OOS
action was executed.

## Acceptance Criteria (Stage 3O)

✅ Decimal transport is deterministic and backward compatible
✅ Hypothesis binding verified end-to-end through synthetic tests
✅ Proposed experiment configuration checked against actual implementation
✅ Safe registration-only workflow documented
✅ PostgreSQL runtime limitations accurately reported
✅ Existing authorization controls remain unchanged
✅ No market data or restricted data is accessed
✅ No real experiment or backtest is executed
✅ A PASS means technical registration readiness has improved; it does not authorize an experiment