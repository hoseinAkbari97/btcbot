"""Explicit research-status transitions; statuses are not profit certificates."""

from __future__ import annotations

from app.schemas.hypothesis import AssessmentOutcome, HypothesisStatus

_ALLOWED: dict[HypothesisStatus, tuple[HypothesisStatus, ...]] = {
    "draft": ("ready_for_experiment", "archived"),
    "ready_for_experiment": ("testing", "draft", "archived"),
    "testing": ("supported", "contradicted", "inconclusive", "archived"),
    "supported": ("archived",),
    "contradicted": ("archived",),
    "inconclusive": ("ready_for_experiment", "archived"),
    "archived": (),
}

_SUPPORT_OUTCOMES = frozenset({"supporting_evidence"})
_CONTRADICT_OUTCOMES = frozenset({"contradictory_evidence"})
_INCONCLUSIVE_OUTCOMES = frozenset(
    {"insufficient_evidence", "mixed_evidence", "inconclusive", "not_assessable"}
)


def available_transitions(status: HypothesisStatus) -> tuple[HypothesisStatus, ...]:
    return _ALLOWED[status]


def requires_assessment(to_status: HypothesisStatus) -> bool:
    return to_status in {"supported", "contradicted", "inconclusive"}


def validate_transition(
    from_status: HypothesisStatus,
    to_status: HypothesisStatus,
    *,
    assessment_outcome: AssessmentOutcome | None = None,
    has_verified_evidence: bool = False,
) -> tuple[str, ...]:
    """Return all reasons a transition is not permitted."""
    issues: list[str] = []
    if to_status not in _ALLOWED[from_status]:
        issues.append(
            f"transition {from_status!r} -> {to_status!r} is not permitted"
        )
    if to_status == "supported":
        if assessment_outcome not in _SUPPORT_OUTCOMES:
            issues.append("supported requires a supporting evidence assessment")
        if not has_verified_evidence:
            issues.append("supported requires at least one verified evidence link")
    if to_status == "contradicted" and assessment_outcome not in _CONTRADICT_OUTCOMES:
        issues.append("contradicted requires a contradictory evidence assessment")
    if to_status == "inconclusive" and assessment_outcome not in _INCONCLUSIVE_OUTCOMES:
        issues.append("inconclusive requires an inconclusive evidence assessment")
    return tuple(issues)
