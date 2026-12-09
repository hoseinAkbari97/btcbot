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

    def fingerprint(self) -> str:
        """Stable identity for de-duplication across restarts.

        Uses the source URL/title and publication time when available; a
        re-fetched item with the same identity is not stored twice.
        """
        title = str(self.findings.get("title") or self.findings.get("headline") or "")
        identity = "|".join(
            [
                self.agent_id,
                self.source_url or self.source,
                title.strip().lower(),
                self.published_at.isoformat() if self.published_at else "",
            ]
        )
        return hashlib.sha256(identity.encode("utf-8")).hexdigest()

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
            "fingerprint": self.fingerprint(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "IntelligenceResult | None":
        try:
            return cls(
                agent_id=data["agent_id"],
                agent_version=data["agent_version"],
                asset=data["asset"],
                market=data["market"],
                observed_at=datetime.fromisoformat(data["observed_at"]),
                published_at=(
                    datetime.fromisoformat(data["published_at"]) if data.get("published_at") else None
                ),
                source=data["source"],
                source_url=data.get("source_url"),
                findings=data.get("findings") or {},
                sentiment=data.get("sentiment", "unknown"),
                confidence=float(data.get("confidence") or 0.0),
                relevance_horizon=data.get("relevance_horizon", "short"),
                evidence=list(data.get("evidence") or []),
                uncertainty=data.get("uncertainty", ""),
                data_freshness=data.get("data_freshness", "unknown"),
            )
        except (KeyError, ValueError, TypeError):
            return None


@runtime_checkable
class IntelligenceAgent(Protocol):
    agent_id: str
    version: str

    async def run(self, asset: str, market: str = "crypto") -> list[IntelligenceResult]: ...


class IntelligenceBus:
    """In-memory view over persisted intelligence observations.

    The bus is rehydrated from ``trading_events`` at startup, so a restart does
    not silently reset what strategies already consumed. It remains
    advisory-only: strategies read a summary, no agent can place orders.
    """

    def __init__(self) -> None:
        self._latest: dict[str, list[IntelligenceResult]] = {}
        self._fingerprints: set[str] = set()

    def publish(self, result: IntelligenceResult) -> bool:
        fingerprint = result.fingerprint()
        if fingerprint in self._fingerprints:
            return False
        self._fingerprints.add(fingerprint)
        key = f"{result.asset}:{result.market}"
        self._latest.setdefault(key, []).append(result)
        self._latest[key] = sorted(self._latest[key], key=lambda r: r.observed_at)[-100:]
        return True

    def has(self, result: IntelligenceResult) -> bool:
        return result.fingerprint() in self._fingerprints

    def hydrate(self, results: list[IntelligenceResult]) -> int:
        return sum(1 for result in results if self.publish(result))

    def latest(self, asset: str, market: str = "crypto", limit: int = 10) -> list[IntelligenceResult]:
        key = f"{asset}:{market}"
        return list(self._latest.get(key, []))[-limit:]

    def aggregate(self, asset: str, market: str = "crypto") -> dict[str, Any]:
        results = self.latest(asset, market, limit=20)
        if not results:
            return {"sentiment": "neutral", "confidence": 0.0, "count": 0, "available": False}
        bullish = sum(1 for r in results if r.sentiment == "bullish")
        bearish = sum(1 for r in results if r.sentiment == "bearish")
        if bullish > bearish:
            sentiment = "bullish"
        elif bearish > bullish:
            sentiment = "bearish"
        else:
            sentiment = "neutral"
        conf = sum(r.confidence for r in results) / len(results)
        return {
            "sentiment": sentiment,
            "confidence": round(conf, 3),
            "count": len(results),
            "available": any(r.data_freshness != "unavailable" for r in results),
        }

    def reset(self) -> None:
        self._latest.clear()
        self._fingerprints.clear()


# singleton
_BUS = IntelligenceBus()


def get_intelligence_bus() -> IntelligenceBus:
    return _BUS
