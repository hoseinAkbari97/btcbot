"""Stage 3L pre-registration binding tests with synthetic fixtures only.

These tests exercise an experiment definition bound to a synthetic hypothesis.
They assert traceability and immutability, not strategy validity or profitability.
No validation, OOS, Gate 2 or Gate 5 action and no restricted data access occurs.
"""

from __future__ import annotations

from typing import Any

import pytest
from hypothesis_helpers import HYPOTHESIS_PAYLOAD
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from test_backtest_api import seed_candles
from test_experiment_pipeline import client_for, payload

from app.models.backtest import BacktestRunRecord
from app.repositories.experiment import ExperimentRepository
from app.repositories.provenance import RunManifestRepository
from app.schemas.hypothesis_api import HypothesisCreateRequest
from app.services.hypothesis.service import HypothesisService
from app.services.validation.authorization import AuthorizationGate


@pytest.fixture
async def binding_db(db_session: AsyncSession) -> AsyncSession:
    await seed_candles(db_session)
    return db_session


async def _hypothesis(session: AsyncSession) -> tuple[str, int, str]:
    created = await HypothesisService(session).create(
        HypothesisCreateRequest.model_validate(HYPOTHESIS_PAYLOAD)
    )
    return created.hypothesis_id, created.current_version, created.latest_fingerprint


@pytest.mark.asyncio
async def test_bound_experiment_keeps_exact_version_across_api_and_provenance(
    binding_db: AsyncSession,
) -> None:
    hypothesis_id, version, fingerprint = await _hypothesis(binding_db)
    async with client_for(binding_db) as client:
        created = await client.post(
            "/api/v1/experiments",
            json=payload(
                hypothesis_id=hypothesis_id,
                hypothesis_version=version,
                notes="stage 3l synthetic binding",
            ),
        )
        assert created.status_code == 201, created.text
        body = created.json()
        experiment_id = body["id"]

        detail = await client.get(f"/api/v1/experiments/{experiment_id}")
        status = await client.get(f"/api/v1/experiments/{experiment_id}/status")
        evaluation = await client.get(f"/api/v1/experiments/{experiment_id}/evaluation")

    assert status.status_code == 200
    assert detail.status_code == 200
    assert evaluation.status_code == 200
    for response_body in (body, detail.json()):
        assert response_body["hypothesis_id"] == hypothesis_id
        assert response_body["hypothesis_version"] == version
        assert response_body["hypothesis_definition_fingerprint"] == fingerprint
    assert status.json()["hypothesis_id"] == hypothesis_id
    assert status.json()["hypothesis_version"] == version
    assert status.json()["hypothesis_definition_fingerprint"] == fingerprint
    assert evaluation.json()["hypothesis_id"] == hypothesis_id
    assert evaluation.json()["hypothesis_version"] == version
    assert evaluation.json()["hypothesis_definition_fingerprint"] == fingerprint
    assert body["configuration"]["hypothesis_id"] == hypothesis_id
    assert body["configuration"]["hypothesis_version"] == version

    record = await ExperimentRepository(binding_db).get(experiment_id)
    assert record is not None
    original_configuration = dict(record.configuration)
    await ExperimentRepository(binding_db).set_status(record, "COMPLETED")
    await ExperimentRepository(binding_db).set_failure(record, "synthetic", "synthetic note")
    assert record.hypothesis_id == hypothesis_id
    assert record.hypothesis_version == version
    assert record.hypothesis_definition_fingerprint == fingerprint
    assert record.configuration == original_configuration

    manifest = await RunManifestRepository(binding_db).get_for_run(body["backtest_run_id"])
    assert manifest is not None
    assert manifest.manifest["market"]["hypothesis"] == {
        "hypothesis_id": hypothesis_id,
        "hypothesis_version": version,
        "definition_fingerprint": fingerprint,
    }


@pytest.mark.asyncio
async def test_invalid_hypothesis_bindings_reject_before_execution(
    binding_db: AsyncSession,
) -> None:
    hypothesis_id, _version, _fingerprint = await _hypothesis(binding_db)
    cases: list[dict[str, Any]] = [
        {"hypothesis_id": hypothesis_id, "hypothesis_version": 999},
        {
            "hypothesis_id": "hy_0123456789abcdef0123456789abcdef",
            "hypothesis_version": 1,
        },
        {"hypothesis_id": hypothesis_id},
        {"hypothesis_version": 1},
    ]
    async with client_for(binding_db) as client:
        responses = [
            await client.post("/api/v1/experiments", json=payload(**case))
            for case in cases
        ]
        listed = await client.get("/api/v1/experiments")

    assert [response.status_code for response in responses] == [422, 422, 422, 422]
    assert responses[0].json()["detail"]["stage"] == "hypothesis"
    assert responses[1].json()["detail"]["stage"] == "hypothesis"
    for response in responses[2:]:
        assert "hypothesis_id and hypothesis_version" in str(response.json()["detail"])
    assert len(listed.json()) == 2
    assert all(item["status"] == "REJECTED" for item in listed.json())
    run_count = await binding_db.scalar(
        select(func.count()).select_from(BacktestRunRecord)
    )
    assert run_count == 0


@pytest.mark.asyncio
async def test_unbound_experiments_remain_backward_compatible(
    binding_db: AsyncSession,
) -> None:
    async with client_for(binding_db) as client:
        created = await client.post("/api/v1/experiments", json=payload())
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["hypothesis_id"] is None
    assert body["hypothesis_version"] is None
    assert body["hypothesis_definition_fingerprint"] is None
    assert body["configuration"]["hypothesis_id"] is None
    assert body["configuration"]["hypothesis_version"] is None


@pytest.mark.asyncio
async def test_preregistration_did_not_add_an_execution_path(
    binding_db: AsyncSession,
) -> None:
    decision = AuthorizationGate().authorize("oos", "synthetic-reference")
    assert decision.allowed is False
    assert decision.state in {"unavailable", "not_authorized"}

    async with client_for(binding_db) as client:
        created = await client.post("/api/v1/experiments", json=payload())
        experiment_id = created.json()["id"]
        update = await client.post(f"/api/v1/experiments/{experiment_id}")
        validation_routes = await client.get("/api/v1/validation/plans")

    assert update.status_code == 405
    assert validation_routes.status_code == 200
    assert validation_routes.json()["plans"] == []
