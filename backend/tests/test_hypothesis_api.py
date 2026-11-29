"""Bounded Stage 3J HTTP integration tests with synthetic fixtures only."""

from __future__ import annotations

from collections.abc import AsyncIterator

import httpx
import pytest
from hypothesis_helpers import HYPOTHESIS_PAYLOAD

from app.core.database import get_db_session
from app.main import create_app


def client_with_session(db_session) -> httpx.AsyncClient:
    async def override_session() -> AsyncIterator:
        yield db_session

    app = create_app()
    app.dependency_overrides[get_db_session] = override_session
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


@pytest.mark.asyncio
async def test_hypothesis_api_registers_links_assesses_and_preserves_limits(
    db_session,
) -> None:
    async with client_with_session(db_session) as client:
        created = await client.post("/api/v1/hypotheses", json=HYPOTHESIS_PAYLOAD)
        assert created.status_code == 201, created.text
        action = created.json()
        hypothesis_id = action["hypothesis_id"]
        assert hypothesis_id.startswith("hy_")
        assert action["state"] == "created"

        listing = await client.get("/api/v1/hypotheses?limit=1&offset=0")
        assert listing.status_code == 200
        assert listing.json()["limit"] == 1
        assert [item["hypothesis_id"] for item in listing.json()["hypotheses"]] == [
            hypothesis_id
        ]

        detail = await client.get(f"/api/v1/hypotheses/{hypothesis_id}")
        assert detail.status_code == 200
        payload = detail.json()
        assert payload["summary"]["status"] == "draft"
        assert payload["summary"]["current_version"] == 1
        assert payload["definition"]["title"] == HYPOTHESIS_PAYLOAD["title"]
        assert payload["versions"][0]["definition_fingerprint"] == (
            payload["summary"]["latest_fingerprint"]
        )
        assert payload["links"] == []
        assert payload["events"] == []
        assert payload["limitations"]
        assert any("not proof" in item for item in payload["limitations"])

        ready = await client.post(
            f"/api/v1/hypotheses/{hypothesis_id}/transitions",
            json={"to_status": "ready_for_experiment", "reason": "synthetic readiness"},
        )
        assert ready.status_code == 200
        testing = await client.post(
            f"/api/v1/hypotheses/{hypothesis_id}/transitions",
            json={"to_status": "testing", "reason": "synthetic start"},
        )
        assert testing.status_code == 200

        missing = await client.post(
            f"/api/v1/hypotheses/{hypothesis_id}/links",
            json={"kind": "development_experiment", "experiment_id": "missing"},
        )
        assert missing.status_code == 422

        assessed = await client.post(
            f"/api/v1/hypotheses/{hypothesis_id}/assessments", json={}
        )
        assert assessed.status_code == 201
        assessment_id = assessed.json()["artifact_id"]
        assert assessment_id.startswith("ha_")

        denied = await client.post(
            f"/api/v1/hypotheses/{hypothesis_id}/transitions",
            json={
                "to_status": "supported",
                "reason": "synthetic unsupported claim",
                "assessment_id": assessment_id,
            },
        )
        assert denied.status_code == 422

        after = await client.get(f"/api/v1/hypotheses/{hypothesis_id}")
        final = after.json()
        assert final["summary"]["status"] == "testing"
        assert final["assessments"][0]["outcome"] == "insufficient_evidence"
        assert "no correction" in final["multiple_testing"]["interpretation"]
        assert "insufficient" in final["assessments"][0]["summary"]["outcome"]


@pytest.mark.asyncio
async def test_hypothesis_api_rejects_bad_payloads_and_unknown_identifiers(
    db_session,
) -> None:
    async with client_with_session(db_session) as client:
        bad = dict(HYPOTHESIS_PAYLOAD)
        bad["criteria"] = []
        invalid = await client.post("/api/v1/hypotheses", json=bad)
        assert invalid.status_code == 422

        unknown = await client.get("/api/v1/hypotheses/hy_unknown")
        assert unknown.status_code == 404

        bad_limit = await client.get("/api/v1/hypotheses?limit=501")
        assert bad_limit.status_code == 422
