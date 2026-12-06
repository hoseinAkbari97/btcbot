"""Stage 3X registration-only workflow tests.

Synthetic fixtures only. No backtest is executed; registration must never
invoke the runner.
"""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from test_experiment_pipeline import (
    INGESTION_ID,
    SOURCE_ID,
    client_for,
    seed_experiment_identity,
    submit as submit_payload,
)
from app.services.experiment.service import ExperimentOrchestrationService

pytestmark = pytest.mark.asyncio


async def _registered(db_session) -> tuple[AsyncClient, dict]:
    await seed_experiment_identity(db_session)
    payload = {
        "strategy": "buy_and_hold",
        "symbol": "BTCUSDT",
        "timeframe": "5m",
        "start": "2024-01-01T00:00:00Z",
        "end": "2024-01-01T01:00:00Z",
        "initial_capital": "10000",
        "source_id": SOURCE_ID,
        "ingestion_id": INGESTION_ID,
        "max_candles": 1000,
        "warmup_bars": 0,
    }
    return client_for(db_session), payload


async def test_registration_does_not_invoke_runner(db_session, monkeypatch):
    client, payload = await _registered(db_session)

    def _boom(*args, **kwargs):
        raise AssertionError("runner must not be invoked during registration")

    monkeypatch.setattr(
        "app.services.experiment.service.run_backtest", _boom
    )

    async with client as c:
        response = await c.post("/api/v1/experiments/register", json=payload)

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "REGISTERED"
    assert body["backtest_run_id"] is None
    assert body["evaluation_report_id"] is None


async def test_registration_idempotent(db_session):
    client, payload = await _registered(db_session)

    async with client as c:
        first = await c.post("/api/v1/experiments/register", json=payload)
        second = await c.post("/api/v1/experiments/register", json=payload)

    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["id"] == second.json()["id"]


async def test_registered_experiment_not_executed(db_session):
    client, payload = await _registered(db_session)

    async with client as c:
        response = await c.post("/api/v1/experiments/register", json=payload)

    body = response.json()
    assert body["status"] == "REGISTERED"
    assert body["backtest_run_id"] is None
    assert body["evaluation_report_id"] is None
    assert body["failure_stage"] is None
    assert body["failure_reason"] is None


async def test_registration_rejects_missing_source(db_session):
    client, payload = await _registered(db_session)
    payload["source_id"] = None

    async with client as c:
        response = await c.post("/api/v1/experiments/register", json=payload)

    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail["stage"] == "data"


async def test_registration_rejects_truncation(db_session):
    client, payload = await _registered(db_session)
    payload["max_candles"] = 1

    async with client as c:
        response = await c.post("/api/v1/experiments/register", json=payload)

    assert response.status_code == 422


async def test_execution_remains_deny_by_default(db_session):
    await seed_experiment_identity(db_session)
    service = ExperimentOrchestrationService(db_session)
    # No registered record needed; the gate must deny by default.
    with pytest.raises(PermissionError):
        await service.execute_registered("exp_does_not_exist", authorized=False)

    with pytest.raises(PermissionError):
        await service.execute_registered(
            "exp_does_not_exist", authorized=True, authorization_reference=None
        )
