# Stage 3AW Artifact and Trade Identity Integrity (Finding B1)

## Finding

`STAGE3AV-B1`: semantically duplicate trade rows with different decimal text
formatting (for example `quantity = "3.789079"` versus `"3.7890790"`, or
timestamp timezone-format variants) bypassed the raw-string signature check in
`combine_period_results` and were counted as separate trades, inflating sample
counts and potentially changing gates.

## Original exploit

Stage 3AV copied a valid development trade, assigned a new `trade_id`, and
changed only text formatting such as appending a trailing zero to `quantity`.
The artifact was accepted and the duplicate row was counted.

## Root cause

Deduplication compared raw serialized strings instead of semantic values.
Decimal scale, exponent, signed zero, timezone offset representation, and cap
binding token order were not canonicalized.  Conflicting rows that represented
the same execution occurrence were not distinguished from identical duplicates.

## Trust-boundary correction

`backend/app/services/backtest/stage3as/integrity.py` now provides canonical
artifact/trade validation used by `validate_source_artifact`:

- Exact schema: each trade object must have exactly the `Trade` dataclass fields;
  missing or unknown fields are rejected.
- Exact decimal canonicalization (`canonical_decimal_string`): accepts exact
  strings, `Decimal`, or `int`; rejects `bool`, binary `float`, `NaN`,
  `Infinity`, invalid strings, and excessive precision/exponent.  Values are
  normalized without rounding or binary-float formatting (leading/trailing
  zeros removed, exponent expanded, signed zero normalized to `"0"`).
- Canonical UTC timestamps (`parse_timestamp` / `canonical_timestamp`): requires
  unambiguous timezone-aware ISO timestamps; normalizes offsets and `Z` to UTC;
  rejects naive timestamps.
- Exact integer bar/id fields and explicit categorical rules for `exit_reason`
  and `cap_binding` (sorted canonical token set with no duplicates or unknown
  tokens).
- Semantic execution identity:
  `(signal_bar_index, entry_bar_index, exit_bar_index, signal_timestamp,
  entry_execution_timestamp, exit_execution_timestamp)`.
- Duplicate `trade_id` values are rejected.
- Two records with the same semantic identity and identical payload except
  `trade_id` are rejected as duplicates; two records with the same semantic
  identity but different economic payload are rejected as conflicts.
- `validate_artifact_config` independently powers artifact provenance and
  complete embedded configuration validation as described in the configuration
  integrity document.

Canonicalized rows are the only rows used to derive counts, entry quarters,
statistics, gates, and reports.

## Regression tests

Promoted from strict xfail to passing in
`backend/tests/test_stage3av_independent_audit.py`:

- `test_residual_finding_b_formatting_variant_duplicate_inflates_count`

Added in `backend/tests/test_stage3aw_trust_boundary.py`:

- `test_decimal_and_timestamp_formatting_duplicate_is_rejected`
- `test_same_execution_identity_with_conflicting_economics_is_rejected`
- `test_noncanonical_or_float_trade_fields_rejected` (binary float, NaN,
  Infinity, invalid exit reason, invalid cap binding)
- `test_canonical_utc_offset_timestamp_is_normalized_and_accepted`
- `test_duplicate_trade_id_and_unexpected_event_schema_rejected`
- `test_naive_ambiguous_timestamp_rejected`
- Existing Stage 3AV duplicate, incomplete-field, trade-count, and
  statistics-count tests still pass with their original error expectations.

## Independent verification evidence

- Formatting-variant duplicates, timezone-variant duplicates, and same-identity
  conflicting records are rejected before counts or gates are computed.
- Valid equivalent Decimal/UTC-offset encodings normalize to the same canonical
  representation and are accepted once, with counts unchanged.
- Binary floating-point values and non-finite decimals fail validation.
- Existing synthetic target artifact still produces its independently computed
  trade count and PnL; combined 60/20 artifacts pass G2 only when actual unique
  valid trades satisfy floors.

## Residual risk

Semantic identity is defined over the recorded trade execution fields.  If a
future strategy schema adds economically distinct fields without updating
`Trade` and the identity rules, those fields would need explicit handling.
Artifacts are JSON-like mappings; custom mapping subclasses are rejected by
exact `dict` type checks where untrusted.
