from __future__ import annotations

from datetime import datetime, UTC
from typing import Any

from .base import IntelligenceResult


class FundamentalAgent:
    agent_id = "fundamental_agent"
    version = "1.0.0"

    def __init__(self, data_provider: Any = None) -> None:
        # data_provider: optional callable(asset) -> dict of metrics, or dict
        self.data_provider = data_provider

    async def run(self, asset: str = "BTC", market: str = "crypto") -> list[IntelligenceResult]:
        data = None
        if callable(self.data_provider):
            try:
                data = self.data_provider(asset)
            except Exception:
                data = None
        elif isinstance(self.data_provider, dict):
            data = self.data_provider.get(asset)

        findings: dict[str, Any] = {}
        sentiment = "neutral"
        confidence = 0.2
        uncertainty = "No reliable fundamental data available; assessment is informational only."
        evidence: list[str] = []

        if isinstance(data, dict) and data:
            # Only use provided metrics; do not invent.
            for key in ("market_cap", "volume_24h", "circulating_supply", "hash_rate", "active_addresses"):
                if key in data:
                    findings[key] = data[key]
                    evidence.append(f"{key}={data[key]}")
            # simple heuristic: if provided trend metric
            trend = data.get("trend")
            if trend in ("up", "down", "flat"):
                sentiment = "bullish" if trend == "up" else "bearish" if trend == "down" else "neutral"
                confidence = 0.5
                uncertainty = "Heuristic based on provided trend metric."
        else:
            findings["data_available"] = False

        return [
            IntelligenceResult(
                agent_id=self.agent_id,
                agent_version=self.version,
                asset=asset,
                market=market,
                observed_at=datetime.now(UTC),
                published_at=None,
                source="user_provided" if data else "none",
                source_url=None,
                findings=findings,
                sentiment=sentiment,
                confidence=confidence,
                relevance_horizon="medium",
                evidence=evidence,
                uncertainty=uncertainty,
                data_freshness="provided" if data else "unavailable",
            )
        ]
