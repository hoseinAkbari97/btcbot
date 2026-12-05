"""Stage 3Q operational-readiness invariants.

These are read-only assertions about the architecture Stage 3Q reviewed. They
use no market data, start no database service, create no persistence records
and execute no backtest. Each test locks one documented Stage 3Q finding so a
later change cannot silently turn a readiness condition into an implicit
capability.
"""

from __future__ import annotations

from app.main import create_app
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
