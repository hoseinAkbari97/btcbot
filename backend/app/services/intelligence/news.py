from __future__ import annotations

import hashlib
import re
import xml.etree.ElementTree as ET
from datetime import datetime, UTC
from typing import Any

import httpx

from .base import IntelligenceResult

CRYPTO_KEYWORDS = {
    "bitcoin": "BTC",
    "btc": "BTC",
    "ethereum": "ETH",
    "eth": "ETH",
}

POSITIVE = {"surge", "rally", "bull", "gain", "approval", "adoption", "growth", "high"}
NEGATIVE = {"crash", "drop", "bear", "loss", "hack", "ban", "regulation", "risk", "low"}


class NewsAgent:
    agent_id = "news_agent"
    version = "1.0.0"

    def __init__(self, sources: list[str] | None = None, timeout: float = 10.0) -> None:
        self.sources = sources or [
            "https://www.coindesk.com/arc/outboundfeeds/rss/",
        ]
        self.timeout = timeout
        self._seen: set[str] = set()

    async def run(self, asset: str = "BTC", market: str = "crypto") -> list[IntelligenceResult]:
        results: list[IntelligenceResult] = []
        errors: list[str] = []
        fetched_any = False
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            for url in self.sources:
                try:
                    resp = await client.get(url)
                    if resp.status_code >= 400:
                        errors.append(f"{url}: HTTP {resp.status_code}")
                        continue
                    items = self._parse_rss(resp.text)
                    fetched_any = True
                except Exception as exc:
                    errors.append(f"{url}: {exc}")
                    continue
                for item in items:
                    title = item.get("title", "")
                    link = item.get("link", "")
                    pub = item.get("published")
                    fingerprint = hashlib.sha256(title.strip().lower().encode()).hexdigest()
                    if fingerprint in self._seen:
                        continue
                    self._seen.add(fingerprint)
                    # relevance filter
                    text = (title + " " + item.get("description", "")).lower()
                    if asset.lower() not in text and asset not in ("BTC", "ETH") and "crypto" not in text:
                        # still include if crypto keywords present
                        if not any(k in text for k in CRYPTO_KEYWORDS):
                            continue
                    sentiment, conf = self._score(text)
                    entities = self._entities(text)
                    results.append(
                        IntelligenceResult(
                            agent_id=self.agent_id,
                            agent_version=self.version,
                            asset=asset,
                            market=market,
                            observed_at=datetime.now(UTC),
                            published_at=pub,
                            source=url,
                            source_url=link or None,
                            findings={
                                "title": title,
                                "description": item.get("description", "")[:500],
                                "entities": entities,
                                "category": self._classify(text),
                            },
                            sentiment=sentiment,
                            confidence=conf,
                            relevance_horizon="short",
                            evidence=[title],
                            uncertainty="Sentiment derived from keyword heuristic; not a forecast.",
                            data_freshness="live" if pub is None else "recent",
                        )
                    )
        if not results:
            # Never leave a failed collection silently empty: record explicitly
            # that no usable data was available and why.
            results.append(
                IntelligenceResult(
                    agent_id=self.agent_id,
                    agent_version=self.version,
                    asset=asset,
                    market=market,
                    observed_at=datetime.now(UTC),
                    published_at=None,
                    source=",".join(self.sources),
                    source_url=None,
                    findings={
                        "data_available": False,
                        "errors": errors,
                        "feeds_fetched": fetched_any,
                    },
                    sentiment="unknown",
                    confidence=0.0,
                    relevance_horizon="short",
                    evidence=[],
                    uncertainty="No news items could be collected; sentiment is unavailable.",
                    data_freshness="unavailable",
                )
            )
        # bound
        return results[:20]

    def _parse_rss(self, xml_text: str) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        try:
            root = ET.fromstring(xml_text)
        except ET.ParseError:
            return out
        # RSS 2.0
        for item in root.iter("item"):
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            desc = (item.findtext("description") or "").strip()
            pub_raw = (item.findtext("pubDate") or "").strip()
            pub = None
            if pub_raw:
                try:
                    # RFC822-ish; fallback
                    from email.utils import parsedate_to_datetime

                    pub = parsedate_to_datetime(pub_raw)
                except Exception:
                    pub = None
            out.append({"title": title, "link": link, "description": desc, "published": pub})
        # Atom
        ns = {"a": "http://www.w3.org/2005/Atom"}
        for entry in root.findall("a:entry", ns):
            title = (entry.findtext("a:title", default="", namespaces=ns) or "").strip()
            link_el = entry.find("a:link", ns)
            link = link_el.get("href", "") if link_el is not None else ""
            desc = (entry.findtext("a:summary", default="", namespaces=ns) or "").strip()
            pub_raw = entry.findtext("a:updated", default="", namespaces=ns) or ""
            pub = None
            if pub_raw:
                try:
                    pub = datetime.fromisoformat(pub_raw.replace("Z", "+00:00"))
                except Exception:
                    pub = None
            out.append({"title": title, "link": link, "description": desc, "published": pub})
        return out

    def _score(self, text: str) -> tuple[str, float]:
        pos = sum(1 for w in POSITIVE if w in text)
        neg = sum(1 for w in NEGATIVE if w in text)
        if pos > neg:
            return "bullish", min(0.9, 0.4 + 0.1 * (pos - neg))
        if neg > pos:
            return "bearish", min(0.9, 0.4 + 0.1 * (neg - pos))
        return "neutral", 0.3

    def _entities(self, text: str) -> list[str]:
        found = []
        for k, v in CRYPTO_KEYWORDS.items():
            if k in text and v not in found:
                found.append(v)
        return found

    def _classify(self, text: str) -> str:
        if any(w in text for w in ("regulation", "sec", "ban")):
            return "regulatory"
        if any(w in text for w in ("hack", "exploit", "security")):
            return "security"
        if any(w in text for w in ("adoption", "partnership", "launch")):
            return "adoption"
        return "general"
