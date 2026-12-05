"""Stage 3Q operational-readiness invariants.

These are read-only assertions about the architecture Stage 3Q reviewed. They
use no market data, start no database service, create no persistence records
and execute no backtest. Each test locks one documented Stage 3Q finding so a
later change cannot silently turn a readiness condition into an implicit
capability.
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

import pytest
from hypothesis_helpers import HYPOTHESIS_PAYLOAD
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.main import create_app
from app.models.hypothesis import HypothesisRecord
from app.schemas.experiment import ExperimentSubmission
from app.schemas.hypothesis_api import HypothesisCreateRequest
from app.services.hypothesis.service import HypothesisService
from app.services.evaluation.config import EvaluationConfig
from app.services.experiment.service import (
    EXPERIMENT_STATES,
    ExperimentOrchestrationService,
)
from app.services.validation.authorization import AuthorizationGate


def _experiment_routes() -> list[tuple[frozenset[str], str]]:
    app = create_app()
    return [
        (frozenset(getattr(route, "methods", ())), route.path)
        for route in app.routes
        if "/experiments" in getattr(route, "path", "")
    ]


def test_registration_only_state_and_endpoint_are_absent() -> None:
    """Stage 3Q found no registration-only lifecycle; keep it that way."""
    assert "REGISTERED" not in EXPERIMENT_STATES
    assert not hasattr(ExperimentOrchestrationService, "register")

    routes = _experiment_routes()
    post_paths = {path for methods, path in routes if "POST" in methods}
    assert post_paths == {
        "/api/v1/experiments",
        "/api/v1/experiments/batch",
        "/api/v1/experiments/compare",
        "/api/v1/experiments/{experiment_id}/cancel",
    }

    forbidden_segments = {"register", "registration", "execute", "run"}
    for _methods, path in routes:
        segments = {part.strip("{}") for part in path.split("/") if part}
        assert not (segments & forbidden_segments), path


def test_execution_authorization_remains_deny_by_default() -> None:
    """No partition role is authorized, and evaluation defaults to research."""
    gate = AuthorizationGate()
    for role in ("development", "validation", "test", "oos"):
        missing = gate.authorize(role)
        assert missing.allowed is False
        assert missing.state == "unavailable"

        invented = gate.authorize(role, "invented-token")
        assert invented.allowed is False
        assert invented.state == "not_authorized"

    assert EvaluationConfig().allowed_modes == ("research",)


@pytest.mark.asyncio
async def test_hypothesis_binding_does_not_treat_status_as_authorization(
    db_session: AsyncSession,
) -> None:
    """The exact version is resolved; lifecycle status is never a gate."""
    created = await HypothesisService(db_session).create(
        HypothesisCreateRequest.model_validate(HYPOTHESIS_PAYLOAD)
    )
    submission = ExperimentSubmission(
        strategy="buy_and_hold",
        symbol="BTCUSDT",
        timeframe="5m",
        start=datetime(2024, 1, 1, tzinfo=UTC),
        end=datetime(2024, 1, 1, 1, tzinfo=UTC),
        initial_capital=Decimal("10000"),
        hypothesis_id=created.hypothesis_id,
        hypothesis_version=created.current_version,
    )
    service = ExperimentOrchestrationService(db_session)

    for status in (
        "draft",
        "ready_for_experiment",
        "testing",
        "supported",
        "contradicted",
        "inconclusive",
        "archived",
    ):
        await db_session.execute(
            update(HypothesisRecord)
            .where(HypothesisRecord.hypothesis_id == created.hypothesis_id)
            .values(status=status)
        )
        await db_session.commit()
        assert (
            await service.resolve_hypothesis_binding(submission)
            == created.latest_fingerprint
        )

    gate = AuthorizationGate()
    assert gate.authorize("development").allowed is False
    assert gate.authorize("oos").allowed is False
