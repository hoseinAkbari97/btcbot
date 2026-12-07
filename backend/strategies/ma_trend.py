"""Moving-average trend following strategy (code-based)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from app.schemas.market_data import CandleData
from app.services.strategy.base import StrategyBase, StrategyMetadata, make_capabilities
from app.services.strategy.contract import DecisionContext, DecisionKind, StrategyDecision


@dataclass
class MaTrendStrategy(StrategyBase):
    metadata = StrategyMetadata(
        name="ma_trend_agent",
        version="1.0.0",
        description="Long when fast SMA above slow SMA.",
    )
    fast: int = 5
    slow: int = 20
    capabilities = make_capabilities(
        name="ma_trend_agent",
        version="1.0.0",
        warmup_bars=20,
        outputs={DecisionKind.HOLD, DecisionKind.ENTER_LONG, DecisionKind.EXIT_LONG},
        config_schema={
            "fast": {"expected": int, "minimum": 1, "maximum": 50},
            "slow": {"expected": int, "minimum": 2, "maximum": 200},
        },
    )

    def _sma(self, period: int) -> Decimal | None:
        if len(self._history) < period:
            return None
        return sum((c.close for c in self._history[-period:]), Decimal(0)) / Decimal(period)

    def decide(self, context: DecisionContext) -> StrategyDecision:
        self._history = list(context.history)
        fast = self._sma(self.fast)
        slow = self._sma(self.slow)
        if fast is None or slow is None:
            return StrategyDecision(DecisionKind.HOLD, reason="warming up")
        if context.position is None and fast > slow:
            return StrategyDecision(DecisionKind.ENTER_LONG, reason="fast above slow")
        if context.position is not None and fast < slow:
            return StrategyDecision(DecisionKind.EXIT_LONG, reason="fast below slow")
        return StrategyDecision(DecisionKind.HOLD, reason="no trend change")

    def __post_init__(self) -> None:
        self._history: list[CandleData] = []
