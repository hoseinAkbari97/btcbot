from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from app.core.database import get_db_session
from app.main import create_app

START = datetime(2024, 1, 1, tzinfo=UTC)

PLAN_PAYLOAD = {
    "symbol": "BTCUSDT",
    "timeframe": "5m",
    "dataset_fingerprint": "a" * 64,
    "source_ids": ["source-a"],
    "partitions": [
        {
            "role": "development",
            "start": "2024-01-01T00:00:00Z",
            "end": "2024-01-01T00:20:00Z",
            "context_start": None,
        },
        {
            "role": "test",
            "start": "2024-01-01T00:20:00Z",
            "end": "2024-01-01T01:50:00Z",
            "context_start": None,
        },
        {
            "role": "oos",
            "start": "2024-01-01T01:50:00Z",
            "end": "2024-01-01T02:00:00Z",
            "context_start": None,
        },
    ],
    "strategy_name": "buy_and_hold",
    "strategy_version": "1",
    "configuration_fingerprint": "b" * 64,
    "initial_capital": "10000.00",
    "fee_rate": "0.0004",
    "spread_rate": "0.0001",
    "slippage_rate": "0.0001",
    "warmup_bars": 1,
    "created_at": "2024-01-01T00:00:00Z",
}

FOLD_CONFIG = {
    "start": "2024-01-01T00:00:00Z",
    "end": "2024-01-01T01:50:00Z",
    "train_seconds": 1200,
    "test_seconds": 3600,
    "step_seconds": 3600,
    "max_folds": 1,
}


def client_with_session(db_session):
    async def override_session() -> AsyncIterator:
        yield db_session

    app = create_app()
    app.dependency_overrides[get_db_session] = override_session
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


@pytest.mark.asyncio
async def test_validation_api_shows_immutable_plan_and_denied_execution(db_session) -> None:
    async with client_with_session(db_session) as client:
        created = await client.post("/api/v1/validation/plans", json=PLAN_PAYLOAD)
        assert created.status_code == 201, created.text
        plan = created.json()
        assert plan["execution_state"] == "plan_created"
        assert plan["authorization_status"] == "unavailable"

        detail = await client.get(f"/api/v1/validation/plans/{plan['plan_id']}")
        assert detail.status_code == 200
        payload = detail.json()
        assert [item["role"] for item in payload["partitions"]] == [
            "development",
            "test",
            "oos",
        ]
        assert payload["plan"]["plan_fingerprint"] == plan["plan_fingerprint"]
        assert payload["aggregation"]["total_folds"] == 0
        assert payload["aggregation"]["net_return_median"] is None
        assert "no single robustness score is computed" in payload["aggregation"]["limitations"]

        prepared = await client.post(
            f"/api/v1/validation/plans/{plan['plan_id']}/partitions"
        )
        assert prepared.status_code == 200
        assert prepared.json()["states"] == ["prepared"] * 3

        folds = await client.get(f"/api/v1/validation/plans/{plan['plan_id']}/folds")
        assert folds.status_code == 200
        oos = [
            item
            for item in folds.json()["folds"]
            if any(part["role"] == "oos" for part in item["partition"]["partitions"])
        ]
        assert len(oos) == 1
        assert oos[0]["execution_status"] == "not_authorized"
        assert oos[0]["execution_permitted"] is False
        assert oos[0]["dataset_fingerprint"] == "unavailable"

        executed = await client.post(f"/api/v1/validation/folds/{oos[0]['id']}/execute")
        assert executed.status_code == 200
        assert executed.json()["state"] == "not_authorized"
        assert executed.json()["run_id"] is None

        after = await client.get(f"/api/v1/validation/plans/{plan['plan_id']}")
        assert after.json()["plan"]["plan_fingerprint"] == plan["plan_fingerprint"]
        assert after.json()["plan"]["execution_state"] == "plan_created"
        assert after.json()["aggregation"]["unavailable_folds"] == 3


@pytest.mark.asyncio
async def test_validation_api_rejects_folds_outside_frozen_plan(db_session) -> None:
    async with client_with_session(db_session) as client:
        created = await client.post("/api/v1/validation/plans", json=PLAN_PAYLOAD)
        plan_id = created.json()["plan_id"]
        outside = {
            **FOLD_CONFIG,
            "start": (START + timedelta(days=1)).isoformat().replace("+00:00", "Z"),
            "end": (START + timedelta(days=2)).isoformat().replace("+00:00", "Z"),
        }
        response = await client.post(
            f"/api/v1/validation/plans/{plan_id}/folds", json=outside
        )
        assert response.status_code == 422
        assert "leaves the frozen plan window" in response.json()["detail"]


@pytest.mark.asyncio
async def test_validation_api_oos_state_transitions_are_denied(db_session) -> None:
    async with client_with_session(db_session) as client:
        created = await client.post("/api/v1/validation/plans", json=PLAN_PAYLOAD)
        plan_id = created.json()["plan_id"]

        authorized = await client.post(f"/api/v1/validation/plans/{plan_id}/oos/authorize")
        assert authorized.status_code == 200
        assert authorized.json()["state"] == "not_authorized"

        verified = await client.post(f"/api/v1/validation/plans/{plan_id}/oos/verify")
        assert verified.status_code == 200
        assert verified.json()["state"] == "not_verifiable"

        detail = await client.get(f"/api/v1/validation/plans/{plan_id}")
        assert detail.json()["plan"]["execution_state"] == "plan_created"
        assert detail.json()["plan"]["authorization_status"] == "unavailable"
