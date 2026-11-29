"""Add append-only Stage 3J hypothesis versions, links and assessments.

Revision ID: 20261129_0010
Revises: 20261129_0009
Create Date: 2026-11-29

Hypothesis definitions are immutable once stored. Only the parent hypothesis
lifecycle columns change; links, assessments and events are never overwritten.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261129_0010"
down_revision: str | None = "20261129_0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "hypotheses",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("hypothesis_id", sa.String(36), nullable=False),
        sa.Column("current_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "status", sa.String(32), nullable=False, server_default="draft"
        ),
        sa.Column("research_family", sa.String(80), nullable=False),
        sa.Column("latest_fingerprint", sa.String(64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.UniqueConstraint("hypothesis_id", name="uq_hypotheses_hypothesis_id"),
    )
    op.create_index("ix_hypotheses_created_at", "hypotheses", ["created_at"])
    op.create_index(
        "ix_hypotheses_status_family", "hypotheses", ["status", "research_family"]
    )

    op.create_table(
        "hypothesis_versions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "hypothesis_id",
            sa.String(36),
            sa.ForeignKey("hypotheses.hypothesis_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("definition", sa.JSON(), nullable=False),
        sa.Column("definition_fingerprint", sa.String(64), nullable=False),
        sa.Column("previous_fingerprint", sa.String(64), nullable=True),
        sa.Column("change_rationale", sa.String(2000), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.UniqueConstraint(
            "hypothesis_id", "version", name="uq_hypothesis_versions_id_version"
        ),
        sa.UniqueConstraint(
            "definition_fingerprint", name="uq_hypothesis_versions_fingerprint"
        ),
    )
    op.create_index(
        "ix_hypothesis_versions_hypothesis",
        "hypothesis_versions",
        ["hypothesis_id", "version"],
    )

    op.create_table(
        "hypothesis_links",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "hypothesis_id",
            sa.String(36),
            sa.ForeignKey("hypotheses.hypothesis_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("hypothesis_version", sa.Integer(), nullable=False),
        sa.Column("definition_fingerprint", sa.String(64), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column(
            "experiment_id",
            sa.String(36),
            sa.ForeignKey("experiments.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "validation_plan_id",
            sa.String(36),
            sa.ForeignKey("validation_plans.plan_id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "validation_fold_id",
            sa.String(36),
            sa.ForeignKey("validation_folds.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "run_id",
            sa.String(36),
            sa.ForeignKey("backtest_runs.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "report_id",
            sa.String(36),
            sa.ForeignKey("evaluation_reports.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("configuration_fingerprint", sa.String(64), nullable=True),
        sa.Column("dataset_fingerprint", sa.String(64), nullable=True),
        sa.Column(
            "verification_status",
            sa.String(32),
            nullable=False,
            server_default="unavailable",
        ),
        sa.Column(
            "execution_status", sa.String(32), nullable=False, server_default="new"
        ),
        sa.Column("notes", sa.String(2000), nullable=False, server_default=""),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.UniqueConstraint("id", name="uq_hypothesis_links_id"),
    )
    op.create_index(
        "ix_hypothesis_links_hypothesis_version",
        "hypothesis_links",
        ["hypothesis_id", "hypothesis_version"],
    )
    op.create_index("ix_hypothesis_links_experiment", "hypothesis_links", ["experiment_id"])
    op.create_index("ix_hypothesis_links_run", "hypothesis_links", ["run_id"])
    op.create_index("ix_hypothesis_links_report", "hypothesis_links", ["report_id"])

    op.create_table(
        "hypothesis_assessments",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "hypothesis_id",
            sa.String(36),
            sa.ForeignKey("hypotheses.hypothesis_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("hypothesis_version", sa.Integer(), nullable=False),
        sa.Column("criteria_fingerprint", sa.String(64), nullable=False),
        sa.Column("input_fingerprint", sa.String(64), nullable=False),
        sa.Column("outcome", sa.String(32), nullable=False),
        sa.Column("summary", sa.JSON(), nullable=False),
        sa.Column("summary_digest", sa.String(64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.UniqueConstraint("id", name="uq_hypothesis_assessments_id"),
    )
    op.create_index(
        "ix_hypothesis_assessments_hypothesis_version",
        "hypothesis_assessments",
        ["hypothesis_id", "hypothesis_version"],
    )

    op.create_table(
        "hypothesis_events",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "hypothesis_id",
            sa.String(36),
            sa.ForeignKey("hypotheses.hypothesis_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("from_status", sa.String(32), nullable=True),
        sa.Column("to_status", sa.String(32), nullable=False),
        sa.Column("reason", sa.String(2000), nullable=False),
        sa.Column(
            "assessment_id",
            sa.String(36),
            sa.ForeignKey("hypothesis_assessments.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("evidence_fingerprint", sa.String(64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_hypothesis_events_hypothesis",
        "hypothesis_events",
        ["hypothesis_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_hypothesis_events_hypothesis", table_name="hypothesis_events")
    op.drop_table("hypothesis_events")
    op.drop_index(
        "ix_hypothesis_assessments_hypothesis_version",
        table_name="hypothesis_assessments",
    )
    op.drop_table("hypothesis_assessments")
    op.drop_index("ix_hypothesis_links_report", table_name="hypothesis_links")
    op.drop_index("ix_hypothesis_links_run", table_name="hypothesis_links")
    op.drop_index("ix_hypothesis_links_experiment", table_name="hypothesis_links")
    op.drop_index(
        "ix_hypothesis_links_hypothesis_version", table_name="hypothesis_links"
    )
    op.drop_table("hypothesis_links")
    op.drop_index(
        "ix_hypothesis_versions_hypothesis", table_name="hypothesis_versions"
    )
    op.drop_table("hypothesis_versions")
    op.drop_index("ix_hypotheses_status_family", table_name="hypotheses")
    op.drop_index("ix_hypotheses_created_at", table_name="hypotheses")
    op.drop_table("hypotheses")
