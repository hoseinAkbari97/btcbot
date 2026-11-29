"""Persistence for immutable validation plans and their fold records.

Plan and fold design rows are append-only. Only the scalar lifecycle and
verification columns may change, through explicit methods that never touch the
frozen plan JSON. A mismatched fingerprint is refused before any write.
"""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.validation import ValidationFoldRecord, ValidationPlanRecord
from app.schemas.validation import (
    PlanAuthorizationStatus,
    PlanExecutionState,
    ValidationPlan,
    WalkForwardFold,
)
from app.services.validation.plans import plan_payload, verify_plan_payload


class ValidationPlanConflictError(ValueError):
    """A plan with this identity already exists."""


class ValidationPlanIntegrityError(ValueError):
    """A stored plan payload and its fingerprint disagree."""


class ValidationFoldConflictError(ValueError):
    """A fold already exists for this plan and index."""


class ValidationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_plan(self, plan_id: str) -> ValidationPlanRecord | None:
        record = await self.session.scalar(
            select(ValidationPlanRecord).where(ValidationPlanRecord.plan_id == plan_id)
        )
        return record if isinstance(record, ValidationPlanRecord) else None

    async def list_plans(self, *, limit: int = 100) -> list[ValidationPlanRecord]:
        result = await self.session.scalars(
            select(ValidationPlanRecord)
            .order_by(ValidationPlanRecord.created_at.desc())
            .limit(max(1, min(limit, 200)))
        )
        return list(result)

    async def create_plan(self, plan: ValidationPlan) -> ValidationPlanRecord:
        """Write a plan whose stored design re-hashes to its recorded identity."""
        payload = plan_payload(plan)
        if not verify_plan_payload(payload, plan.plan_fingerprint):
            raise ValidationPlanIntegrityError("plan payload does not match its fingerprint")
        if await self.get_plan(plan.plan_id) is not None:
            raise ValidationPlanConflictError(f"plan {plan.plan_id!r} already exists")

        record = ValidationPlanRecord(
            plan_id=plan.plan_id,
            schema_version=plan.schema_version,
            plan_fingerprint=plan.plan_fingerprint,
            plan=payload,
            authorization_reference=plan.authorization_reference,
            authorization_status=plan.authorization_status,
            execution_state="plan_created",
        )
        try:
            async with self.session.begin_nested():
                self.session.add(record)
        except IntegrityError as error:
            raise ValidationPlanConflictError(
                f"plan {plan.plan_id!r} already exists"
            ) from error
        return record

    async def set_lifecycle(
        self,
        plan_id: str,
        *,
        authorization_status: PlanAuthorizationStatus,
        execution_state: PlanExecutionState,
    ) -> ValidationPlanRecord:
        """Change only explicit lifecycle state, never the frozen design."""
        record = await self.get_plan(plan_id)
        if record is None:
            raise ValidationPlanConflictError(f"plan {plan_id!r} does not exist")
        record.authorization_status = authorization_status
        record.execution_state = execution_state
        return record

    async def create_folds(
        self,
        plan: ValidationPlan,
        folds: Sequence[WalkForwardFold],
        *,
        dataset_fingerprint: str,
    ) -> list[ValidationFoldRecord]:
        """Persist ordered folds with no run or report linkage yet."""
        if await self.get_plan(plan.plan_id) is None:
            raise ValidationPlanConflictError(f"plan {plan.plan_id!r} does not exist")
        records: list[ValidationFoldRecord] = []
        for fold in folds:
            record = ValidationFoldRecord(
                plan_id=plan.plan_id,
                plan_fingerprint=plan.plan_fingerprint,
                fold_index=fold.fold_index,
                partition={
                    "partitions": [
                        item.model_dump(mode="json") for item in fold.partitions
                    ]
                },
                excluded=[item.model_dump(mode="json") for item in fold.excluded],
                warnings=list(fold.warnings),
                dataset_fingerprint=dataset_fingerprint,
                configuration_fingerprint=plan.configuration_fingerprint,
                strategy_name=plan.strategy_name,
                strategy_version=plan.strategy_version,
            )
            records.append(record)

        try:
            async with self.session.begin_nested():
                self.session.add_all(records)
        except IntegrityError as error:
            raise ValidationFoldConflictError(
                f"folds already exist for plan {plan.plan_id!r}"
            ) from error
        return records

    async def list_folds(self, plan_id: str) -> list[ValidationFoldRecord]:
        result = await self.session.scalars(
            select(ValidationFoldRecord)
            .where(ValidationFoldRecord.plan_id == plan_id)
            .order_by(ValidationFoldRecord.fold_index)
        )
        return list(result)

    async def link_fold_result(
        self,
        fold_id: str,
        *,
        run_id: str | None,
        report_id: str | None,
        verification_status: str,
        execution_status: str,
        failure_reason: str | None = None,
    ) -> ValidationFoldRecord:
        """Record a run/report link or an explicit failure; never overwrite a link."""
        record = await self.session.get(ValidationFoldRecord, fold_id)
        if record is None:
            raise ValidationFoldConflictError(f"fold {fold_id!r} does not exist")
        if record.run_id is not None and run_id is not None and record.run_id != run_id:
            raise ValidationFoldConflictError(f"fold {fold_id!r} already has a run link")
        record.run_id = run_id
        record.report_id = report_id
        record.verification_status = verification_status
        record.execution_status = execution_status
        record.failure_reason = failure_reason
        return record
