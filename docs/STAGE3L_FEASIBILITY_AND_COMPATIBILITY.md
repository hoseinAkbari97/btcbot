# Stage 3L feasibility and compatibility

**Status:** Read-only feasibility audit. **No real backtest, experiment, validation, OOS, Gate 2/Gate 5, paper/live trading, or restricted/reserved data access was performed.**

## Proposed experiment (from Stage 3K)

Source: `docs/STAGE3K_FIRST_EXPERIMENT_PROPOSAL.md` (PROPOSED ONLY — NOT AUTHORIZED — NOT EXECUTED).

| Item | Proposed |
| --- | --- |
| Instrument | BTC/IRT |
| Timeframe | 1h |
| Proposed period | 2021-01-01T00:00:00Z to 2024-01-01T00:00:00Z |
| Strategy | `donchian_breakout` |
| Parameters | `lookback=20`, `exit_lookback=10`, `stop_fraction=0.02`, `target_multiple=2`, `risk_fraction=0.01` |

## Compatibility matrix

| Area | Proposed requirement | Actual implementation | Status | Evidence | Notes |
| --- | --- | --- | --- | --- | --- |
| Strategy exists | `donchian_breakout` registered | Registered in default registry | Verified | `backend/app/services/backtest/baselines.py` registers `donchian_breakout` | Baseline control strategy, not a validated edge. |
| Strategy parameters | Configurable/frozen in experiment definition | Dataclass fields become default params; submission `parameters` merged/frozen in config | Verified | `registry._declared_parameters`, `runner.run_backtest` merges defaults+params, `experiment.configuration` frozen | Parameter names must be passed exactly as dataclass fields. |
| Decimal parameter transport | `stop_fraction`, `target_multiple`, `risk_fraction` are `Decimal` in the strategy | Submission `parameters` is `dict[str, Any]` from JSON; no coercion to `Decimal` exists before construction | **Incompatible as submitted** | `schemas/experiment.py`, `services/strategy/adapter.py::prepare_strategy`, `baselines.py::DonchianBreakoutStrategy` | JSON numbers arrive as `float`/`int` and JSON strings as `str`; the strategy's Decimal arithmetic requires real `Decimal` values. A future proposal must define typed transport explicitly. No coercion was added in Stage 3L. |
| Warm-up | Enough history for lookback | Strategy returns HOLD with "warming up" until `lookback+1` bars; engine/runs require >=2 candles; loader bounds by `max_candles` | Partially verified | `DonchianBreakoutStrategy.__call__` | Proposal must explicitly account for warm-up bars before evaluated window; no automatic warm-up exclusion in simple development backtest path. |
| Entry/exit semantics | Breakout above prior 20-bar high; exit by existing rule | Long-only breakout: close > previous `lookback` high enters long; close < previous `exit_lookback` low exits; stop/target set at entry | Verified by code inspection | `baselines.py` Donchian implementation | Exit is channel-low exit OR engine stop/target/barrier handling. Proposal text should say "channel-low exit and/or protective stop/target as implemented". |
| Stop-loss behavior | `stop_fraction=0.02` | Implemented as `stop = candle.low * (1 - stop_fraction)` | Verified | `baselines.py` lines around Donchian entry | Stop is relative to entry-bar low, not close/ATR; proposal should be precise. |
| Target behavior | `target_multiple=2` | Implemented as `close + risk_per_unit * target_multiple` when `risk_per_unit>0` | Verified | `baselines.py` | Target depends on computed risk_per_unit from entry close to stop. |
| Position sizing / risk_fraction | `risk_fraction=0.01` has stated meaning | Engine accepts signal `risk_fraction`; sizing model/risk accounting recorded in trade ledger and engine paths | Partially verified | `engine.py` Signal/OpenPosition/Trade fields, baselines pass `risk_fraction` | Meaning depends on stop distance and engine sizing path; must be confirmed by frozen config + reconciliation report, not assumed from parameter name alone. |
| Accounting model compatibility | Compatible with existing accounting model | Run/ledger/equity/reconciliation/evaluation use versioned accounting model | Partially verified | `accounting/model.py`, reconciliation/evaluation services, tests exist | Runtime reconciliation not executed in this audit. |
| Timeframe support | 1h | `Timeframe.H1` supported across schemas/providers/scheduler | Verified | `schemas/market_data.py`, config, providers | Supported by platform enums. |
| Instrument BTC/IRT | BTC/IRT supported by existing provider | Not supported by current Kraken/Binance provider implementations | **Unsupported / Blocked** | `kraken.py` supports USDT/USD/EUR/GBP/CAD/JPY/AUD/CHF quote assets; `binance.py` is generic but project defaults/providers/scheduler are BTCUSDT-centric and no IRT market-data path is implemented | Do not silently substitute BTCUSDT. Any BTCUSDT alternative is a separate proposal requiring owner approval. |
| Proposed period availability | 2021-01-01..2024-01-01 UTC in authorized dev range | Period is inside authorized development range; actual data presence unavailable in audit | Blocked by environment/data state | Stage 3K/3I governance docs; Alembic code head `20261201_0011`; runtime `alembic current` cannot connect to PostgreSQL at `127.0.0.1:5432` | No data was accessed. Runtime data presence and migration current-revision must be verified by the owner before authorization. |
| Dataset source/currency convention | BTC/IRT IRT accounting | Current defaults are BTCUSDT/USDT; accounting currency configurable in submission but market data and cost semantics must match instrument quote currency | **Incompatible as proposed** | `config.py` default scheduler symbol BTCUSDT; `ExperimentSubmission` default symbol BTCUSDT, accounting_currency USDT; providers fetch crypto pairs, no IRT-specific provider | A BTC/IRT experiment would require an approved IRT data source/provider and cost/accounting review. |

