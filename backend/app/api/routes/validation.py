"""Minimal Stage 3I temporal validation API.

Plans are immutable and folds are visible even when they cannot be executed.
No endpoint accepts an authorization record or grants access; the service's
default gate denies every partition unless an externally supplied provider says
otherwise, and this application supplies none.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db_session
from app.models.validation import ValidationFoldRecord
from app.repositories.evaluation import EvaluationReportRepository
from app.repositories.validation import ValidationRepository
from app.schemas.validation import TemporalPartition
from app.schemas.validation_api import (
    ValidationAggregationResponse,
    ValidationFoldDetail,
    ValidationFoldExecuteResponse,
    ValidationFoldListResponse,
    ValidationFoldsPrepareResponse,
    ValidationPlanCreateRequest,
    ValidationPlanDetailResponse,
    ValidationPlanListResponse,
    ValidationPlanSummary,
    ValidationWalkForwardRequest,
)
from app.services.validation.aggregation import aggregate_folds
from app.services.validation.authorization import AuthorizationGate
from app.services.validation.service import ValidationService, fold_role

router = APIRouter(prefix="/api/v1/validation", tags=["validation"])


def _service(session: AsyncSession = Depends(get_db_session)) -> ValidationService:
    return ValidationService(session)


def _repository(session: AsyncSession = Depends(get_db_session)) -> ValidationRepository:
    return ValidationRepository(session)


def _detail(
    fold: ValidationFoldRecord, *, authorization_reference: str | None
) -> ValidationFoldDetail:
    """Expose permission as a checked fact, never as a UI assumption."""
    role = fold_role(
        [item for item in fold.partition.get("partitions", [fold.partition])]
    )
    permitted = AuthorizationGate().authorize(role, authorization_reference).allowed
    detail = ValidationFoldDetail.model_validate(fold, from_attributes=True)
    return detail.model_copy(update={"execution_permitted": permitted})


async def _aggregation_payload(
    session: AsyncSession, plan_id: str
) -> tuple[list[ValidationFoldRecord], dict[str, object]]:
    folds = await ValidationRepository(session).list_folds(plan_id)
    reports: dict[str, dict[str, object]] = {}
    for fold in folds:
        if fold.report_id:
            record = await EvaluationReportRepository(session).get(fold.report_id)
            if record is not None:
                reports[fold.report_id] = record.report
    return folds, aggregate_folds(folds, reports).as_dict()


@router.post("/plans", response_model=ValidationPlanSummary, status_code=201)
async def create_plan(
    request: ValidationPlanCreateRequest,
    service: ValidationService = Depends(_service),
) -> ValidationPlanSummary:
    plan = await service.create_plan(request)
    return ValidationPlanSummary(
        plan_id=plan.plan_id,
        plan_fingerprint=plan.plan_fingerprint,
        schema_version=plan.schema_version,
        authorization_reference=plan.authorization_reference,
        authorization_status=plan.authorization_status,
        execution_state="plan_created",
        created_at=plan.created_at,
    )


@router.get("/plans", response_model=ValidationPlanListResponse)
async def list_plans(
    repository: ValidationRepository = Depends(_repository),
) -> ValidationPlanListResponse:
    records = await repository.list_plans()
    return ValidationPlanListResponse(
        plans=[ValidationPlanSummary.model_validate(item, from_attributes=True) for item in records]
    )


@router.get("/plans/{plan_id}", response_model=ValidationPlanDetailResponse)
async def get_plan(
    plan_id: str,
    session: AsyncSession = Depends(get_db_session),
    repository: ValidationRepository = Depends(_repository),
) -> ValidationPlanDetailResponse:
    record = await repository.get_plan(plan_id)
    if record is None:
        raise HTTPException(status_code=404, detail="validation plan not found")
    partitions = [
        TemporalPartition.model_validate(item)
        for item in record.plan.get("partitions", [])
    ]
    folds, aggregation = await _aggregation_payload(session, plan_id)
    return ValidationPlanDetailResponse(
        plan=ValidationPlanSummary.model_validate(record, from_attributes=True),
        partitions=partitions,
        folds=[
            _detail(
                item,
                authorization_reference=str(record.authorization_reference)
                if record.authorization_reference
                else None,
            )
            for item in folds
        ],
        aggregation=aggregation,
    )


@router.get("/plans/{plan_id}/aggregation", response_model=ValidationAggregationResponse)
async def get_aggregation(
    plan_id: str,
    session: AsyncSession = Depends(get_db_session),
    repository: ValidationRepository = Depends(_repository),
) -> ValidationAggregationResponse:
    if await repository.get_plan(plan_id) is None:
        raise HTTPException(status_code=404, detail="validation plan not found")
    _, aggregation = await _aggregation_payload(session, plan_id)
    return ValidationAggregationResponse(aggregation=aggregation)


@router.post("/plans/{plan_id}/folds", response_model=ValidationFoldsPrepareResponse)
async def prepare_folds(
    plan_id: str,
    request: ValidationWalkForwardRequest,
    service: ValidationService = Depends(_service),
) -> ValidationFoldsPrepareResponse:
    try:
        outcomes = await service.prepare_folds(plan_id, request)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return ValidationFoldsPrepareResponse(
        plan_id=plan_id,
        fold_count=len(outcomes),
        states=[item.state for item in outcomes],
    )


@router.post(
    "/plans/{plan_id}/partitions", response_model=ValidationFoldsPrepareResponse
)
async def prepare_partitions(
    plan_id: str,
    service: ValidationService = Depends(_service),
) -> ValidationFoldsPrepareResponse:
    try:
        outcomes = await service.prepare_plan_partitions(plan_id)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return ValidationFoldsPrepareResponse(
        plan_id=plan_id,
        fold_count=len(outcomes),
        states=[item.state for item in outcomes],
    )


@router.post("/plans/{plan_id}/oos/authorize", response_model=ValidationFoldExecuteResponse)
async def authorize_oos(
    plan_id: str,
    service: ValidationService = Depends(_service),
) -> ValidationFoldExecuteResponse:
    try:
        outcome = await service.authorize_oos(plan_id)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    return ValidationFoldExecuteResponse(**outcome.as_dict())


@router.post("/plans/{plan_id}/oos/verify", response_model=ValidationFoldExecuteResponse)
async def verify_oos(
    plan_id: str,
    service: ValidationService = Depends(_service),
) -> ValidationFoldExecuteResponse:
    try:
        outcome = await service.verify_oos(plan_id)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    return ValidationFoldExecuteResponse(**outcome.as_dict())


@router.get("/plans/{plan_id}/folds", response_model=ValidationFoldListResponse)
async def list_folds(
    plan_id: str,
    repository: ValidationRepository = Depends(_repository),
) -> ValidationFoldListResponse:
    plan = await repository.get_plan(plan_id)
    if plan is None:
        raise HTTPException(status_code=404, detail="validation plan not found")
    reference = plan.authorization_reference if plan.authorization_reference else None
    return ValidationFoldListResponse(
        folds=[
            _detail(item, authorization_reference=reference)
            for item in await repository.list_folds(plan_id)
        ]
    )


@router.post("/folds/{fold_id}/execute", response_model=ValidationFoldExecuteResponse)
async def execute_fold(
    fold_id: str,
    service: ValidationService = Depends(_service),
) -> ValidationFoldExecuteResponse:
    try:
        outcome = await service.execute_fold(fold_id)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    return ValidationFoldExecuteResponse(**outcome.as_dict())
