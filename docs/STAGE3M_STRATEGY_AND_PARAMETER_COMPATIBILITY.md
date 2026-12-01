# Stage 3M strategy and parameter compatibility

**Status: read-only compatibility review and design proposal. No strategy was run, no backtest was executed, no parameter was searched or optimized, and no transport change was implemented.**

## 1. strategy identity

| Item | Finding | Evidence |
| --- | --- | --- |
| Strategy exists | `DonchianBreakoutStrategy` is defined in `backend/app/services/backtest/baselines.py` | [V] code inspection |
| Registered name | `donchian_breakout` is registered in `default_registry` with description `long-only breakout` | [V] registration at end of `baselines.py` |
| Registry version | The registration declares no `StrategyCapabilities`, so `ExperimentOrchestrationService.strategy_version()` falls back to `"1"` | [V] `baselines.py`, `registry.py`, `services/experiment/service.py` |
| Source identity at reviewed revision | `HEAD` blob `c3ab75d452aade46f12184726067c106b6f6e07b`; file SHA-256 `263be88a648b8bee1a9ff6fb832ff4c22e0c790ec98db4e30755800007df042c` | [V] `git rev-parse HEAD:path`, `sha256sum` |
| Runtime source identity | `strategy_identity()` can capture source SHA at run time; Stage 3M did not invoke a run, so no run-time manifest exists | [V] code inspection only |
| Nature of strategy | Scientific baseline/control, not a validated edge | [V] module docstring and Stage 3K proposal |

## 2. Implemented semantics

| Aspect | Actual implementation | Compatibility finding |
| --- | --- | --- |
| Entry | Long when `candle.close > max(previous lookback highs)`; channel excludes the current bar | Supported; causal by construction |
| Parameters | `lookback=20`, `exit_lookback=10`, `stop_fraction=Decimal("0.02")`, `target_multiple=Decimal("2")`, `risk_fraction=Decimal("0.01")` | Defaults match the Stage 3K proposal |
| Exit | Close below the previous `exit_lookback` low emits `CLOSE`; protective stop/target barriers are also handled by the engine | Supported, but proposal text should say “channel-low exit and/or protective stop/target as implemented” |
| Stop | `stop = candle.low * (1 - stop_fraction)` at the entry signal bar | Supported; stop is based on entry-bar low, not close or ATR |
| Target | `target = candle.close + (candle.close - stop) * target_multiple` when risk per unit is positive | Supported; target depends on the computed stop distance |
| Warm-up | Strategy returns `HOLD` until `len(history) >= lookback + 1` | Represented in strategy logic, not as declared capability `warmup_bars`; simple development path has no automatic warm-up exclusion |
| `risk_fraction` | With a stop price present, the engine treats the signal fraction as risk: `risk_amount = budget * risk_fraction`, `size = risk_amount / abs(entry-stop)`, capped by available budget | Proposed meaning is supported; it is not an allocation fraction when a stop is supplied |
| Shorting | Strategy is long-only; engine supports shorts but proposal disables them | Compatible with the proposed long-only hypothesis |
| Freezing parameters | `ExperimentSubmission.configuration_of()` freezes `parameters` into the configuration JSON and computes `configuration_fingerprint` from sorted JSON | Definition can be frozen, but decimal transport must be fixed first |
| Strategy version capture | Run manifests record strategy identity; experiments record `strategy_version` as `"1"` for this registration | Owner should treat `"1"` as the current identity, not as validation |

**Conclusion:** the strategy itself is compatible with the proposed fixed-rule experiment. The unresolved issue is not the rule; it is typed transport of its `Decimal` parameters and the absence of an explicit declared warm-up/capability contract.

## 3. Decimal transport limitation

The current path is:

1. `ExperimentSubmission.parameters` is `dict[str, Any]` in `backend/app/schemas/experiment.py`; JSON numbers become `int`/`float` and JSON strings remain `str`.
2. `ExperimentOrchestrationService.configuration_of()` stores those values unchanged via `model_dump(mode="json")`; `fingerprint()` hashes sorted JSON.
3. `run_backtest()` merges defaults with submitted parameters.
4. `prepare_strategy()` builds the strategy with those values. For `donchian_breakout` there is no declared `config_schema`, so no numeric type validation occurs.
5. `DonchianBreakoutStrategy` performs `Decimal` arithmetic on `stop_fraction`, `target_multiple`, and `risk_fraction`.

