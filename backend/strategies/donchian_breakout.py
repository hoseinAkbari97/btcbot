"""Donchian channel breakout strategy (code-based).

Add this file to the strategy directory; the loader registers it automatically.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from app.schemas.market_data import CandleData
from app.services.strategy.base import StrategyBase, StrategyMetadata, make_capabilities
from app.services.strategy.capabilities import ConfigField
from app.services.strategy.contract import DecisionContext, DecisionKind, StrategyDecision


@dataclass
class DonchianBreakoutStrategy(StrategyBase):
    metadata = StrategyMetadata(
        name="donchian_agent",
        version="1.0.0",
        description="Long on Donchian high breakout, exit on low breakout.",
    )
    lookback: int = 20
    capabilities = make_capabilities(
        name="donchian_agent",
        version="1.0.0",
        warmup_bars=20,
        outputs={DecisionKind.HOLD, DecisionKind.ENTER_LONG, DecisionKind.EXIT_LONG},
        config_schema={
            "lookback": {"expected": int, "minimum": 2, "maximum": 200},
        },
    )

    def decide(self, context: DecisionContext) -> StrategyDecision:
        history = list(context.history)
        if len(history) < self.lookback + 1:
            return StrategyDecision(DecisionKind.HOLD, reason="warming up")
        window = history[-(self.lookback + 1):-1]
        high = max(c.high for c in window)
        low = min(c.low for c in window)
        price = context.bar.close
        if context.position is None and price > high:
            return StrategyDecision(DecisionKind.ENTER_LONG, reason=f"breakout above {high}")
        if context.position is not None and price < low:
            return StrategyDecision(DecisionKind.EXIT_LONG, reason=f"breakdown below {low}")
        return StrategyDecision(DecisionKind.HOLD, reason="no breakout")

    def state(self) -> dict[str, Any]:
        return {"lookback": self.lookback}
