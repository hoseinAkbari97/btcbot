"""Immutable temporal validation plans and per-fold execution records.

The plan design payload is written once and never updated. Lifecycle state lives
in separate scalar columns so that recording execution progress cannot alter the
frozen research design. Fold rows link a specific partition to a run, report and
Stage 3H verification status; failed or unavailable folds remain visible.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, Index, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

NEW = "new"


def _new_id() -> str:
    return str(uuid.uuid4())


class ValidationPlanRecord(Base):
    """One immutable validation-plan design plus explicit lifecycle state."""

    __tablename__ = "validation_plans"
    __table_args__ = (
        UniqueConstraint("plan_id", name="uq_validation_plans_plan_id"),
        Index("ix_validation_plans_created_at", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    plan_id: Mapped[str] = mapped_column(String(36), nullable=False)
    schema_version: Mapped[str] = mapped_column(String(16), nullable=False)
    plan_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    plan: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    authorization_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    authorization_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="unavailable"
    )
    execution_state: Mapped[str] = mapped_column(
        String(48), nullable=False, default="plan_created"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class ValidationFoldRecord(Base):
    """One auditable fold with an exact partition and optional run linkage."""

    __tablename__ = "validation_folds"
    __table_args__ = (
        UniqueConstraint("plan_id", "fold_index", name="uq_validation_folds_plan_fold"),
        Index("ix_validation_folds_run_id", "run_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    plan_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("validation_plans.plan_id", ondelete="CASCADE"),
        nullable=False,
    )
    plan_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    fold_index: Mapped[int] = mapped_column(nullable=False)
    partition: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    excluded: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False)
    warnings: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    dataset_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    configuration_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    strategy_name: Mapped[str] = mapped_column(String(80), nullable=False)
    strategy_version: Mapped[str] = mapped_column(String(80), nullable=False)
    run_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("backtest_runs.id", ondelete="SET NULL"), nullable=True
    )
    report_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("evaluation_reports.id", ondelete="SET NULL"), nullable=True
    )
    verification_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="unavailable"
    )
    execution_status: Mapped[str] = mapped_column(String(32), nullable=False, default=NEW)
    failure_reason: Mapped[str | None] = mapped_column(String(512), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
