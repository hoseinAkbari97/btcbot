"""Append-only Stage 3J research hypothesis records.

A hypothesis has one stable id and many immutable versions. Links, assessments
and lifecycle events are append-only facts; no historical definition or evidence
row is overwritten. Lifecycle state alone is mutable on the hypothesis row.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, Index, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


def _new_id() -> str:
    return str(uuid.uuid4())


class HypothesisRecord(Base):
    """Stable hypothesis identity with mutable research lifecycle only."""

    __tablename__ = "hypotheses"
    __table_args__ = (
        UniqueConstraint("hypothesis_id", name="uq_hypotheses_hypothesis_id"),
        Index("ix_hypotheses_created_at", "created_at"),
        Index("ix_hypotheses_status_family", "status", "research_family"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    hypothesis_id: Mapped[str] = mapped_column(String(36), nullable=False)
    current_version: Mapped[int] = mapped_column(nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="draft")
    research_family: Mapped[str] = mapped_column(String(80), nullable=False)
    latest_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class HypothesisVersionRecord(Base):
    """One immutable, fingerprinted hypothesis definition revision."""

    __tablename__ = "hypothesis_versions"
    __table_args__ = (
        UniqueConstraint(
            "hypothesis_id", "version", name="uq_hypothesis_versions_id_version"
        ),
        UniqueConstraint(
            "definition_fingerprint", name="uq_hypothesis_versions_fingerprint"
        ),
        Index("ix_hypothesis_versions_hypothesis", "hypothesis_id", "version"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    hypothesis_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("hypotheses.hypothesis_id", ondelete="CASCADE"),
        nullable=False,
    )
    version: Mapped[int] = mapped_column(nullable=False)
    definition: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    definition_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    previous_fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)
    change_rationale: Mapped[str] = mapped_column(String(2000), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class HypothesisLinkRecord(Base):
    """Immutable link from a hypothesis version to existing evidence artifacts."""

    __tablename__ = "hypothesis_links"
    __table_args__ = (
        UniqueConstraint("id", name="uq_hypothesis_links_id"),
        Index("ix_hypothesis_links_hypothesis_version", "hypothesis_id", "hypothesis_version"),
        Index("ix_hypothesis_links_experiment", "experiment_id"),
        Index("ix_hypothesis_links_run", "run_id"),
        Index("ix_hypothesis_links_report", "report_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    hypothesis_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("hypotheses.hypothesis_id", ondelete="CASCADE"),
        nullable=False,
    )
    hypothesis_version: Mapped[int] = mapped_column(nullable=False)
    definition_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    experiment_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("experiments.id", ondelete="SET NULL"), nullable=True
    )
    validation_plan_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("validation_plans.plan_id", ondelete="SET NULL"),
        nullable=True,
    )
    validation_fold_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("validation_folds.id", ondelete="SET NULL"), nullable=True
    )
    run_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("backtest_runs.id", ondelete="SET NULL"), nullable=True
    )
    report_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("evaluation_reports.id", ondelete="SET NULL"), nullable=True
    )
    configuration_fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)
    dataset_fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)
    verification_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="unavailable"
    )
    execution_status: Mapped[str] = mapped_column(String(32), nullable=False, default="new")
    notes: Mapped[str] = mapped_column(String(2000), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class HypothesisAssessmentRecord(Base):
    """One append-only assessment with exact input and criteria fingerprints."""

    __tablename__ = "hypothesis_assessments"
    __table_args__ = (
        UniqueConstraint("id", name="uq_hypothesis_assessments_id"),
        Index(
            "ix_hypothesis_assessments_hypothesis_version",
            "hypothesis_id",
            "hypothesis_version",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    hypothesis_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("hypotheses.hypothesis_id", ondelete="CASCADE"),
        nullable=False,
    )
    hypothesis_version: Mapped[int] = mapped_column(nullable=False)
    criteria_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    input_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    outcome: Mapped[str] = mapped_column(String(32), nullable=False)
    summary: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    summary_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class HypothesisEventRecord(Base):
    """Append-only lifecycle transition with the evidence used to justify it."""

    __tablename__ = "hypothesis_events"
    __table_args__ = (
        Index("ix_hypothesis_events_hypothesis", "hypothesis_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    hypothesis_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("hypotheses.hypothesis_id", ondelete="CASCADE"),
        nullable=False,
    )
    from_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    to_status: Mapped[str] = mapped_column(String(32), nullable=False)
    reason: Mapped[str] = mapped_column(String(2000), nullable=False)
    assessment_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("hypothesis_assessments.id", ondelete="SET NULL"),
        nullable=True,
    )
    evidence_fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
