"""Stage 3AQ isolated implementation package.

Research-only. Not registered in production, DEMO, or LIVE.
"""

from app.services.backtest.stage3aq.btcusdt_4h_trend_pullback_continuation import (
    BASE_COSTS,
    CONSERVATIVE_COSTS,
    COST_SCENARIOS,
    OPTIMISTIC_COSTS,
    PREREGISTRATION_SHA256,
    STRATEGY_ID,
    STRATEGY_VERSION,
    CostScenario,
    EntrySignal,
    RunResult,
    Trade,
    atr,
    entry_signal,
    is_pullback,
    is_stabilization,
    is_uptrend,
    iter_trade_dicts,
    passes_minimum_target,
    prior_high,
    run_backtest,
    sma,
    validate_candles,
)

__all__ = [
    "BASE_COSTS",
    "CONSERVATIVE_COSTS",
    "COST_SCENARIOS",
    "OPTIMISTIC_COSTS",
    "PREREGISTRATION_SHA256",
    "STRATEGY_ID",
    "STRATEGY_VERSION",
    "CostScenario",
    "EntrySignal",
    "RunResult",
    "Trade",
    "atr",
    "entry_signal",
    "is_pullback",
    "is_stabilization",
    "is_uptrend",
    "iter_trade_dicts",
    "passes_minimum_target",
    "prior_high",
    "run_backtest",
    "sma",
    "validate_candles",
]
