"""Transparent hypothesis assessment over existing evidence artifacts.

This service performs no backtest, evaluation, verification, or statistical
correction. It reads recorded facts and states exactly which criteria passed,
failed, or could not be evaluated.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from app.schemas.hypothesis import (
    AssessmentOutcome,
    CriterionEvaluation,
    HypothesisDefinition,
    LinkKind,
)
from app.services.provenance.canonical import canonical_digest

from .identity import criteria_fingerprint, hypothesis_fingerprint

_REPORT_PATHS: dict[str, tuple[str, ...]] = {
    "trades.expectancy": ("trades", "expectancy"),
    "trades.count": ("trades", "trades"),
    "trades.profit_factor": ("trades", "profit_factor"),
    "performance.net_return_on_capital": ("performance", "net_return_on_capital"),
    "performance.max_drawdown": ("performance", "max_drawdown"),
    "sensitivity.break_even_multiplier": ("sensitivity", "break_even_multiplier"),
    "sensitivity.cost_r": ("sensitivity", "cost_r"),
    "tail_risk.cvar_r": ("tail_risk", "cvar_r"),
    "tail_risk.worst_trade_r": ("tail_risk", "worst_trade_r"),
    "evidence.level": ("evidence", "level"),
}

#: Owner risk limits are positive magnitudes; reports store losses as negatives.
_ABS_PATHS = frozenset(
    {
        "performance.max_drawdown",
        "tail_risk.cvar_r",
        "tail_risk.worst_trade_r",
    }
)

_WITHHELD_CLAIMS: tuple[str, ...] = (
    "profitability",
    "robustness",
    "future performance",
    "validation or OOS success",
    "strategy validity from integrity verification alone",
)


@dataclass(frozen=True)
class EvidenceLink:
    """One recorded artifact link and the facts already verified elsewhere."""

    artifact_id: str
    kind: LinkKind
    verification_status: str
    execution_status: str
    report: Mapping[str, object] | None = None
    configuration_fingerprint: str | None = None
    reconciliation_status: str | None = None
    evidence_level: str | None = None
    authorization_state: str = "unavailable"
    metrics: Mapping[str, object] | None = None

    def __post_init__(self) -> None:
        if self.metrics is None:
            object.__setattr__(self, "metrics", {})


@dataclass(frozen=True)
class AssessmentContext:
    definition: HypothesisDefinition
    links: Sequence[EvidenceLink]
    family_hypotheses: int = 1
    include_proposed: bool = False


@dataclass(frozen=True)
class AssessmentResult:
    outcome: AssessmentOutcome
    summary: dict[str, Any]
    input_fingerprint: str
    criteria_fingerprint: str


def _as_decimal(value: object) -> Decimal | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, Decimal):
        return value
    if isinstance(value, int | float):
        try:
            return Decimal(str(value))
        except InvalidOperation:
            return None
    if isinstance(value, str):
        try:
            return Decimal(value)
        except InvalidOperation:
            return None
    return None


def _nested(payload: Mapping[str, object], path: tuple[str, ...]) -> object | None:
    current: object = payload
    for part in path:
        if not isinstance(current, Mapping) or part not in current:
            return None
        current = current[part]
    return current


def _observed(link: EvidenceLink, metric_path: str) -> Decimal | None:
    metrics = link.metrics if isinstance(link.metrics, Mapping) else {}
    if metric_path in metrics:
        return _as_decimal(metrics[metric_path])
    if link.report is not None and metric_path in _REPORT_PATHS:
        value = _as_decimal(_nested(link.report, _REPORT_PATHS[metric_path]))
        return abs(value) if value is not None and metric_path in _ABS_PATHS else value
    return None


def _choose(values: Sequence[Decimal], direction: str) -> Decimal | None:
    if not values:
        return None
    return min(values) if direction != "max" else max(values)


def _passes(observed: Decimal | None, threshold: Decimal, direction: str) -> bool:
    if observed is None:
        return False
    if direction == "min":
        return observed >= threshold
    if direction == "max":
        return observed <= threshold
    if direction == "required":
        return observed == Decimal(1)
    return abs(observed - threshold) <= Decimal("0.0000000001")


def _evaluate_criteria(context: AssessmentContext) -> list[CriterionEvaluation]:
    results: list[CriterionEvaluation] = []
    for criterion in context.definition.criteria:
        if criterion.status == "proposed" and not context.include_proposed:
            results.append(
                CriterionEvaluation(
                    name=criterion.name,
                    metric_path=criterion.metric_path,
                    direction=criterion.direction,
                    status="not_evaluable",
                    threshold=criterion.threshold,
                    observed=None,
                    decisive=False,
                    explanation="proposed criterion is descriptive until approved",
                )
            )
            continue
        # Only fully verified links may supply values for an approved criterion.
        # Other links remain visible in the summary but cannot support a claim.
        values = [
            value
            for link in context.links
            if link.verification_status == "verified"
            and (value := _observed(link, criterion.metric_path)) is not None
        ]
        observed = _choose(values, criterion.direction)
        status = "not_evaluable"
        explanation = f"no recorded value for {criterion.metric_path!r}"
        if observed is not None:
            passed = _passes(observed, criterion.threshold, criterion.direction)
            status = "passed" if passed else "failed"
            explanation = (
                f"observed {observed} {criterion.unit} "
                f"{'meets' if passed else 'does not meet'} "
                f"{criterion.direction} {criterion.threshold} {criterion.unit}"
            )
        results.append(
            CriterionEvaluation(
                name=criterion.name,
                metric_path=criterion.metric_path,
                direction=criterion.direction,
                status=status,
                threshold=criterion.threshold,
                observed=observed,
                decisive=criterion.status == "approved" and criterion.decisive,
                explanation=explanation,
            )
        )
    return results


def _input_fingerprint(context: AssessmentContext, criteria_digest: str) -> str:
    definition_digest = hypothesis_fingerprint(context.definition)
    links = [
        {
            "artifact_id": link.artifact_id,
            "kind": link.kind,
            "verification_status": link.verification_status,
            "execution_status": link.execution_status,
            "reconciliation_status": link.reconciliation_status,
            "evidence_level": link.evidence_level,
            "authorization_state": link.authorization_state,
            "configuration_fingerprint": link.configuration_fingerprint,
            "report_digest": (
                link.report.get("digest")
                if isinstance(link.report, Mapping)
                else None
            ),
            "metrics": dict(sorted(link.metrics.items())) if link.metrics else {},
        }
        for link in context.links
    ]
    return canonical_digest(
        {
            "definition_fingerprint": definition_digest,
            "criteria_fingerprint": criteria_digest,
            "include_proposed": context.include_proposed,
            "family_hypotheses": context.family_hypotheses,
            "links": links,
        }
    )


def assess_hypothesis(context: AssessmentContext) -> AssessmentResult:
    """Produce a conservative, explainable hypothesis-level evidence summary."""
    criteria_digest = criteria_fingerprint(context.definition.criteria)
    evaluations = _evaluate_criteria(context)
    decisive = [item for item in evaluations if item.decisive]
    failed = [item for item in decisive if item.status == "failed"]
    not_evaluable = [item for item in decisive if item.status == "not_evaluable"]
    hard_contradictions = [
        link.artifact_id
        for link in context.links
        if link.verification_status in {"changed", "corrupted", "failed"}
        or link.reconciliation_status == "failed"
        or link.authorization_state in {"unauthorized_oos", "revoked", "invalid"}
    ]
    verified = [
        link for link in context.links if link.verification_status == "verified"
    ]
    failed_links = [
        link for link in context.links if link.execution_status == "failed"
    ]
    sample_failures = [
        item for item in failed if item.metric_path.startswith("sample")
    ]
    cost_failures = [
        item for item in failed if "cost" in item.metric_path
    ]

    reasons: list[str] = []
    if not decisive:
        reasons.append("no approved decisive criteria are available")
    if hard_contradictions:
        reasons.append(
            "one or more links have failed verification, failed reconciliation, "
            "or an unauthorized OOS state"
        )
    if not_evaluable:
        reasons.append(
            "one or more approved decisive criteria could not be evaluated"
        )
    if not verified:
        reasons.append("no fully verified evidence link is available")
    if sample_failures:
        reasons.append("approved sample-size criterion failed")
    if cost_failures:
        reasons.append("approved cost-feasibility criterion failed")

    if hard_contradictions or cost_failures or (
        failed and not sample_failures and len(failed) > 1
    ):
        outcome: AssessmentOutcome = "contradictory_evidence"
    elif not decisive or not context.links or not verified:
        outcome = "insufficient_evidence"
    elif sample_failures or not_evaluable:
        outcome = "insufficient_evidence"
    elif failed:
        outcome = "mixed_evidence"
    elif all(item.status == "passed" for item in decisive):
        outcome = "supporting_evidence"
    else:
        outcome = "inconclusive"

    if not reasons:
        reasons.append("all approved decisive criteria passed on verified evidence")

    link_rows = [
        {
            "artifact_id": link.artifact_id,
            "kind": link.kind,
            "verification_status": link.verification_status,
            "execution_status": link.execution_status,
            "reconciliation_status": link.reconciliation_status,
            "evidence_level": link.evidence_level,
            "authorization_state": link.authorization_state,
        }
        for link in context.links
    ]
    summary: dict[str, Any] = {
        "outcome": outcome,
        "reasons": reasons,
        "criteria": [item.model_dump(mode="json") for item in evaluations],
        "approved_decisive_criteria": len(decisive),
        "passed_criteria": sum(1 for item in decisive if item.status == "passed"),
        "failed_criteria": len(failed),
        "not_evaluable_criteria": len(not_evaluable),
        "verified_links": len(verified),
        "failed_links": [link.artifact_id for link in failed_links],
        "hard_contradictions": hard_contradictions,
        "links": link_rows,
        "link_counts": {
            "development": sum(
                1 for link in context.links if link.kind == "development_experiment"
            ),
            "validation": sum(
                1
                for link in context.links
                if link.kind in {"validation_plan", "validation_fold"}
            ),
            "oos": sum(
                1 for link in context.links if link.kind == "oos_partition"
            ),
        },
        "evidence_levels": sorted(
            {link.evidence_level for link in context.links if link.evidence_level}
        ),
        "reconciliation_statuses": sorted(
            {
                link.reconciliation_status
                for link in context.links
                if link.reconciliation_status
            }
        ),
        "withheld_claims": list(_WITHHELD_CLAIMS),
        "limitations": (
            "a positive backtest is not supporting evidence without approved "
            "criteria, verification and reconciliation",
            "missing metrics are not zero and are never favorable",
            "only fully verified links supply criterion values; other links "
            "stay visible but cannot support a claim",
            "failed experiments remain visible as evidence",
            "development results are never labelled OOS",
            "no composite score or robustness rank is computed",
        ),
    }
    return AssessmentResult(
        outcome=outcome,
        summary=summary,
        input_fingerprint=_input_fingerprint(context, criteria_digest),
        criteria_fingerprint=criteria_digest,
    )
