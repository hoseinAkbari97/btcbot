"""Explicit schemas for Stage 3J research hypotheses.

A hypothesis is a falsifiable research claim, not a profitability certificate.
Definitions are frozen. Lifecycle, links and assessments are append-only facts
that refer to a frozen hypothesis version.
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

HypothesisStatus = Literal[
    "draft",
    "ready_for_experiment",
    "testing",
    "supported",
    "contradicted",
    "inconclusive",
    "archived",
]
CriterionStatus = Literal["proposed", "approved"]
CriterionDirection = Literal["min", "max", "equal", "required"]
LinkKind = Literal[
    "development_experiment",
    "validation_plan",
    "validation_fold",
    "oos_partition",
    "comparison",
]
AssessmentOutcome = Literal[
    "insufficient_evidence",
    "supporting_evidence",
    "contradictory_evidence",
    "mixed_evidence",
    "inconclusive",
    "not_assessable",
]


class Criterion(BaseModel):
    """One measurable, versioned success or failure criterion."""

    model_config = ConfigDict(frozen=True)

    name: str = Field(..., min_length=1, max_length=80)
    metric_path: str = Field(..., min_length=1, max_length=120)
    direction: CriterionDirection
    threshold: Decimal
    unit: str = Field(default="fraction", min_length=1, max_length=40)
    status: CriterionStatus = "proposed"
    approval_reference: str | None = Field(default=None, max_length=128)
    rationale: str = Field(..., min_length=1, max_length=1000)
    source: str = Field(default="hypothesis", min_length=1, max_length=120)
    decisive: bool = True

    @model_validator(mode="after")
    def check_approval(self) -> Criterion:
        if self.status == "approved" and not self.approval_reference:
            raise ValueError("an approved criterion requires an approval reference")
        return self


class AlternativeExplanation(BaseModel):
    """A competing claim or bias that could mimic the expected effect."""

    model_config = ConfigDict(frozen=True)

    kind: Literal[
        "competing_hypothesis",
        "confounder",
        "look_ahead_bias",
        "survivorship_bias",
        "data_quality",
        "cost_sensitivity",
        "other",
    ]
    description: str = Field(..., min_length=1, max_length=2000)
    distinguishing_experiment: str | None = Field(default=None, max_length=2000)


class SelectionDisclosure(BaseModel):
    """Descriptive multiple-testing facts; not a statistical correction."""

    model_config = ConfigDict(frozen=True)

    variants_tested: int = Field(default=0, ge=0, le=10_000)
    selected_after_inspection: bool = False
    validation_used_for_selection: bool = False
    oos_partition_exposed: bool = False
    note: str = Field(default="", max_length=2000)


class HypothesisDefinition(BaseModel):
    """Immutable definition of a falsifiable market hypothesis."""

    model_config = ConfigDict(frozen=True)

    schema_version: str = "3j.0"
    title: str = Field(..., min_length=5, max_length=200)
    statement: str = Field(..., min_length=20, max_length=4000)
    market: str = Field(..., min_length=1, max_length=80)
    instrument_scope: str = Field(..., min_length=1, max_length=120)
    timeframe: str = Field(..., min_length=1, max_length=20)
    regime_condition: str | None = Field(default=None, max_length=1000)
    expected_behavior: str = Field(..., min_length=10, max_length=2000)
    mechanism: str = Field(..., min_length=10, max_length=2000)
    expected_holding_period: str = Field(..., min_length=1, max_length=120)
    entry_assumptions: str = Field(..., min_length=1, max_length=2000)
    exit_assumptions: str = Field(..., min_length=1, max_length=2000)
    expected_direction: Literal["positive", "negative", "non_directional"]
    expected_performance: str = Field(..., min_length=1, max_length=2000)
    cost_assumptions: str = Field(..., min_length=1, max_length=2000)
    risk_assumptions: str = Field(..., min_length=1, max_length=2000)
    supporting_observations: str = Field(default="", max_length=4000)
    known_counterarguments: str = Field(default="", max_length=4000)
    failure_conditions: str = Field(default="", max_length=4000)
    research_family: str = Field(default="unassigned", min_length=1, max_length=80)
    criteria: tuple[Criterion, ...] = Field(default_factory=tuple)
    alternative_explanations: tuple[AlternativeExplanation, ...] = Field(
        default_factory=tuple
    )
    selection_disclosure: SelectionDisclosure = Field(
        default_factory=SelectionDisclosure
    )
    proposed_validation_plan_id: str | None = Field(default=None, max_length=64)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    @field_validator("created_at")
    @classmethod
    def normalize_created_at(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("hypothesis created_at must be timezone-aware")
        return value.astimezone(UTC)

    @model_validator(mode="after")
    def check_testability(self) -> HypothesisDefinition:
        if not self.criteria:
            raise ValueError("a hypothesis must declare at least one criterion")
        names = [item.name for item in self.criteria]
        if len(set(names)) != len(names):
            raise ValueError("criterion names must be unique")
        return self


class HypothesisVersion(HypothesisDefinition):
    """One immutable, fingerprinted revision of a hypothesis definition."""

    hypothesis_id: str = Field(..., pattern=r"^hy_[0-9a-f]{32}$")
    version: int = Field(..., ge=1, le=10_000)
    definition_fingerprint: str = Field(..., pattern=r"^[0-9a-f]{64}$")
    previous_fingerprint: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    change_rationale: str = Field(..., min_length=1, max_length=2000)


class CriterionEvaluation(BaseModel):
    """Transparent outcome of one criterion; missing metrics stay explicit."""

    model_config = ConfigDict(frozen=True)

    name: str
    metric_path: str
    direction: CriterionDirection
    status: Literal["passed", "failed", "not_evaluable"]
    threshold: Decimal
    observed: Decimal | None = None
    decisive: bool
    explanation: str


class MultipleTestingDiagnostics(BaseModel):
    """Descriptive selection-bias disclosures, never a correction claim."""

    model_config = ConfigDict(frozen=True)

    linked_experiments: int
    distinct_configurations: int
    recorded_variants: int
    family_hypotheses: int
    selected_after_inspection: bool
    validation_used_for_selection: bool
    oos_partition_exposed: bool
    warnings: tuple[str, ...]

    def as_dict(self) -> dict[str, Any]:
        return {
            "linked_experiments": self.linked_experiments,
            "distinct_configurations": self.distinct_configurations,
            "recorded_variants": self.recorded_variants,
            "family_hypotheses": self.family_hypotheses,
            "selected_after_inspection": self.selected_after_inspection,
            "validation_used_for_selection": self.validation_used_for_selection,
            "oos_partition_exposed": self.oos_partition_exposed,
            "warnings": list(self.warnings),
            "interpretation": (
                "descriptive selection-bias disclosure only; no correction or "
                "error-rate guarantee is claimed"
            ),
        }
