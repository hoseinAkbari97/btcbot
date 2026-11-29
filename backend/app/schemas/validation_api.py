"""Explicit API responses for Stage 3I temporal validation."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict

from app.schemas.validation import (
    PlanAuthorizationStatus,
    PlanExecutionState,
    TemporalPartition,
    ValidationPlanDefinition,
    WalkForwardConfig,
)


class ValidationPlanCreateRequest(ValidationPlanDefinition):
    """A frozen plan definition; lifecycle state is assigned by the server."""


class ValidationPlanSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    plan_id: str
    plan_fingerprint: str
    schema_version: str
    authorization_reference: str | None
    authorization_status: PlanAuthorizationStatus
    execution_state: PlanExecutionState
    created_at: datetime


class ValidationFoldDetail(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    fold_index: int
    partition: dict[str, Any]
    excluded: list[dict[str, Any]]
    warnings: list[str]
    dataset_fingerprint: str
    configuration_fingerprint: str
    strategy_name: str
    strategy_version: str
    run_id: str | None
    report_id: str | None
    verification_status: str
    execution_status: str
    failure_reason: str | None
    execution_permitted: bool = False


class ValidationPlanListResponse(BaseModel):
    plans: list[ValidationPlanSummary]


class ValidationPlanDetailResponse(BaseModel):
    plan: ValidationPlanSummary
    partitions: list[TemporalPartition]
    folds: list[ValidationFoldDetail]
    aggregation: dict[str, Any]
    limitations: tuple[str, ...] = (
        "no validation or out-of-sample execution is authorized by default",
        "integrity verification is not strategy validity, profitability, or future evidence",
    )


class ValidationFoldsPrepareResponse(BaseModel):
    plan_id: str
    fold_count: int
    states: list[str]
    authorization_note: str = (
        "folds without an explicit active authorization were created but not executed"
    )


class ValidationFoldExecuteResponse(BaseModel):
    fold_index: int
    state: str
    run_id: str | None
    report_id: str | None
    verification_status: str
    reason: str | None
    warnings: list[str]
    note: str = "no out-of-sample execution is possible without explicit authorization"


class ValidationFoldListResponse(BaseModel):
    folds: list[ValidationFoldDetail]


class ValidationAggregationResponse(BaseModel):
    aggregation: dict[str, Any]


class ValidationWalkForwardRequest(WalkForwardConfig):
    """Frozen fold geometry; no strategy optimization is performed."""