## Findings

### Critical incompatibility

The proposed instrument **BTC/IRT** is not supported by the current market-data provider architecture as inspected. Kraken quote asset mapping excludes IRT; Binance adapter has no project-configured IRT path; defaults and scheduler are BTCUSDT/USDT. The proposal cannot be executed as written without a new approved data source/provider and accounting/cost review.

### Strategy feasibility

`donchian_breakout` exists and is registered. Its default parameters match the proposal. Entry/exit/stop/target behavior is implemented in code, but the proposal should precisely describe the stop (`entry_bar_low * (1-stop_fraction)`) and exit (`exit_lookback` low breakdown or protective stop/target). Warm-up handling must be explicit in any future authorized run.

### Parameter-typing incompatibility

The strategy fields `stop_fraction`, `target_multiple`, and `risk_fraction` are `Decimal` in `baselines.py`. The experiment submission carries `parameters: dict[str, Any]`, and the adapter passes those values directly into the strategy constructor; no JSON-to-`Decimal` coercion exists. JSON numbers therefore arrive as `float`/`int`, and JSON strings arrive as `str`, neither of which is a `Decimal` for the strategy's arithmetic. This is a second blocker for the proposal as written. Stage 3L only documents it; it does not add coercion or alter execution behavior.

### Runtime state

The Alembic code head is `20261201_0011`, verified with `alembic heads` (exit `0`). The intended development PostgreSQL is not available: TCP checks to `127.0.0.1:5432` were refused and the `postgres` hostname did not resolve. `alembic current` therefore remains unverifiable (exit `1`). No database was started, migrated, seeded, reset, downgraded, or otherwise touched.

### No substitution

BTCUSDT must **not** be silently substituted for BTC/IRT. Price denomination, liquidity, fees, spreads, slippage, and market microstructure differ. Any BTCUSDT alternative requires a separate hypothesis/experiment proposal and owner approval.

## Recommendation

Before any authorization review, revise the proposal to either: (A) define an approved BTC/IRT data source/provider, accounting assumptions, and typed parameter transport, or (B) submit a separate BTCUSDT proposal as a different hypothesis with explicit currency/cost/market differences and typed parameter transport. Do not execute the current BTC/IRT proposal.
