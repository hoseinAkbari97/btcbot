"""Stage 3J repository and service tests with synthetic persistence only."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

import pytest
from hypothesis_helpers import HYPOTHESIS_PAYLOAD, synthetic_report
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.backtest import BacktestRunRecord
from app.models.evaluation import EvaluationReportRecord
from app.models.hypothesis import (
    HypothesisLinkRecord,
    HypothesisRecord,
    HypothesisVersionRecord,
)
from app.models.validation import ValidationFoldRecord, ValidationPlanRecord
from app.repositories.hypothesis import (
    HypothesisConflictError,
)
from app.schemas.hypothesis import HypothesisDefinition
from app.schemas.hypothesis_api import (
    HypothesisAssessmentCreateRequest,
    HypothesisLinkCreateRequest,
    HypothesisRevisionRequest,
    HypothesisTransitionRequest,
)
from app.services.hypothesis.service import HypothesisService, HypothesisServiceError


def _definition(**changes: object) -> HypothesisDefinition:
    return HypothesisDefinition.model_validate({**HYPOTHESIS_PAYLOAD, **changes})


async def _plan(session: AsyncSession, *, execution_state: str = "plan_created") -> str:
    plan_id = "vp_synthetic_plan"
    session.add(
        ValidationPlanRecord(
            id="plan-row-synthetic",
            plan_id=plan_id,
            schema_version="3i.0",
            plan_fingerprint="a" * 64,
            plan={},
            authorization_status="unavailable",
            execution_state=execution_state,
        )
    )
    await session.commit()
    return plan_id


async def _report(session: AsyncSession) -> tuple[str, str]:
    run_id = "synthetic-run"
    session.add(
        BacktestRunRecord(
            id=run_id,
            strategy_name="synthetic_buy_and_hold",
            symbol="SYNTHETIC/USDT",
            timeframe="5m",
            period_start=datetime(2026, 1, 1, tzinfo=UTC),
            period_end=datetime(2026, 1, 2, tzinfo=UTC),
            candle_count=10,
            initial_capital=Decimal("10000"),
            final_equity=Decimal("10000"),
            fee_rate=Decimal("0"),
            spread_rate=Decimal("0"),
            slippage_rate=Decimal("0"),
            latency_bars=1,
        )
    )
    report = synthetic_report()
    report_id = "synthetic-report"
    session.add(
        EvaluationReportRecord(
            id=report_id,
            run_id=run_id,
            report=report,
            report_digest="d" * 64,
            config_fingerprint="c" * 64,
            input_fingerprint="i" * 64,
            method_version="3d.1",
        )
    )
    await session.commit()
    return run_id, report_id


@pytest.mark.asyncio
async def test_repository_appends_versions_and_keeps_original_definition(
    db_session: AsyncSession,
) -> None:
    from app.services.hypothesis.identity import build_initial_version, build_revision

    service = HypothesisService(db_session)
    definition = _definition()
    initial = build_initial_version(definition)
    parent = await service.repository.create(initial)
    await db_session.commit()
    assert parent.status == "draft"
    assert parent.current_version == 1

    with pytest.raises(HypothesisConflictError):
        await service.repository.create(initial)

    revision_definition = _definition(
        statement=definition.statement + " Revised synthetic statement."
    )
    revision = build_revision(
        revision_definition,
        hypothesis_id=parent.hypothesis_id,
        version=2,
        previous_fingerprint=initial.definition_fingerprint,
        change_rationale="synthetic revision",
    )
    await service.repository.create_revision(revision)
    await db_session.commit()

    versions = await service.repository.list_versions(parent.hypothesis_id)
    assert [item.version for item in versions] == [1, 2]
    assert versions[0].definition == initial.model_dump(
        include=set(HypothesisDefinition.model_fields)
    ) or versions[0].definition["statement"] == definition.statement
    assert versions[1].definition["statement"] != versions[0].definition["statement"]

    rows, has_more = await service.repository.list_hypotheses(limit=1)
    assert len(rows) == 1 and not has_more
    stored = await db_session.scalar(
        select(HypothesisVersionRecord).where(
            HypothesisVersionRecord.hypothesis_id == parent.hypothesis_id,
            HypothesisVersionRecord.version == 1,
        )
    )
    assert isinstance(stored, HypothesisVersionRecord)
    assert stored.definition_fingerprint == initial.definition_fingerprint


@pytest.mark.asyncio
async def test_service_links_are_idempotent_and_ignore_client_status(
    db_session: AsyncSession,
) -> None:
    service = HypothesisService(db_session)
    parent = await service.create(_definition())
    plan_id = await _plan(db_session, execution_state="oos_authorized")
    request = HypothesisLinkCreateRequest(
        kind="validation_plan",
        validation_plan_id=plan_id,
        verification_status="verified",
        execution_status="completed",
        notes="synthetic link",
    )
    link = await service.link(parent.hypothesis_id, request)
    again = await service.link(parent.hypothesis_id, request)
    assert link.id == again.id
    assert link.verification_status == "unavailable"
    assert link.execution_status == "recorded"
    rows = await service.repository.list_links(parent.hypothesis_id)
    assert len(rows) == 1

    with pytest.raises(HypothesisServiceError, match="64-hex"):
        await service.link(
            parent.hypothesis_id,
            request.model_copy(
                update={"dataset_fingerprint": "a" * 16, "notes": "synthetic legacy id"}
            ),
        )

    assessment = await service.assess(
        parent.hypothesis_id, HypothesisAssessmentCreateRequest()
    )
    second = await service.assess(
        parent.hypothesis_id, HypothesisAssessmentCreateRequest()
    )
    assert assessment.id == second.id
    assert not assessment.summary["multiple_testing"]["oos_partition_exposed"]


@pytest.mark.asyncio
async def test_validation_fold_link_inherits_oos_authorization_state(
    db_session: AsyncSession,
) -> None:
    service = HypothesisService(db_session)
    parent = await service.create(_definition())
    plan_id = await _plan(db_session)
    fold_id = "vf_synthetic_oos"
    db_session.add(
        ValidationFoldRecord(
            id=fold_id,
            plan_id=plan_id,
            plan_fingerprint="a" * 64,
            fold_index=0,
            partition={
                "partitions": [
                    {
                        "role": "oos",
                        "start": "2026-01-01T00:00:00Z",
                        "end": "2026-01-02T00:00:00Z",
                        "context_start": None,
                    }
                ]
            },
            excluded=[],
            warnings=[],
            dataset_fingerprint="d" * 64,
            configuration_fingerprint="c" * 64,
            strategy_name="synthetic",
            strategy_version="1",
            execution_status="not_authorized",
        )
    )
    await db_session.commit()
    await service.link(
        parent.hypothesis_id,
        HypothesisLinkCreateRequest(
            kind="validation_fold", validation_fold_id=fold_id
        ),
    )
    assessment = await service.assess(
        parent.hypothesis_id, HypothesisAssessmentCreateRequest()
    )
    assert assessment.outcome == "contradictory_evidence"
    assert any("unauthorized OOS" in reason for reason in assessment.summary["reasons"])


@pytest.mark.asyncio
async def test_transition_requires_verified_supporting_evidence(
    db_session: AsyncSession,
) -> None:
    service = HypothesisService(db_session)
    parent = await service.create(_definition())
    assert parent.status == "draft"

    await service.transition(
        parent.hypothesis_id,
        HypothesisTransitionRequest(
            to_status="ready_for_experiment", reason="synthetic readiness"
        ),
    )
    await service.transition(
        parent.hypothesis_id,
        HypothesisTransitionRequest(to_status="testing", reason="synthetic start"),
    )
    no_evidence = await service.assess(
        parent.hypothesis_id, HypothesisAssessmentCreateRequest()
    )
    with pytest.raises(HypothesisServiceError, match="supporting evidence"):
        await service.transition(
            parent.hypothesis_id,
            HypothesisTransitionRequest(
                to_status="supported",
                reason="synthetic unsupported claim",
                assessment_id=no_evidence.id,
            ),
        )

    _, report_id = await _report(db_session)
    db_session.add(
        HypothesisLinkRecord(
            id="hl_synthetic_verified",
            hypothesis_id=parent.hypothesis_id,
            hypothesis_version=1,
            definition_fingerprint=parent.latest_fingerprint,
            kind="development_experiment",
            run_id="synthetic-run",
            report_id=report_id,
            configuration_fingerprint="c" * 64,
            verification_status="verified",
            execution_status="completed",
            notes="synthetic verified evidence",
        )
    )
    await db_session.commit()
    with pytest.raises(HypothesisServiceError, match="stale"):
        await service.transition(
            parent.hypothesis_id,
            HypothesisTransitionRequest(
                to_status="supported",
                reason="synthetic stale assessment",
                assessment_id=no_evidence.id,
            ),
        )
    supported = await service.assess(
        parent.hypothesis_id, HypothesisAssessmentCreateRequest()
    )
    assert supported.outcome == "supporting_evidence"
    updated = await service.transition(
        parent.hypothesis_id,
        HypothesisTransitionRequest(
            to_status="supported",
            reason="synthetic support",
            assessment_id=supported.id,
        ),
    )
    assert updated.status == "supported"
    with pytest.raises(HypothesisServiceError, match="contradictory evidence"):
        await service.transition(
            parent.hypothesis_id,
            HypothesisTransitionRequest(
                to_status="contradicted", reason="synthetic unsupported contradiction"
            ),
        )
    archived = await service.transition(
        parent.hypothesis_id,
        HypothesisTransitionRequest(to_status="archived", reason="synthetic close"),
    )
    assert archived.status == "archived"
    with pytest.raises(HypothesisServiceError, match="not permitted"):
        await service.transition(
            parent.hypothesis_id,
            HypothesisTransitionRequest(
                to_status="testing", reason="synthetic stale transition"
            ),
        )

    detail = await service.detail(parent.hypothesis_id)
    assert detail["summary"]["status"] == "archived"
    assert {event["to_status"] for event in detail["events"]} == {
        "ready_for_experiment",
        "testing",
        "supported",
        "archived",
    }
    assert all(len(event["id"]) <= 36 for event in detail["events"])
    assert any("profitability" in item for item in detail["limitations"])


@pytest.mark.asyncio
async def test_revision_request_appends_a_new_fingerprint(
    db_session: AsyncSession,
) -> None:
    service = HypothesisService(db_session)
    parent = await service.create(_definition())
    original_fingerprint = parent.latest_fingerprint
    payload = _definition().model_dump()
    payload.pop("created_at")
    payload["change_rationale"] = "synthetic revised mechanism"
    payload["mechanism"] = "Synthetic replacement mechanism for framework tests."
    updated, version = await service.revise(
        parent.hypothesis_id, HypothesisRevisionRequest.model_validate(payload)
    )
    assert version == 2
    assert updated.current_version == 2
    assert updated.latest_fingerprint != original_fingerprint
    parent_rows = await db_session.scalars(
        select(HypothesisRecord).where(
            HypothesisRecord.hypothesis_id == parent.hypothesis_id
        )
    )
    assert len(list(parent_rows)) == 1
