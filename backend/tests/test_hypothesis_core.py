"""Focused Stage 3J schema, lifecycle, criteria and assessment tests.

All inputs are synthetic fixtures labelled as such; no market data is used.
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

import pytest
from hypothesis_helpers import HYPOTHESIS_PAYLOAD, synthetic_report
from pydantic import ValidationError

from app.schemas.hypothesis import Criterion, HypothesisDefinition
from app.services.hypothesis.assessment import AssessmentContext, EvidenceLink, assess_hypothesis
from app.services.hypothesis.bias import BiasInput, assess_selection_bias
from app.services.hypothesis.criteria import criterion_from_reference, references_for_metric
from app.services.hypothesis.identity import (
    build_initial_version,
    hypothesis_fingerprint,
    hypothesis_id_from_fingerprint,
)
from app.services.hypothesis.lifecycle import (
    available_transitions,
    validate_transition,
)


def _definition(**changes: object) -> HypothesisDefinition:
    return HypothesisDefinition.model_validate({**HYPOTHESIS_PAYLOAD, **changes})


def test_definition_identity_is_stable_and_frozen() -> None:
    first = _definition()
    later = _definition(created_at=datetime(2030, 1, 1, tzinfo=UTC).isoformat())
    changed = _definition(statement=HYPOTHESIS_PAYLOAD["statement"] + " Changed.")

    assert hypothesis_fingerprint(first) == hypothesis_fingerprint(later)
    assert hypothesis_fingerprint(first) != hypothesis_fingerprint(changed)
    assert hypothesis_id_from_fingerprint(hypothesis_fingerprint(first)) == (
        hypothesis_id_from_fingerprint(hypothesis_fingerprint(later))
    )
    with pytest.raises((ValidationError, TypeError)):
        first.title = "mutated"  # type: ignore[misc]

    version = build_initial_version(first)
    assert version.version == 1
    assert version.previous_fingerprint is None
    assert version.definition_fingerprint == hypothesis_fingerprint(first)


def test_definition_requires_testable_criteria_and_approval_reference() -> None:
    with pytest.raises(ValidationError):
        _definition(criteria=[])
    with pytest.raises(ValidationError):
        Criterion(
            name="bad",
            metric_path="trades.expectancy",
            direction="min",
            threshold=Decimal("0.1"),
            rationale="synthetic",
            status="approved",
            approval_reference=None,
        )


def test_lifecycle_never_certifies_profitability() -> None:
    assert available_transitions("archived") == ()
    assert validate_transition("draft", "ready_for_experiment") == ()
    assert validate_transition("ready_for_experiment", "testing") == ()
    assert validate_transition(
        "testing",
        "supported",
        assessment_outcome="supporting_evidence",
        has_verified_evidence=False,
    )
    assert not validate_transition(
        "testing",
        "supported",
        assessment_outcome="supporting_evidence",
        has_verified_evidence=True,
    )
    assert validate_transition(
        "testing",
        "contradicted",
        assessment_outcome="supporting_evidence",
        has_verified_evidence=True,
    )
    assert not validate_transition(
        "testing",
        "inconclusive",
        assessment_outcome="insufficient_evidence",
    )
    assert validate_transition("draft", "supported", assessment_outcome="supporting_evidence")


def test_threshold_catalog_preserves_provenance_and_proposed_status() -> None:
    opportunity = references_for_metric("sample.opportunities")[0]
    assert opportunity.status == "project_choice"
    assert "do not inherit" in opportunity.note
    referenced = criterion_from_reference("opportunity_floor", rationale="synthetic")
    assert referenced.status == "proposed"
    assert referenced.approval_reference is None
    with pytest.raises(ValueError):
        criterion_from_reference(
            "cost_r_gate",
            rationale="synthetic",
            status="approved",
            approval_reference=None,
        )


def _verified_link(*, expectancy: float = 0.12) -> EvidenceLink:
    return EvidenceLink(
        artifact_id="synthetic-link",
        kind="development_experiment",
        verification_status="verified",
        execution_status="completed",
        report=synthetic_report(expectancy=expectancy),
        reconciliation_status="passed",
        evidence_level="descriptive",
    )


def test_assessment_is_transparent_and_conservative() -> None:
    definition = _definition(
        criteria=[HYPOTHESIS_PAYLOAD["criteria"][0]],
    )
    supported = assess_hypothesis(
        AssessmentContext(definition=definition, links=[_verified_link()])
    )
    assert supported.outcome == "supporting_evidence"
    assert supported.summary["criteria"][0]["status"] == "passed"
    assert supported.summary["failed_criteria"] == 0
    assert "profitability" in supported.summary["withheld_claims"]
    assert "score" not in supported.summary

    unverified = EvidenceLink(
        artifact_id="synthetic-unverified",
        kind="development_experiment",
        verification_status="partial",
        execution_status="completed",
        report=synthetic_report(),
        reconciliation_status="passed",
    )
    result = assess_hypothesis(
        AssessmentContext(definition=definition, links=[unverified])
    )
    assert result.outcome == "insufficient_evidence"
    assert any("no fully verified" in reason for reason in result.summary["reasons"])

    missing = assess_hypothesis(
        AssessmentContext(
            definition=_definition(
                criteria=[
                    {
                        **HYPOTHESIS_PAYLOAD["criteria"][0],
                        "metric_path": "sample.opportunities",
                    }
                ]
            ),
            links=[_verified_link()],
        )
    )
    assert missing.outcome == "insufficient_evidence"
    assert missing.summary["criteria"][0]["status"] == "not_evaluable"


def test_unverified_metrics_cannot_support_a_criterion() -> None:
    definition = _definition(criteria=[HYPOTHESIS_PAYLOAD["criteria"][0]])
    verified_without_metric = EvidenceLink(
        artifact_id="synthetic-verified-no-metric",
        kind="development_experiment",
        verification_status="verified",
        execution_status="completed",
        report={},
        reconciliation_status="passed",
    )
    unverified_with_metric = EvidenceLink(
        artifact_id="synthetic-unverified-with-metric",
        kind="development_experiment",
        verification_status="partial",
        execution_status="completed",
        report=synthetic_report(expectancy=0.90),
    )
    result = assess_hypothesis(
        AssessmentContext(
            definition=definition,
            links=[verified_without_metric, unverified_with_metric],
        )
    )
    assert result.outcome == "insufficient_evidence"
    assert result.summary["criteria"][0]["status"] == "not_evaluable"
    assert any("fully verified" in item for item in result.summary["limitations"])


def test_failed_and_contradictory_links_remain_visible() -> None:
    definition = _definition(criteria=[HYPOTHESIS_PAYLOAD["criteria"][0]])
    failed = EvidenceLink(
        artifact_id="synthetic-failed",
        kind="development_experiment",
        verification_status="verified",
        execution_status="failed",
        report=synthetic_report(expectancy=0.12),
        reconciliation_status="passed",
    )
    result = assess_hypothesis(AssessmentContext(definition=definition, links=[failed]))
    assert result.summary["failed_links"] == ["synthetic-failed"]

    corrupted = EvidenceLink(
        artifact_id="synthetic-corrupted",
        kind="development_experiment",
        verification_status="corrupted",
        execution_status="completed",
        report=synthetic_report(),
    )
    contradiction = assess_hypothesis(
        AssessmentContext(definition=definition, links=[corrupted])
    )
    assert contradiction.outcome == "contradictory_evidence"
    assert contradiction.summary["hard_contradictions"] == ["synthetic-corrupted"]


def test_selection_bias_is_disclosed_without_a_correction_claim() -> None:
    definition = _definition()
    diagnostics = assess_selection_bias(
        BiasInput(
            linked_experiments=6,
            distinct_configurations=2,
            recorded_variants=4,
            family_hypotheses=3,
            selection=definition.selection_disclosure.model_copy(
                update={"selected_after_inspection": True}
            ),
        )
    )
    assert diagnostics.linked_experiments == 6
    assert diagnostics.selected_after_inspection is True
    assert any("selected" in warning.lower() for warning in diagnostics.warnings)
    assert "no correction" in diagnostics.as_dict()["interpretation"]
