from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass, field
from datetime import datetime, UTC
from typing import Any, Protocol, runtime_checkable

from sqlalchemy.ext.asyncio import AsyncSession


@dataclass
class IntelligenceResult:
    agent_id: str
    agent_version: str
    asset: str
    market: str
    observed_at: datetime
    published_at: datetime | None
    source: str
    source_url: str | None
    findings: dict[str, Any]
    sentiment: str  # bullish/bearish/neutral/unknown
    confidence: float
    relevance_horizon: str
    evidence: list[str]
    uncertainty: str
    data_freshness: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "agent_id": self.agent_id,
            "agent_version": self.agent_version,
            "asset": self.asset,
            "market": self.market,
            "observed_at": self.observed_at.isoformat(),
            "published_at": self.published_at.isoformat() if self.published_at else None,
            "source": self.source,
            "source_url": self.source_url,
            "findings": self.findings,
            "sentiment": self.sentiment,
            "confidence": self.confidence,
            "relevance_horizon": self.relevance_horizon,
            "evidence": self.evidence,
            "uncertainty": self.uncertainty,
            "data_freshness": self.data_freshness,
        }


@runtime_checkable
class IntelligenceAgent(Protocol):
    agent_id: str
    version: str

    async def run(self, asset: str, market: str = "crypto") -> list[IntelligenceResult]: ...


class IntelligenceBus:
    """In-memory + DB store for intelligence results consumed by strategies."""

    def __init__(self) -> None:
        self._latest: dict[str, list[IntelligenceResult]] = {}

    def publish(self, result: IntelligenceResult) -> None:
        key = f"{result.asset}:{result.market}"
        self._latest.setdefault(key, []).append(result)
        # bound
        self._latest[key] = self._latest[key][-50:]

    def latest(self, asset: str, market: str = "crypto", limit: int = 10) -> list[IntelligenceResult]:
        key = f"{asset}:{market}"
        return list(self._latest.get(key, []))[-limit:]

    def aggregate(self, asset: str, market: str = "crypto") -> dict[str, Any]:
        results = self.latest(asset, market)
        if not results:
            return {"sentiment": "neutral", "confidence": 0.0, "count": 0}
        # simple majority
        bullish = sum(1 for r in results if r.sentiment == "bullish")
        bearish = sum(1 for r in results if r.sentiment == "bearish")
        if bullish > bearish:
            sentiment = "bullish"
        elif bearish > bullish:
            sentiment = "bearish"
        else:
            sentiment = "neutral"
        conf = sum(r.confidence for r in results) / len(results)
        return {"sentiment": sentiment, "confidence": round(conf, 3), "count": len(results)}


# singleton
_BUS = IntelligenceBus()


def get_intelligence_bus() -> IntelligenceBus:
    return _BUS
