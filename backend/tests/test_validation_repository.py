from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.validation import ValidationFoldRecord, ValidationPlanRecord
from app.repositories.validation import (
    ValidationFoldConflictError,
    ValidationPlanConflictError,
    ValidationPlanIntegrityError,
    ValidationRepository,
)
from app.schemas.validation import (
    ValidationPlan,
    ValidationPlanDefinition,
    WalkForwardConfig,
    WalkForwardFold,
)
from app.services.validation.plans import build_validation_plan, plan_payload
from app.services.validation.walk_forward import build_walk_forward_folds

START = datetime(2021, 1, 1, tzinfo=UTC)


def make_plan(**overrides: object) -> ValidationPlan:
    values: dict[str, object] = {
        "symbol": "BTCUSDT",
        "timeframe": "15m",
        "dataset_fingerprint": "a" * 64,
        "source_ids": ("binance",),
        "partitions": (
            {"role": "development", "start": START, "end": START + timedelta(days=30)},
        ),
        "strategy_name": "candidate_b",
        "strategy_version": "1.0.0",
        "configuration_fingerprint": "b" * 64,
        "initial_capital": Decimal("1000.00"),
        "fee_rate": Decimal("0.0004"),
        "spread_rate": Decimal("0.0001"),
        "slippage_rate": Decimal("0.0001"),
        "created_at": START,
    }
    values.update(overrides)
    return build_validation_plan(ValidationPlanDefinition.model_validate(values))


def make_folds() -> tuple[WalkForwardFold, ...]:
    return build_walk_forward_folds(
        WalkForwardConfig(
            start=START,
            end=START + timedelta(days=10),
            train_seconds=3 * 86400,
            test_seconds=2 * 86400,
            step_seconds=4 * 86400,
            max_folds=2,
        )
    )


@pytest.mark.asyncio
async def test_plan_is_written_once_and_read_back(db_session: AsyncSession) -> None:
    repository = ValidationRepository(db_session)
    plan = make_plan()
    record = await repository.create_plan(plan)

    assert isinstance(record, ValidationPlanRecord)
    assert record.plan_fingerprint == plan.plan_fingerprint
    assert record.plan == plan_payload(plan)
    assert record.authorization_status == "unavailable"
    assert record.execution_state == "plan_created"
    assert (await repository.get_plan(plan.plan_id)) is record

    with pytest.raises(ValidationPlanConflictError):
        await repository.create_plan(plan)


@pytest.mark.asyncio
async def test_plan_lifecycle_update_does_not_alter_frozen_design(
    db_session: AsyncSession,
) -> None:
    repository = ValidationRepository(db_session)
    plan = make_plan()
    await repository.create_plan(plan)
    updated = await repository.set_lifecycle(
        plan.plan_id,
        authorization_status="not_authorized",
        execution_state="development_execution_completed",
    )
    assert updated.authorization_status == "not_authorized"
    assert updated.execution_state == "development_execution_completed"
    assert updated.plan_fingerprint == plan.plan_fingerprint
    assert updated.plan["strategy_name"] == "candidate_b"


@pytest.mark.asyncio
async def test_corrupt_plan_payload_is_refused(db_session: AsyncSession) -> None:
    repository = ValidationRepository(db_session)
    plan = make_plan()
    corrupted = plan.model_copy(update={"plan_fingerprint": "c" * 64})
    with pytest.raises(ValidationPlanIntegrityError):
        await repository.create_plan(corrupted)


@pytest.mark.asyncio
async def test_folds_are_written_without_results_and_are_unique(
    db_session: AsyncSession,
) -> None:
    repository = ValidationRepository(db_session)
    plan = make_plan()
    await repository.create_plan(plan)
    folds = make_folds()

    records = await repository.create_folds(
        plan, folds, dataset_fingerprint=plan.dataset_fingerprint
    )
    assert [item.fold_index for item in records] == [0, 1]
    assert all(isinstance(item, ValidationFoldRecord) for item in records)
    assert all(item.run_id is None and item.report_id is None for item in records)
    assert all(item.verification_status == "unavailable" for item in records)
    assert all(item.execution_status == "new" for item in records)
    assert all(
        item.plan_fingerprint == plan.plan_fingerprint
        for item in records
    )
    assert records[0].partition["partitions"][0]["role"] == "development"

    with pytest.raises(ValidationFoldConflictError):
        await repository.create_folds(
            plan, folds, dataset_fingerprint=plan.dataset_fingerprint
        )


@pytest.mark.asyncio
async def test_fold_result_link_cannot_be_overwritten(
    db_session: AsyncSession,
) -> None:
    repository = ValidationRepository(db_session)
    plan = make_plan()
    await repository.create_plan(plan)
    records = await repository.create_folds(
        plan, make_folds(), dataset_fingerprint=plan.dataset_fingerprint
    )
    fold_id = records[0].id

    linked = await repository.link_fold_result(
        fold_id,
        run_id="run-1",
        report_id="report-1",
        verification_status="verified",
        execution_status="completed",
    )
    assert linked.run_id == "run-1"
    assert linked.verification_status == "verified"

    with pytest.raises(ValidationFoldConflictError):
        await repository.link_fold_result(
            fold_id,
            run_id="run-2",
            report_id="report-2",
            verification_status="verified",
            execution_status="completed",
        )
