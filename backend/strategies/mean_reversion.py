"""Mean reversion strategy (code-based)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from app.services.strategy.base import StrategyBase, StrategyMetadata, make_capabilities
from app.services.strategy.contract import DecisionContext, DecisionKind, StrategyDecision


@dataclass
class MeanReversionStrategy(StrategyBase):
    metadata = StrategyMetadata(
        name="mean_reversion_agent",
        version="1.0.0",
        description="Buy when price below SMA by threshold, sell when above.",
    )
    period: int = 20
    threshold_pct: float = 1.0
    capabilities = make_capabilities(
        name="mean_reversion_agent",
        version="1.0.0",
        warmup_bars=20,
        outputs={DecisionKind.HOLD, DecisionKind.ENTER_LONG, DecisionKind.EXIT_LONG},
        config_schema={
            "period": {"expected": int, "minimum": 2, "maximum": 200},
            "threshold_pct": {"expected": float, "minimum": 0.0, "maximum": 10.0},
        },
    )

    def decide(self, context: DecisionContext) -> StrategyDecision:
        history = list(context.history)
        if len(history) < self.period:
            return StrategyDecision(DecisionKind.HOLD, reason="warming up")
        sma = sum((c.close for c in history[-self.period:]), Decimal(0)) / Decimal(self.period)
        price = context.bar.close
        deviation = (price - sma) / sma * Decimal(100)
        if context.position is None and deviation <= -Decimal(str(self.threshold_pct)):
            return StrategyDecision(DecisionKind.ENTER_LONG, reason=f"price {deviation:.2f}% below SMA")
        if context.position is not None and deviation >= Decimal(str(self.threshold_pct)):
            return StrategyDecision(DecisionKind.EXIT_LONG, reason=f"price {deviation:.2f}% above SMA")
        return StrategyDecision(DecisionKind.HOLD, reason="within band")