A JSON number such as `0.02` therefore arrives as a binary `float`, and `"0.02"` arrives as `str`; neither is a `Decimal` at the strategy boundary. `BacktestRepository._json_safe()` converts `Decimal` to string only when persisting a completed run, which is too late to make the experiment definition/fingerprint correct or to give the strategy exact inputs.

This is a definition-identity problem as well as an arithmetic problem: silently converting JSON floats to `Decimal(str(value))` would freeze a rounded transport artifact, not the exact decimal text the owner approved.

## 4. Proposed deterministic representation

This design is **not implemented in Stage 3M**.

### 4.1 Canonical form

For every strategy parameter declared as `Decimal`:

- New submissions must supply a **canonical decimal string**, for example `"0.02"`, `"2"`, `"0.01"`.
- Accepted grammar: optional `-`, integer part without leading zeros (`0` allowed), and optional fractional digits. No exponent notation, `NaN`, `Infinity`, `+`, whitespace, booleans, ints, or floats.
- Trailing zeros are preserved as part of the frozen definition; callers reproducing an experiment must use the identical string.
- The string is stored unchanged in `ExperimentRecord.configuration` and therefore in `configuration_fingerprint` and `idempotency_key`.

### 4.2 Validation and construction

- Add an explicit parameter-type declaration at registry/registration level for the declared `Decimal` keys, rather than guessing from JSON values.
- Validate `ExperimentSubmission.parameters` against that declaration before freezing the configuration. Reject non-string values for new definitions; do not coerce them silently.
- At the strategy construction boundary only, convert each validated string with `Decimal(value)` immediately before `definition.create(**config)`. This keeps the frozen JSON canonical and gives the strategy exact `Decimal` objects.
- Keep `validate_config()` as defence in depth; a `Decimal`-declared field must reach the constructor as `Decimal`, not `str` or `float`.
- Record the parameter representation rule/version in the frozen configuration so later readers know how strings map to decimals.

### 4.3 Fingerprint, database, and compatibility

- `fingerprint()` already produces deterministic sorted JSON; canonical strings make that hash stable across JSON transports.
- No database column or migration is required for the minimal design: `ExperimentRecord.configuration` is a JSON column and can hold decimal strings.
- Historical rows with numeric values remain untouched and readable. No backfill, rewrite, or reinterpretation occurs.
- A replay or repeat of a legacy numeric definition must be treated as a new definition with canonical strings or explicitly accepted as legacy semantics; it must not be silently upgraded.
- Run persistence already converts `Decimal` defaults to strings via `_json_safe()`; the proposed construction-time conversion makes submitted values follow the same exact-text convention.

### 4.4 Out-of-scope alternatives considered

- Tagged objects such as `{"__decimal__": "0.02"}` add schema complexity and break existing `dict[str, Any]` expectations.
- JSON numbers with float coercion are rejected because they can change identity and arithmetic.
- Adding typed database columns is a larger change than needed for reproducible configuration JSON.

## 5. Tests that would be required before implementation is accepted

1. Canonical string accepted and stored unchanged in frozen configuration.
2. Non-canonical strings, exponent notation, `NaN`/`Infinity`, bool, int, and float rejected with a clear API validation error.
3. `configuration_fingerprint` and `idempotency_key` are stable for identical decimal strings and differ for `"2"` versus `"2.00"` if trailing zeros are part of the frozen definition.
4. Construction receives real `Decimal` instances for declared fields while the persisted experiment configuration remains strings.
5. Existing strategy defaults still construct correctly.
6. Historical numeric configuration remains readable without mutation.
7. A repeat/replay of a legacy numeric definition does not silently coerce it.
8. Both client fields or neither for hypothesis binding remain unaffected by decimal validation (Stage 3L behaviour).
9. Focused tests use synthetic fixtures only; no candle series, backtest, or validation fold is executed.
10. API schema and frontend form contracts reflect the canonical-string rule without implying execution authorization.

## 6. Explicit confirmations

- No strategy, backtest, experiment, validation, walk-forward, or OOS operation was run.
- No parameter value was searched, optimized, or selected by the agent.
- No transport code, schema, migration, API contract, or UI was changed.
- No result, edge, robustness, or profitability claim is made.
- This document is a compatibility record and design proposal only.
