"""Typed adapter between the Stage 3AS harness and the frozen Stage 3AQ candidate.

Signal generation and execution remain in the audited Stage 3AQ module.  The
harness consumes that module through an explicit interface and never changes
its economic behavior.
"""

from __future__ import annotations

import copy
from collections.abc import Sequence
from decimal import Decimal
from typing import Protocol, cast

from app.schemas.market_data import CandleData
from app.services.backtest.stage3aq import (
    COST_SCENARIOS,
    PREREGISTRATION_SHA256,
    STRATEGY_ID,
    STRATEGY_VERSION,
    CostScenario,
    EntrySignal,
    RunResult,
    entry_signal,
    run_backtest,
    validate_candles,
)

from .config import COST_ORDER, FROZEN_COST_SCENARIOS, _assert_frozen_candidate_contract


class SignalProvider(Protocol):
    def __call__(self, candles: Sequence[CandleData], index: int) -> EntrySignal | None: ...


class ExecutionEngine(Protocol):
    def __call__(
        self,
        candles: Sequence[CandleData],
        *,
        costs: CostScenario,
        initial_equity: Decimal,
    ) -> RunResult: ...


def frozen_signal_provider() -> SignalProvider:
    """Return the frozen Stage 3AQ signal generator."""
    return entry_signal


def frozen_execution_engine() -> ExecutionEngine:
    """Return the frozen Stage 3AQ execution simulator."""
    return cast(ExecutionEngine, run_backtest)


def candidate_metadata() -> dict[str, str]:
    return {
        "strategy_id": STRATEGY_ID,
        "strategy_version": STRATEGY_VERSION,
        "preregistration_sha256": PREREGISTRATION_SHA256,
    }


def cost_scenario(name: str) -> CostScenario:
    if name not in COST_ORDER:
        raise ValueError(f"unknown cost scenario: {name}")
    _assert_frozen_candidate_contract()
    return COST_SCENARIOS[name]


def verify_candidate_contract() -> dict[str, object]:
    """Verify candidate metadata and cost table still match frozen Stage 3AP."""
    _assert_frozen_candidate_contract()
    return {
        "strategy_id": STRATEGY_ID,
        "strategy_version": STRATEGY_VERSION,
        "preregistration_sha256": PREREGISTRATION_SHA256,
        "cost_scenarios": copy.deepcopy(FROZEN_COST_SCENARIOS),
        "cost_scenarios_verified": True,
    }


class FrozenCandidateAdapter:
    """Explicit contract around the unmodified Stage 3AQ implementation."""

    def __init__(self) -> None:
        verify_candidate_contract()
        self._signal_provider: SignalProvider = frozen_signal_provider()
        self._execution_engine: ExecutionEngine = frozen_execution_engine()

    def validate_market_data(self, candles: Sequence[CandleData]) -> None:
        validate_candles(candles)

    def signal(self, candles: Sequence[CandleData], index: int) -> EntrySignal | None:
        return self._signal_provider(candles, index)

    def run(
        self,
        candles: Sequence[CandleData],
        *,
        scenario: str,
        initial_equity: Decimal,
    ) -> RunResult:
        costs = cost_scenario(scenario)
        result = self._execution_engine(
            candles,
            costs=costs,
            initial_equity=initial_equity,
        )
        if (
            result.strategy_id != STRATEGY_ID
            or result.strategy_version != STRATEGY_VERSION
            or result.preregistration_sha256 != PREREGISTRATION_SHA256
        ):
            raise ValueError("candidate returned inconsistent frozen metadata")
        if result.cost_scenario["name"] != scenario:
            raise ValueError("candidate returned inconsistent cost scenario")
        return result
