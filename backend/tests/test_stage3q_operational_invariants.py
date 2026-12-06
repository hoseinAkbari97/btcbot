"""Stage 3Q operational-readiness invariants.

These are read-only assertions about the architecture Stage 3Q reviewed. They
use no market data, start no database service, touch no persistent database
and execute no backtest; the two hypothesis tests write only to an ephemeral
in-memory SQLite session. Each test locks one documented Stage 3Q finding so a
later change cannot silently turn a readiness condition into an implicit
capability.
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pytest
import yaml
from hypothesis_helpers import HYPOTHESIS_PAYLOAD
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.main import create_app
from app.models.hypothesis import HypothesisRecord
from app.repositories.hypothesis import HypothesisConflictError
from app.schemas.experiment import ExperimentSubmission
from app.schemas.hypothesis_api import (
    HypothesisCreateRequest,
    HypothesisRevisionRequest,
)
from app.services.evaluation.config import EvaluationConfig
from app.services.experiment.service import (
    EXPERIMENT_STATES,
    ExperimentOrchestrationService,
)
from app.services.hypothesis.service import HypothesisService
from app.services.provenance.strategy import strategy_identity
from app.services.validation.authorization import AuthorizationGate


def _experiment_routes() -> list[tuple[frozenset[str], str]]:
    app = create_app()
    return [
        (frozenset(getattr(route, "methods", ())), route.path)
        for route in app.routes
        if "/experiments" in getattr(route, "path", "")
    ]


def test_registration_only_state_and_endpoint_are_present() -> None:
    """Stage 3X adds a registration-only lifecycle; execution paths stay absent."""
    assert "REGISTERED" in EXPERIMENT_STATES
    assert hasattr(ExperimentOrchestrationService, "register")
    assert hasattr(ExperimentOrchestrationService, "execute_registered")

    routes = _experiment_routes()
    post_paths = {path for methods, path in routes if "POST" in methods}
    assert "/api/v1/experiments/register" in post_paths
    assert "/api/v1/experiments" in post_paths

    # Execution entry points must remain absent.
    forbidden_segments = {"execute", "run"}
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


def test_postgres_compose_configuration_matches_runtime_settings() -> None:
    """Stage 3Q found the PostgreSQL configuration sound; keep it coherent."""
    root = Path(__file__).resolve().parents[2]
    compose = yaml.safe_load((root / "docker-compose.yml").read_text())
    service = compose["services"]["postgres"]

    assert service["image"] == "postgres:16-alpine"
    assert service["environment"] == {
        "POSTGRES_DB": "btcbot",
        "POSTGRES_USER": "btcbot",
        "POSTGRES_PASSWORD": "btcbot",
    }
    assert "postgres_data:/var/lib/postgresql/data" in service["volumes"]
    assert "postgres_data" in compose["volumes"]
    assert service["ports"] == ["5432:5432"]
    assert "pg_isready -U btcbot -d btcbot" in " ".join(service["healthcheck"]["test"])

    backend = compose["services"]["backend"]
    assert backend["depends_on"]["postgres"]["condition"] == "service_healthy"
    assert "btcbot:btcbot@postgres:5432/btcbot" in backend["environment"]["DATABASE_URL"]

    assert (
        Settings().database_url
        == "postgresql+asyncpg://btcbot:btcbot@localhost:5432/btcbot"
    )


def test_declared_strategy_source_identity_is_stable_and_complete() -> None:
    """The March-3O source change is captured, not hard-coded, at read time."""
    first = strategy_identity("buy_and_hold")
    second = strategy_identity("buy_and_hold")

    assert first.source_sha256 is not None
    assert len(first.source_sha256) == 64
    assert first.source_sha256 == second.source_sha256
    assert first.source_unavailable_reason is None
    assert first.module and first.qualname


@pytest.mark.asyncio
async def test_hypothesis_versions_are_append_only_and_never_overwritten(
    db_session: AsyncSession,
) -> None:
    """A revision appends version 2; version 1 keeps its original definition."""
    service = HypothesisService(db_session)
    request = HypothesisCreateRequest.model_validate(HYPOTHESIS_PAYLOAD)
    parent = await service.create(request)
    original_fingerprint = parent.latest_fingerprint
    original_statement = HYPOTHESIS_PAYLOAD["statement"]

    with pytest.raises(HypothesisConflictError):
        await service.create(request)

    revision_payload = dict(HYPOTHESIS_PAYLOAD)
    revision_payload.pop("created_at", None)
    revision_payload["change_rationale"] = "synthetic Stage 3Q revision"
    revision_payload["statement"] = (
        original_statement + " Revised for the immutable-version test."
    )
    updated, version = await service.revise(
        parent.hypothesis_id,
        HypothesisRevisionRequest.model_validate(revision_payload),
    )
    assert version == 2
    assert updated.current_version == 2

    versions = await service.repository.list_versions(parent.hypothesis_id)
    assert [row.version for row in versions] == [1, 2]
    assert versions[0].definition["statement"] == original_statement
    assert versions[0].definition_fingerprint == original_fingerprint
    assert versions[1].previous_fingerprint == original_fingerprint
    assert versions[1].definition["statement"] != original_statement
