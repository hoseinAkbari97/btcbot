"""Stage 3AH historical evaluation harness.

This module is *orchestration*, not a second backtesting engine. Every fill,
fee, stop, target, risk check and accounting entry still happens inside
:class:`app.services.backtest.engine.BacktestEngine`; this layer only

* freezes the execution assumptions so all three strategies see the same ones,
* runs the **production** strategy implementations (loaded from
  ``backend/strategies``) through the same adapter the live DEMO runner uses,
* adds the statistics the Stage 3AH report needs on top of the engine's ledger
  (streaks, cost decomposition, uncertainty, regime attribution), and
* provides the buy-and-hold and cash benchmarks on identical data and costs.

Everything here is deterministic: no random sampling except the seeded
bootstrap, no parameter fitting, and no access to any bar a decision could not
have seen. The engine truncates the history it hands each strategy to
``candles[: index + 1]`` and fills at the next bar's open (``latency_bars=1``).
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

from app.schemas.market_data import CandleData, Timeframe
from app.services.backtest.baselines import BuyAndHoldStrategy
from app.services.backtest.costs import BacktestCosts
from app.services.backtest.engine import (
    BacktestEngine,
    BacktestRun,
    RunMode,
    Signal,
    StrategyContext,
)
from app.services.backtest.metrics import compute_metrics
from app.services.backtest.risk import RiskEngine, RiskLimits
from app.services.research.statistics import bootstrap_mean
from app.services.strategy.adapter import PreparedStrategy, prepare_strategy
from app.services.strategy.capabilities import StrategyEnvironment
from app.services.strategy.construction import (
    ExposureConstructorConfig,
    ExposurePortfolioConstructor,
)
from app.services.strategy.loader import discover_strategies, trading_registry

ZERO = Decimal(0)
BARS_PER_YEAR = 365 * 24
TRADING_DAYS = 365.25

#: Public DEMO names -> production implementation registered by the loader.
PRODUCTION_STRATEGIES: dict[str, str] = {
    "donchian_breakout": "donchian_agent",
    "ma_trend": "ma_trend_agent",
    "mean_reversion": "mean_reversion_agent",
}

STRATEGY_SOURCE_FILES: dict[str, str] = {
    "donchian_breakout": "backend/strategies/donchian_breakout.py",
    "ma_trend": "backend/strategies/ma_trend.py",
    "mean_reversion": "backend/strategies/mean_reversion.py",
}

#: The exact parameters the running DEMO competition bots carry. This is a
#: frozen snapshot of ``trading_bot_instances.strategy_params`` recorded before
#: Stage 3AH began (2026-12-13). They are *not* tuned here: mean reversion's
#: live threshold is 1.5%, not the module's 1.0% default, and using the module
#: default would evaluate a strategy that is not the one running.
DEMO_STRATEGY_PARAMETERS: dict[str, dict[str, Any]] = {
    "donchian_breakout": {"lookback": 20},
    "ma_trend": {"fast": 5, "slow": 20},
    "mean_reversion": {"period": 20, "threshold_pct": 1.5},
}


# ---------------------------------------------------------------------------
# Frozen execution assumptions
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ExecutionAssumptions:
    """The assumptions every Stage 3AH run shares.

    They mirror the running DEMO competition (``comp_donchian``,
    ``comp_ma_trend``, ``comp_mean_reversion``) where historical OHLC permits:

    * 1000 USDT virtual capital;
    * 1% equity risk per trade with a 2% stop and a 4% target, as configured in
      the DEMO ``risk_config``;
    * a taker fee of 0.25% per side;
    * 5 bps of slippage plus a 1 bp half-spread. The DEMO simulator widens a
      book-less reference by ``spread_bps / 2`` (2 bps configured -> 1 bp) and
      then adds 5 bps of slippage, so the total price concession is 6 bps per
      side. Historical candles carry no bid/ask, so the whole concession is
      modelled as spread + slippage exactly as the DEMO book-less path does;
    * a 25% notional cap per trade. The DEMO ``max_quote_per_trade`` and
      ``max_position_size`` are an *absolute* 250 USDT. In this engine the
      exposure ceiling is applied to the **sizing budget** before the risk
      fraction is converted to a stop distance, so a 50% budget combined with
      1% risk and a 2% stop yields a 25% (250 USDT) notional — exactly the DEMO
      number at the 1000 USDT starting balance. After large gains the run
      deploys slightly more than the absolute DEMO cap, because the engine caps
      a fraction of current cash while the DEMO cap does not grow. That
      difference and its direction are recorded in the report.

    Portfolio kill switches (daily loss, weekly loss, drawdown, emergency stop)
    are disabled here **not** to inflate results but because they do not measure
    a strategy's edge: they only truncate activity. The DEMO competition does
    apply them, and that difference is recorded in the DEMO-consistency section.

    ``max_stale_bars`` is raised far above the default of 5 deliberately. In
    this engine it force-exits a position after N bars held, which is a
    dataset-staleness control, not a strategy exit; leaving it at 5 would cap
    every trade at five hours and silently replace all three strategies with a
    five-bar time exit.
    """

    initial_capital: Decimal = Decimal("1000")
    risk_fraction: Decimal = Decimal("0.01")
    stop_fraction: Decimal = Decimal("0.02")
    target_fraction: Decimal = Decimal("0.04")
    max_portfolio_exposure: Decimal = Decimal("0.50")
    max_hold_bars: int = 100_000
    fee_rate: Decimal = Decimal("0.0025")
    spread_rate: Decimal = Decimal("0.0001")
    slippage_rate: Decimal = Decimal("0.0005")
    latency_bars: int = 1

    @property
    def costs(self) -> BacktestCosts:
        return BacktestCosts(
            fee_rate=self.fee_rate,
            spread_rate=self.spread_rate,
            slippage_rate=self.slippage_rate,
            latency_bars=self.latency_bars,
        )

    def with_costs(
        self,
        *,
        fee_rate: Decimal,
        slippage_rate: Decimal,
        spread_rate: Decimal = ZERO,
    ) -> ExecutionAssumptions:
        return ExecutionAssumptions(
            initial_capital=self.initial_capital,
            risk_fraction=self.risk_fraction,
            stop_fraction=self.stop_fraction,
            target_fraction=self.target_fraction,
            max_portfolio_exposure=self.max_portfolio_exposure,
            max_hold_bars=self.max_hold_bars,
            fee_rate=fee_rate,
            spread_rate=spread_rate,
            slippage_rate=slippage_rate,
            latency_bars=self.latency_bars,
        )

    def snapshots(self) -> dict[str, Any]:
        return {
            "initial_capital": str(self.initial_capital),
            "risk_fraction": str(self.risk_fraction),
            "stop_fraction": str(self.stop_fraction),
            "target_fraction": str(self.target_fraction),
            "max_portfolio_exposure": str(self.max_portfolio_exposure),
            "max_hold_bars": self.max_hold_bars,
            "costs": {
                "fee_rate": str(self.fee_rate),
                "spread_rate": str(self.spread_rate),
                "slippage_rate": str(self.slippage_rate),
                "latency_bars": self.latency_bars,
                "total_price_concession_per_side": str(
                    self.costs.adverse_rate()
                ),
                "round_trip_cost_rate": str(self.costs.round_trip_cost_rate()),
            },
            "risk_limits": {
                "max_risk_per_trade": str(self.risk_fraction),
                "max_portfolio_exposure": str(self.max_portfolio_exposure),
                "max_daily_loss": "disabled",
                "max_weekly_loss": "disabled",
                "max_drawdown": "disabled",
                "emergency_stop_loss": "disabled",
                "cooldown_bars_after_loss": 0,
                "max_stale_bars": self.max_hold_bars,
                "max_simultaneous_positions": 1,
            },
        }

    def risk_engine(self) -> RiskEngine:
        limits = RiskLimits(
            max_risk_per_trade=self.risk_fraction,
            max_portfolio_exposure=self.max_portfolio_exposure,
            max_daily_loss=ZERO,
            max_weekly_loss=ZERO,
            max_drawdown=ZERO,
            max_simultaneous_positions=1,
            cooldown_bars_after_loss=0,
            emergency_stop_loss=ZERO,
            max_stale_bars=self.max_hold_bars,
        )
        return RiskEngine(limits, initial_capital=self.initial_capital)


@dataclass(frozen=True)
class EvaluationPeriod:
    """A half-open UTC interval ``[start, end)``."""

    name: str
    start: datetime
    end: datetime
    role: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "start": self.start.isoformat(),
            "end": self.end.isoformat(),
            "role": self.role,
        }


#: Chronological splits inside the authorized development interval
#: ``[2021-01-01, 2024-07-01)``. The last split is the one that must not be
#: used for tuning: this stage tunes nothing, so it is genuinely untouched.
DEFAULT_PERIODS: tuple[EvaluationPeriod, ...] = (
    EvaluationPeriod(
        "development",
        datetime(2021, 1, 1, tzinfo=UTC),
        datetime(2023, 1, 1, tzinfo=UTC),
        "in-sample reference (2021 bull run then 2022 bear market)",
    ),
    EvaluationPeriod(
        "validation",
        datetime(2023, 1, 1, tzinfo=UTC),
        datetime(2024, 1, 1, tzinfo=UTC),
        "out-of-sample #1 (2023 recovery)",
    ),
    EvaluationPeriod(
        "test",
        datetime(2024, 1, 1, tzinfo=UTC),
        datetime(2024, 7, 1, tzinfo=UTC),
        "final untouched test period (2024 H1)",
    ),
    EvaluationPeriod(
        "full",
        datetime(2021, 1, 1, tzinfo=UTC),
        datetime(2024, 7, 1, tzinfo=UTC),
        "authorized development interval, for context only",
    ),
)

#: All strategies are warmed up with the declared 20 bars. With exactly that
#: many pre-period bars the strategy cannot open a position *before* the first
#: evaluated bar: the earliest possible signal (mean reversion, after 20 bars)
#: fills at the period's first open.
STRATEGY_WARMUP_BARS = 20

COST_SCENARIOS: dict[str, tuple[Decimal, Decimal, Decimal]] = {
    "frictionless": (ZERO, ZERO, ZERO),
    "low": (Decimal("0.0010"), Decimal("0.00005"), Decimal("0.0002")),
    "baseline": (Decimal("0.0025"), Decimal("0.0001"), Decimal("0.0005")),
    "high": (Decimal("0.0040"), Decimal("0.0002"), Decimal("0.0015")),
}


# ---------------------------------------------------------------------------
# Strategy preparation
# ---------------------------------------------------------------------------


def _strategy_directory() -> Path:
    # .../backend/app/services/backtest/evaluation.py -> .../backend/strategies
    return Path(__file__).resolve().parents[3] / "strategies"


def ensure_production_strategies() -> dict[str, Any]:
    """Load the production strategy modules into the trading registry.

    The loader reads ``backend/strategies``; the research registry used by the
    baseline backtests is deliberately *not* touched, so a research run can
    never silently substitute a baseline for a production implementation.
    """
    if not all(name in trading_registry for name in PRODUCTION_STRATEGIES.values()):
        discover_strategies(_strategy_directory(), registry=trading_registry)
    missing = [
        impl for impl in PRODUCTION_STRATEGIES.values() if impl not in trading_registry
    ]
    if missing:
        raise RuntimeError(f"production strategies failed to load: {missing}")
    return {
        public: trading_registry.definition(impl)
        for public, impl in PRODUCTION_STRATEGIES.items()
    }


def strategy_snapshot(root: Path | None = None) -> dict[str, Any]:
    """Frozen identity of each production strategy: params, version, source hash.

    ``parameters`` is the effective DEMO configuration, while
    ``module_defaults`` records what the module would use on its own. Keeping
    both is what makes it visible that mean reversion is evaluated at 1.5%, not
    at its 1.0% code default.
    """
    repo_root = root or Path(__file__).resolve().parents[4]
    ensure_production_strategies()
    snapshot: dict[str, Any] = {}
    for public, impl in PRODUCTION_STRATEGIES.items():
        definition = trading_registry.definition(impl)
        instance = definition.create()
        source = repo_root / STRATEGY_SOURCE_FILES[public]
        sha = hashlib.sha256(source.read_bytes()).hexdigest() if source.exists() else None
        metadata = getattr(instance, "metadata", None)
        snapshot[public] = {
            "implementation": impl,
            "registry": "trading_registry",
            "version": getattr(metadata, "version", None)
            or getattr(instance, "version", None),
            "description": getattr(metadata, "description", ""),
            "parameters": _jsonable(DEMO_STRATEGY_PARAMETERS[public]),
            "module_defaults": _jsonable(definition.default_parameters()),
            "source_file": STRATEGY_SOURCE_FILES[public],
            "source_sha256": sha,
        }
    return snapshot


def _jsonable(values: dict[str, Any]) -> dict[str, Any]:
    return {
        key: str(value) if isinstance(value, Decimal) else value
        for key, value in values.items()
    }


def _prepared_logic(
    strategy_name: str,
    candles: Sequence[CandleData],
    parameters: dict[str, Any] | None = None,
) -> PreparedStrategy:
    impl = PRODUCTION_STRATEGIES[strategy_name]
    environment = StrategyEnvironment(
        symbol="BTCUSDT",
        timeframe=Timeframe.H1.value,
        instruments=("BTCUSDT",),
        input_data=frozenset({"ohlcv"}),
        available_bars=len(candles),
    )
    # The adapter turns a target exposure into ``sizing_fraction``; the engine
    # reads that number as *risk* fraction whenever a stop is present. The DEMO
    # runner sizes from ``risk_per_trade=1%`` independently of this field, so
    # the constructor default is set to 1% as well to make the two agree.
    # Passing any other value here would silently change position size.
    prepared = prepare_strategy(
        impl,
        parameters if parameters is not None else DEMO_STRATEGY_PARAMETERS[strategy_name],
        environment,
        registry=trading_registry,
        constructor=ExposurePortfolioConstructor(
            ExposureConstructorConfig(
                default_exposure=Decimal("0.01"),
                allow_shorts=False,
                max_abs_exposure=Decimal(1),
            )
        ),
    )
    return prepared


def run_production_strategy(
    strategy_name: str,
    candles: Sequence[CandleData],
    assumptions: ExecutionAssumptions,
    *,
    parameters: dict[str, Any] | None = None,
) -> tuple[BacktestRun, dict[str, int]]:
    """Run one production strategy over one candle series."""
    ensure_production_strategies()
    prepared = _prepared_logic(strategy_name, candles, parameters)
    counters = {"actionable_signals": 0}

    def counted(context: StrategyContext) -> Signal:
        signal = prepared.logic(context)
        if signal.kind != "hold":
            counters["actionable_signals"] += 1
        return signal

    engine = BacktestEngine(
        candles=list(candles),
        strategy_name=strategy_name,
        strategy_version=str(
            getattr(getattr(prepared.strategy, "metadata", None), "version", "1.0.0")
        ),
        logic=counted,
        costs=assumptions.costs,
        initial_capital=assumptions.initial_capital,
        timeframe=Timeframe.H1,
        symbol="BTCUSDT",
        parameters={
            "strategy": strategy_name,
            "implementation": PRODUCTION_STRATEGIES[strategy_name],
            "strategy_parameters": parameters
            if parameters is not None
            else DEMO_STRATEGY_PARAMETERS[strategy_name],
        },
        allow_short=False,
        default_risk_fraction=assumptions.risk_fraction,
        default_stop_fraction=assumptions.stop_fraction,
        default_target_fraction=assumptions.target_fraction,
        default_max_hold_bars=assumptions.max_hold_bars,
        risk=assumptions.risk_engine(),
        mode=RunMode.SIMULATION,
    )
    run = engine.run()
    prepared.finalize()
    return run, counters


def run_buy_and_hold(
    candles: Sequence[CandleData],
    assumptions: ExecutionAssumptions,
    *,
    allocation_fraction: Decimal,
) -> BacktestRun:
    """Buy and hold with the same cost model, for the benchmark comparison."""
    logic = BuyAndHoldStrategy(allocation_fraction=allocation_fraction)
    engine = BacktestEngine(
        candles=list(candles),
        strategy_name=f"buy_and_hold_{allocation_fraction}",
        logic=logic,
        costs=assumptions.costs,
        initial_capital=assumptions.initial_capital,
        timeframe=Timeframe.H1,
        symbol="BTCUSDT",
        parameters={"allocation_fraction": str(allocation_fraction)},
        default_risk_fraction=assumptions.risk_fraction,
        default_stop_fraction=assumptions.stop_fraction,
        default_target_fraction=assumptions.target_fraction,
        default_max_hold_bars=assumptions.max_hold_bars,
        mode=RunMode.RESEARCH,
    )
    return engine.run()


def cash_summary(assumptions: ExecutionAssumptions) -> dict[str, Any]:
    """The no-trading baseline: capital is untouched, so the net return is 0."""
    return {
        "initial_capital": float(assumptions.initial_capital),
        "final_equity": float(assumptions.initial_capital),
        "net_return": 0.0,
        "gross_return": 0.0,
        "trade_count": 0,
        "note": "cash baseline: no orders, no costs, no exposure",
    }


# ---------------------------------------------------------------------------
# Window helpers
# ---------------------------------------------------------------------------


def _aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def slice_period(
    candles: Sequence[CandleData], period: EvaluationPeriod
) -> list[CandleData]:
    """Candles whose open time falls in ``[period.start, period.end)``."""
    return [c for c in candles if period.start <= _aware(c.open_time) < period.end]


def period_window(
    candles: Sequence[CandleData],
    period: EvaluationPeriod,
    *,
    warmup_bars: int = STRATEGY_WARMUP_BARS,
) -> list[CandleData]:
    """Period candles preceded by exactly ``warmup_bars`` pre-period bars.

    The warm-up bars are supplied to the engine so the strategy's first signal
    is informed, and they are *before* ``period.start``. Because the declared
    warm-up is exactly what each strategy needs, the earliest fill lands on the
    period's first bar rather than inside the warm-up.
    """
    ordered = [c for c in candles if _aware(c.open_time) < period.end]
    start_index = next(
        (i for i, c in enumerate(ordered) if _aware(c.open_time) >= period.start),
        None,
    )
    if start_index is None:
        return []
    first = max(0, start_index - warmup_bars)
    return ordered[first:]


def rolling_windows(
    start: datetime, end: datetime, *, days: int = 182, step_days: int | None = None
) -> list[tuple[str, datetime, datetime]]:
    """Consecutive, non-overlapping UTC windows covering ``[start, end)``."""
    step = timedelta(days=step_days or days)
    windows: list[tuple[str, datetime, datetime]] = []
    cursor = start
    while cursor < end:
        window_end = min(cursor + timedelta(days=days), end)
        if (window_end - cursor).total_seconds() < 10 * 86400:
            break
        windows.append((cursor.strftime("%Y-%m-%d"), cursor, window_end))
        cursor = cursor + step
    return windows


# ---------------------------------------------------------------------------
# Statistics beyond the engine's own metric set
# ---------------------------------------------------------------------------


def longest_losing_streak(trades: Sequence[Any]) -> int:
    """Length of the longest run of consecutive losing trades."""
    best = current = 0
    for trade in trades:
        if trade.net_pnl < ZERO:
            current += 1
            best = max(best, current)
        elif trade.net_pnl > ZERO:
            current = 0
    return best


def wilson_interval(
    successes: int, n: int, z: float = 1.96
) -> tuple[float | None, float | None]:
    """Wilson score interval for a win rate; ``None`` when there is no sample."""
    if n == 0:
        return None, None
    phat = successes / n
    denominator = 1 + z * z / n
    centre = (phat + z * z / (2 * n)) / denominator
    margin = (
        z * math.sqrt(phat * (1 - phat) / n + z * z / (4 * n * n)) / denominator
    )
    return max(0.0, centre - margin), min(1.0, centre + margin)


def mean_net_r(trades: Sequence[Any]) -> list[float]:
    return [float(trade.net_r) for trade in trades if trade.net_r is not None]


def summarize_run(
    run: BacktestRun,
    *,
    assumptions: ExecutionAssumptions,
    counters: dict[str, int] | None = None,
) -> dict[str, Any]:
    """A JSON-ready metric record for one completed run.

    Deliberately reports ``None`` instead of a flattering zero when a statistic
    is undefined (no trades, no losses): an infinite profit factor is evidence
    of a sample problem, not of an edge.
    """
    metrics = compute_metrics(run)
    trades = run.trades
    pnls = [float(t.net_pnl) for t in trades]
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p < 0]
    gross_profit = sum(wins)
    gross_loss = abs(sum(losses))
    gross_pnl = sum(float(t.gross_pnl) for t in trades)
    fees = sum(float(t.fees) for t in trades)
    spread = sum(float(t.spread_cost) for t in trades)
    slippage = sum(float(t.slippage_cost) for t in trades)
    initial = float(run.initial_capital)
    net_pnl = sum(pnls)

    r_values = mean_net_r(trades)
    r_interval = bootstrap_mean(
        r_values, name="mean_net_r", resamples=2000, seed=20240101
    )
    win_low, win_high = wilson_interval(len(wins), len(pnls))

    total_positive = sum(p for p in pnls if p > 0)
    ranked = sorted((p for p in pnls if p > 0), reverse=True)
    top1_share = (ranked[0] / total_positive) if total_positive > 0 and ranked else None
    top3_share = (
        (sum(ranked[:3]) / total_positive)
        if total_positive > 0 and ranked
        else None
    )

    exit_reasons: dict[str, int] = {}
    for trade in trades:
        exit_reasons[trade.exit_reason] = exit_reasons.get(trade.exit_reason, 0) + 1

    # The engine records the strategy's own wording for a signal-driven close
    # ("breakdown below ...", "fast below slow"). That is useful in the ledger
    # but useless as a report category, so it is collapsed here while the raw
    # reasons are still returned alongside.
    canonical_exits = {"stop_loss", "take_profit", "end_of_data", "time_exit"}
    exit_categories: dict[str, int] = {}
    for reason, count in exit_reasons.items():
        category = reason if reason in canonical_exits else "strategy_exit"
        exit_categories[category] = exit_categories.get(category, 0) + count

    avg_bars = sum(t.bars_held for t in trades) / len(trades) if trades else None
    actionable = counters.get("actionable_signals", 0) if counters is not None else None
    end_of_data_exits = exit_reasons.get("end_of_data", 0)

    return {
        "strategy": run.strategy_name,
        "strategy_version": run.strategy_version,
        "symbol": run.symbol,
        "timeframe": run.timeframe.value,
        "start": run.start.isoformat() if run.start else None,
        "end": run.end.isoformat() if run.end else None,
        "bars_processed": run.bars_processed,
        "initial_capital": initial,
        "final_equity": float(run.final_equity),
        "net_pnl": net_pnl,
        "net_return": (float(run.final_equity) / initial - 1.0) if initial else None,
        "gross_return": (initial + gross_pnl) / initial - 1.0 if initial else None,
        "cagr": metrics.cagr,
        "annualized_volatility": metrics.annualized_volatility,
        "sharpe": metrics.sharpe,
        "sortino": metrics.sortino,
        "calmar": metrics.calmar,
        "insufficient_sample_for_annualisation": metrics.insufficient_sample,
        "max_drawdown": metrics.max_drawdown,
        "trade_count": len(trades),
        "win_count": len(wins),
        "loss_count": len(losses),
        "win_rate": (len(wins) / len(pnls)) if pnls else None,
        "win_rate_wilson_95": [win_low, win_high],
        "average_win": (gross_profit / len(wins)) if wins else None,
        "average_loss": (-gross_loss / len(losses)) if losses else None,
        "average_reward_risk": (gross_profit / len(wins))
        / (gross_loss / len(losses))
        if wins and losses
        else None,
        "profit_factor": (gross_profit / gross_loss) if gross_loss > 0 else None,
        "profit_factor_note": "undefined: no losing trades in this sample"
        if gross_loss == 0 and wins
        else None,
        "expectancy_per_trade": (net_pnl / len(pnls)) if pnls else None,
        "best_trade": max(pnls) if pnls else None,
        "worst_trade": min(pnls) if pnls else None,
        "return_from_top_trade_share": top1_share,
        "return_from_top3_trades_share": top3_share,
        "longest_losing_streak": longest_losing_streak(trades),
        "average_bars_held": avg_bars,
        "exposure": metrics.exposure,
        "costs": {
            "fees": fees,
            "spread": spread,
            "slippage": slippage,
            "total": fees + spread + slippage,
            "as_pct_of_initial": ((fees + spread + slippage) / initial * 100.0)
            if initial
            else None,
            "cost_drag_on_return": ((initial + gross_pnl) / initial
            - float(run.final_equity) / initial)
            if initial
            else None,
            "per_trade": ((fees + spread + slippage) / len(trades)) if trades else None,
        },
        "mean_net_r": (sum(r_values) / len(r_values)) if r_values else None,
        "mean_net_r_95_ci": [r_interval.lower, r_interval.upper],
        "net_r_samples": len(r_values),
        "exit_reasons": exit_reasons,
        "exit_categories": exit_categories,
        "valid_signals": actionable,
        "rejected_signals": len(run.rejected_signals),
        "rejected_examples": run.rejected_signals[:10],
        # A trade is a round trip: one entry fill and one exit fill. Reporting
        # the trade count as "orders" would halve the real order count, so the
        # two are kept separate.
        "filled_orders": len(trades) * 2,
        "round_trip_trades": len(trades),
        # The engine never leaves a position unaccounted for: anything still
        # open at the last bar is liquidated at that bar's close and recorded
        # with ``end_of_data``. So the number still open after the run is zero,
        # while the number *carried into* the final bar and force-closed is the
        # end_of_data count. Both are reported to keep that distinction visible.
        "open_positions_at_end": 0,
        "positions_liquidated_at_end": end_of_data_exits,
        "risk_violations": len(run.risk_violations),
        "monthly_returns": metrics.monthly_returns,
        "yearly_returns": metrics.yearly_returns,
        "assumptions": {"round_trip_cost_rate": str(assumptions.costs.round_trip_cost_rate())},
    }


def daily_equity_series(run: BacktestRun) -> dict[str, Any]:
    """Equity and fractional drawdown sampled at UTC day close, for charts."""
    times: list[str] = []
    equity: list[float] = []
    drawdown: list[float] = []
    last_day = None
    peak = 0.0
    for point in run.equity_curve:
        day = point.time.date()
        value = float(point.equity)
        peak = max(peak, value)
        fraction = (value / peak - 1.0) if peak > 0 else 0.0
        if day == last_day:
            equity[-1] = value
            drawdown[-1] = fraction
            continue
        times.append(f"{day.isoformat()}T00:00:00+00:00")
        equity.append(value)
        drawdown.append(fraction)
        last_day = day
    return {"time": times, "equity": equity, "drawdown": drawdown}


# ---------------------------------------------------------------------------
# Regime attribution
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RegimeConfig:
    """Fixed, look-ahead-free regime labels.

    ``lookback_bars`` of 30 days and absolute thresholds are used instead of
    sample quantiles so a label never depends on data from later in the test.
    The label at entry uses only the bars strictly before the entry bar.
    """

    lookback_bars: int = 30 * 24
    bull_return: float = 0.05
    bear_return: float = -0.05
    high_vol: float = 0.80


def regime_at(
    candles: Sequence[CandleData], index: int, config: RegimeConfig
) -> dict[str, str]:
    """Trend and volatility label using bars ``[index - lookback, index)`` only."""
    if index < config.lookback_bars + 1:
        return {"trend": "insufficient_history", "volatility": "insufficient_history"}
    window = candles[index - config.lookback_bars : index]
    closes = [float(c.close) for c in window]
    total_return = closes[-1] / closes[0] - 1.0

    log_returns = [
        math.log(closes[i] / closes[i - 1])
        for i in range(1, len(closes))
        if closes[i - 1] > 0 and closes[i] > 0
    ]
    if len(log_returns) > 1:
        mean = sum(log_returns) / len(log_returns)
        variance = sum((r - mean) ** 2 for r in log_returns) / (len(log_returns) - 1)
        annual_vol = math.sqrt(variance) * math.sqrt(BARS_PER_YEAR)
    else:
        annual_vol = float("nan")

    if total_return >= config.bull_return:
        trend = "bull"
    elif total_return <= config.bear_return:
        trend = "bear"
    else:
        trend = "sideways"
    volatility = "high_vol" if annual_vol >= config.high_vol else "normal_vol"
    return {"trend": trend, "volatility": volatility}


def regime_attribution(
    run: BacktestRun,
    candles: Sequence[CandleData],
    config: RegimeConfig | None = None,
) -> dict[str, Any]:
    """Per-regime trade count and net PnL for one full-period run.

    An entry's label comes from the bars before that entry, so the same
    classification would have been available to a live trader at that moment.
    """
    cfg = config or RegimeConfig()
    index_of = {_aware(c.open_time): i for i, c in enumerate(candles)}
    buckets: dict[str, dict[str, Any]] = {}

    def bucket(key: str) -> dict[str, Any]:
        return buckets.setdefault(
            key,
            {
                "trades": 0,
                "wins": 0,
                "net_pnl": 0.0,
                "gross_pnl": 0.0,
                "costs": 0.0,
            },
        )

    for trade in run.trades:
        index = index_of.get(_aware(trade.entry_time))
        if index is None:
            label = {"trend": "unmapped", "volatility": "unmapped"}
        else:
            label = regime_at(candles, index, cfg)
        for dimension in ("trend", "volatility"):
            entry = bucket(f"{dimension}:{label[dimension]}")
            entry["trades"] += 1
            entry["wins"] += 1 if trade.net_pnl > ZERO else 0
            entry["net_pnl"] += float(trade.net_pnl)
            entry["gross_pnl"] += float(trade.gross_pnl)
            entry["costs"] += float(trade.total_costs)

    return dict(sorted(buckets.items()))


# ---------------------------------------------------------------------------
# Benchmark helpers
# ---------------------------------------------------------------------------


def buy_and_hold_return(
    candles: Sequence[CandleData], *, allocation: float = 1.0
) -> float:
    """Frictionless reference return, for a quick sanity check only."""
    if len(candles) < 2:
        return 0.0
    return allocation * (float(candles[-1].close) / float(candles[0].open) - 1.0)


__all__ = [
    "COST_SCENARIOS",
    "DEFAULT_PERIODS",
    "DEMO_STRATEGY_PARAMETERS",
    "PRODUCTION_STRATEGIES",
    "STRATEGY_SOURCE_FILES",
    "STRATEGY_WARMUP_BARS",
    "EvaluationPeriod",
    "ExecutionAssumptions",
    "RegimeConfig",
    "buy_and_hold_return",
    "cash_summary",
    "daily_equity_series",
    "ensure_production_strategies",
    "longest_losing_streak",
    "mean_net_r",
    "period_window",
    "regime_at",
    "regime_attribution",
    "rolling_windows",
    "run_buy_and_hold",
    "run_production_strategy",
    "slice_period",
    "strategy_snapshot",
    "summarize_run",
    "wilson_interval",
]
