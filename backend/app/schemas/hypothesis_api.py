"""API contracts for Stage 3J hypothesis inspection and lifecycle."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.hypothesis import (
    AssessmentOutcome,
    Criterion,
    HypothesisDefinition,
    HypothesisStatus,
    LinkKind,
)


class HypothesisCreateRequest(HypothesisDefinition):
    """Transport request for a draft hypothesis; lifecycle is server-owned."""


class HypothesisRevisionRequest(HypothesisDefinition):
    """A frozen new definition plus the reason it differs from its parent."""

    change_rationale: str = Field(..., min_length=1, max_length=2000)


class HypothesisSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    hypothesis_id: str
    current_version: int
    status: HypothesisStatus
    research_family: str
    latest_fingerprint: str
    created_at: datetime
    updated_at: datetime


class HypothesisVersionDetail(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    version: int
    definition_fingerprint: str
    previous_fingerprint: str | None
    change_rationale: str
    created_at: datetime
    definition: dict[str, Any]


class HypothesisLinkDetail(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    hypothesis_version: int
    definition_fingerprint: str
    kind: LinkKind
    experiment_id: str | None
    validation_plan_id: str | None
    validation_fold_id: str | None
    run_id: str | None
    report_id: str | None
    configuration_fingerprint: str | None
    dataset_fingerprint: str | None
    verification_status: str
    execution_status: str
    notes: str
    created_at: datetime


class HypothesisEventDetail(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    from_status: HypothesisStatus | None
    to_status: HypothesisStatus
    reason: str
    assessment_id: str | None
    evidence_fingerprint: str | None
    created_at: datetime


class HypothesisAssessmentDetail(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    hypothesis_version: int
    criteria_fingerprint: str
    input_fingerprint: str
    outcome: AssessmentOutcome
    summary: dict[str, Any]
    summary_digest: str
    created_at: datetime
    is_stale: bool = False


class MultipleTestingView(BaseModel):
    linked_experiments: int
    distinct_configurations: int
    recorded_variants: int
    family_hypotheses: int
    selected_after_inspection: bool
    validation_used_for_selection: bool
    oos_partition_exposed: bool
    warnings: list[str]
    interpretation: str


class HypothesisDetailResponse(BaseModel):
    summary: HypothesisSummary
    definition: dict[str, Any]
    versions: list[HypothesisVersionDetail]
    links: list[HypothesisLinkDetail]
    events: list[HypothesisEventDetail]
    assessments: list[HypothesisAssessmentDetail]
    multiple_testing: MultipleTestingView
    limitations: tuple[str, ...] = (
        "hypothesis evidence is not proof, profitability, or future performance",
        "integrity verification is not strategy validity",
        "failed, inconclusive and contradictory evidence remain visible",
        "no validation or OOS authorization is granted by this view",
    )


class HypothesisListResponse(BaseModel):
    hypotheses: list[HypothesisSummary]
    limit: int
    has_more: bool


class HypothesisLinkCreateRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    version: int | None = Field(default=None, ge=1, le=10_000)
    kind: LinkKind
    experiment_id: str | None = Field(default=None, max_length=64)
    validation_plan_id: str | None = Field(default=None, max_length=64)
    validation_fold_id: str | None = Field(default=None, max_length=64)
    run_id: str | None = Field(default=None, max_length=64)
    report_id: str | None = Field(default=None, max_length=64)
    configuration_fingerprint: str | None = Field(default=None, max_length=64)
    dataset_fingerprint: str | None = Field(default=None, max_length=64)
    verification_status: str = Field(default="unavailable", max_length=32)
    execution_status: str = Field(default="new", max_length=32)
    notes: str = Field(default="", max_length=2000)

    @model_validator(mode="after")
    def check_targets(self) -> HypothesisLinkCreateRequest:
        targets = (
            self.experiment_id,
            self.validation_plan_id,
            self.validation_fold_id,
            self.run_id,
            self.report_id,
        )
        if not any(targets):
            raise ValueError("a hypothesis link requires at least one artifact id")
        if self.kind == "development_experiment" and not self.experiment_id:
            raise ValueError("a development_experiment link requires experiment_id")
        if self.kind == "validation_plan" and not self.validation_plan_id:
            raise ValueError("a validation_plan link requires validation_plan_id")
        if self.kind == "validation_fold" and not self.validation_fold_id:
            raise ValueError("a validation_fold link requires validation_fold_id")
        return self


class HypothesisAssessmentCreateRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    version: int | None = Field(default=None, ge=1, le=10_000)
    include_proposed: bool = False


class HypothesisTransitionRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    to_status: HypothesisStatus
    reason: str = Field(..., min_length=1, max_length=2000)
    assessment_id: str | None = Field(default=None, max_length=64)


class HypothesisCriteriaView(BaseModel):
    criteria: list[Criterion]
    approved_criteria: list[str]
    proposed_criteria: list[str]


class HypothesisActionResponse(BaseModel):
    hypothesis_id: str
    state: Literal["created", "revised", "linked", "assessed", "transitioned"]
    artifact_id: str
    note: str = ""
