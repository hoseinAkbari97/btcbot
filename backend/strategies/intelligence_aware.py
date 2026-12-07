"""Strategy that consumes structured market intelligence (advisory)."""

from __future__ import annotations

from dataclasses import dataclass

from app.services.strategy.base import StrategyBase, StrategyMetadata, make_capabilities
from app.services.strategy.capabilities import ConfigField
from app.services.strategy.contract import DecisionContext, DecisionKind, StrategyDecision


@dataclass
class IntelligenceAwareStrategy(StrategyBase):
    metadata = StrategyMetadata(
        name="intelligence_aware_agent",
        version="1.0.0",
        description="Enters long when intelligence sentiment is bullish and confidence high.",
    )
    min_confidence: float = 0.6
    capabilities = make_capabilities(
        name="intelligence_aware_agent",
        version="1.0.0",
        input_data=frozenset({"ohlcv", "news", "fundamental"}),
        warmup_bars=2,
        outputs={DecisionKind.HOLD, DecisionKind.ENTER_LONG, DecisionKind.EXIT_LONG},
        config_schema={
            "min_confidence": {"expected": float, "minimum": 0.0, "maximum": 1.0},
        },
    )

    def decide(self, context: DecisionContext) -> StrategyDecision:
        intel = (context.features or {}).get("intelligence", {})
        sentiment = intel.get("sentiment", "neutral")
        confidence = float(intel.get("confidence", 0.0) or 0.0)
        if context.position is None:
            if sentiment == "bullish" and confidence >= self.min_confidence:
                return StrategyDecision(
                    DecisionKind.ENTER_LONG,
                    confidence=confidence,
                    reason=f"bullish intelligence (conf={confidence:.2f})",
                )
            return StrategyDecision(DecisionKind.HOLD, reason="no bullish intelligence")
        # exit on bearish
        if sentiment == "bearish" and confidence >= self.min_confidence:
            return StrategyDecision(DecisionKind.EXIT_LONG, reason="bearish intelligence")
        return StrategyDecision(DecisionKind.HOLD, reason="holding")
