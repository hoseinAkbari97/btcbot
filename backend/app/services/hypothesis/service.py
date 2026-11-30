"""Orchestration for Stage 3J hypothesis research.

This service never executes a backtest, evaluates a report, verifies a dataset,
or grants access. It links existing artifacts and makes their recorded state
visible under an immutable hypothesis version.
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Mapping
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.backtest import BacktestRunRecord
from app.models.evaluation import EvaluationReportRecord
from app.models.experiment import ExperimentRecord
from app.models.hypothesis import (
    HypothesisAssessmentRecord,
    HypothesisEventRecord,
    HypothesisLinkRecord,
    HypothesisRecord,
)
from app.models.validation import ValidationFoldRecord, ValidationPlanRecord
from app.repositories.hypothesis import (
    HypothesisRepository,
    assessment_identifier,
    definition_from_version,
    link_identifier,
)
from app.schemas.hypothesis import (
    AssessmentOutcome,
    HypothesisDefinition,
)
from app.schemas.hypothesis_api import (
    HypothesisAssessmentCreateRequest,
    HypothesisCreateRequest,
    HypothesisDetailResponse,
    HypothesisLinkCreateRequest,
    HypothesisListResponse,
    HypothesisRevisionRequest,
    HypothesisSummary,
    HypothesisTransitionRequest,
)
from app.services.hypothesis.assessment import AssessmentContext, EvidenceLink, assess_hypothesis
from app.services.hypothesis.bias import BiasInput, assess_selection_bias
from app.services.hypothesis.identity import (
    build_initial_version,
    build_revision,
)
from app.services.hypothesis.lifecycle import validate_transition
from app.services.provenance.canonical import canonical_digest
from app.services.provenance.service import VerificationService

_OOS_EXECUTION_STATES = frozenset(
    {"oos_authorized", "oos_execution_completed", "oos_result_verified"}
)


class HypothesisServiceError(ValueError):
    """A hypothesis operation would overstate or corrupt recorded evidence."""


def _new_id(prefix: str) -> str:
    """Return a compact ID that fits the persisted String(36) columns."""
    return f"{prefix}_{uuid.uuid4().hex[:32]}"


def _as_mapping(value: object) -> dict[str, Any]:
    return dict(value) if isinstance(value, Mapping) else {}


class HypothesisService:
    def __init__(
        self, session: AsyncSession, repository: HypothesisRepository | None = None
    ) -> None:
        self.session = session
        self.repository = repository or HypothesisRepository(session)

    async def _refresh(self, *records: object) -> None:
        for record in records:
            await self.session.refresh(record)

    async def _version_or_current(
        self, hypothesis_id: str, version: int | None
    ) -> int:
        parent = await self.repository.require(hypothesis_id)
        return parent.current_version if version is None else version

    async def create(self, request: HypothesisCreateRequest) -> HypothesisRecord:
        """Register a draft hypothesis; evidence cannot make it profitable."""
        definition = HypothesisDefinition.model_validate(request.model_dump())
        version = build_initial_version(definition)
        record = await self.repository.create(version)
        await self.session.commit()
        await self._refresh(record)
        return record

    async def revise(
        self, hypothesis_id: str, request: HypothesisRevisionRequest
    ) -> tuple[HypothesisRecord, int]:
        """Append a new immutable version under the same stable hypothesis id."""
        parent = await self.repository.require(hypothesis_id)
        payload = request.model_dump(exclude={"change_rationale"})
        definition = HypothesisDefinition.model_validate(payload)
        version = build_revision(
            definition,
            hypothesis_id=hypothesis_id,
            version=parent.current_version + 1,
            previous_fingerprint=parent.latest_fingerprint,
            change_rationale=request.change_rationale,
        )
        updated = await self.repository.create_revision(version)
        await self.session.commit()
        await self._refresh(updated)
        return updated, version.version

    async def _artifact_exists(self, statement: Any) -> bool:
        result = await self.session.scalar(statement)
        return result is not None

    async def _validate_artifacts(
        self,
        *,
        experiment_id: str | None,
        validation_plan_id: str | None,
        validation_fold_id: str | None,
        run_id: str | None,
        report_id: str | None,
    ) -> None:
        checks: list[tuple[str, Any]] = []
        if experiment_id:
            checks.append(
                (
                    "experiment",
                    select(ExperimentRecord.id).where(
                        ExperimentRecord.id == experiment_id
                    ),
                )
            )
        if validation_plan_id:
            checks.append(
                (
                    "validation plan",
                    select(ValidationPlanRecord.plan_id).where(
                        ValidationPlanRecord.plan_id == validation_plan_id
                    ),
                )
            )
        if validation_fold_id:
            checks.append(
                (
                    "validation fold",
                    select(ValidationFoldRecord.id).where(
                        ValidationFoldRecord.id == validation_fold_id
                    ),
                )
            )
        if run_id:
            checks.append(
                (
                    "backtest run",
                    select(BacktestRunRecord.id).where(
                        BacktestRunRecord.id == run_id
                    ),
                )
            )
        if report_id:
            checks.append(
                (
                    "evaluation report",
                    select(EvaluationReportRecord.id).where(
                        EvaluationReportRecord.id == report_id
                    ),
                )
            )
        for label, statement in checks:
            if not await self._artifact_exists(statement.limit(1)):
                raise HypothesisServiceError(f"linked {label} does not exist")

    async def _derived_link_facts(
        self, request: HypothesisLinkCreateRequest
    ) -> tuple[str, str, str, str, str | None, str | None, str | None, dict[str, Any]]:
        """Derive verification, execution and authorization state from records.

        Client-supplied status strings are deliberately ignored: only existing
        verification and execution services may decide whether evidence is
        verified.
        """
        notes: list[str] = []
        experiment_id = request.experiment_id
        run_id = request.run_id
        report_id = request.report_id
        configuration_fingerprint = request.configuration_fingerprint
        experiment: ExperimentRecord | None = None
        if experiment_id:
            experiment = await self.session.scalar(
                select(ExperimentRecord).where(ExperimentRecord.id == experiment_id)
            )
            if not isinstance(experiment, ExperimentRecord):
                raise HypothesisServiceError(f"experiment {experiment_id!r} not found")
            run_id = run_id or experiment.backtest_run_id
            report_id = report_id or experiment.evaluation_report_id
            configuration_fingerprint = (
                configuration_fingerprint or experiment.configuration_fingerprint
            )

        await self._validate_artifacts(
            experiment_id=experiment_id,
            validation_plan_id=request.validation_plan_id,
            validation_fold_id=request.validation_fold_id,
            run_id=run_id,
            report_id=report_id,
        )

        verification_status = "unavailable"
        execution_status = "recorded"
        authorization_state = "development_only"
        report: dict[str, Any] = {}

        if experiment_id:
            execution_status = experiment.status if experiment else "recorded"
            try:
                verification = await VerificationService(self.session).verify_experiment(
                    experiment_id
                )
                verification_status = verification.status
            except ValueError as error:
                verification_status = "unavailable"
                notes.append(f"verification unavailable: {error}")
        if report_id:
            report_row = await self.session.scalar(
                select(EvaluationReportRecord).where(EvaluationReportRecord.id == report_id)
            )
            if isinstance(report_row, EvaluationReportRecord):
                report = _as_mapping(report_row.report)
        if request.validation_fold_id:
            fold = await self.session.scalar(
                select(ValidationFoldRecord).where(
                    ValidationFoldRecord.id == request.validation_fold_id
                )
            )
            if isinstance(fold, ValidationFoldRecord):
                verification_status = fold.verification_status
                execution_status = fold.execution_status
                if fold.execution_status == "not_authorized":
                    authorization_state = "not_authorized"
        if request.validation_plan_id:
            plan = await self.session.scalar(
                select(ValidationPlanRecord).where(
                    ValidationPlanRecord.plan_id == request.validation_plan_id
                )
            )
            if isinstance(plan, ValidationPlanRecord):
                if plan.execution_state in _OOS_EXECUTION_STATES:
                    authorization_state = "unauthorized_oos"
                elif plan.authorization_status in {"revoked", "invalid"}:
                    authorization_state = plan.authorization_status
        if request.kind == "oos_partition":
            authorization_state = "unauthorized_oos"
        if request.notes:
            notes.append(request.notes)
        return (
            verification_status,
            execution_status,
            authorization_state,
            run_id,
            report_id,
            configuration_fingerprint,
            request.dataset_fingerprint,
            {"notes": "; ".join(notes), "report": report},
        )

    async def link(
        self, hypothesis_id: str, request: HypothesisLinkCreateRequest
    ) -> HypothesisLinkRecord:
        """Attach an existing artifact to one immutable hypothesis version."""
        version = await self._version_or_current(hypothesis_id, request.version)
        version_record = await self.repository.require_version(hypothesis_id, version)
        (
            verification_status,
            execution_status,
            authorization_state,
            run_id,
            report_id,
            configuration_fingerprint,
            dataset_fingerprint,
            derived,
        ) = await self._derived_link_facts(request)
        if dataset_fingerprint and not re.fullmatch(
            r"[0-9a-f]{64}", dataset_fingerprint
        ):
            raise HypothesisServiceError(
                "dataset_fingerprint must be a 64-hex Stage 3H fingerprint"
            )
        payload = {
            "kind": request.kind,
            "experiment_id": request.experiment_id,
            "validation_plan_id": request.validation_plan_id,
            "validation_fold_id": request.validation_fold_id,
            "run_id": run_id,
            "report_id": report_id,
            "configuration_fingerprint": configuration_fingerprint,
            "dataset_fingerprint": dataset_fingerprint,
            "verification_status": verification_status,
            "execution_status": execution_status,
            "authorization_state": authorization_state,
            "notes": derived["notes"],
        }
        link_id = link_identifier(
            hypothesis_id=hypothesis_id,
            hypothesis_version=version,
            definition_fingerprint=version_record.definition_fingerprint,
            payload=payload,
        )
        record = HypothesisLinkRecord(
            id=link_id,
            hypothesis_id=hypothesis_id,
            hypothesis_version=version,
            definition_fingerprint=version_record.definition_fingerprint,
            kind=request.kind,
            experiment_id=request.experiment_id,
            validation_plan_id=request.validation_plan_id,
            validation_fold_id=request.validation_fold_id,
            run_id=run_id,
            report_id=report_id,
            configuration_fingerprint=configuration_fingerprint,
            dataset_fingerprint=dataset_fingerprint,
            verification_status=verification_status,
            execution_status=execution_status,
            notes=derived["notes"],
        )
        is_new = await self.session.get(HypothesisLinkRecord, link_id) is None
        record = await self.repository.create_link(record)
        if is_new:
            await self.session.commit()
            await self._refresh(record)
        return record

    async def _evidence_links(
        self, hypothesis_id: str, version: int
    ) -> list[EvidenceLink]:
        rows = await self.repository.list_links(hypothesis_id)
        links: list[EvidenceLink] = []
        for row in rows:
            if row.hypothesis_version != version:
                continue
            report: dict[str, Any] = {}
            if row.report_id:
                report_row = await self.session.get(
                    EvaluationReportRecord, row.report_id
                )
                if isinstance(report_row, EvaluationReportRecord):
                    report = _as_mapping(report_row.report)
            evidence_level = None
            if isinstance(report.get("evidence"), Mapping):
                level = report["evidence"].get("level")
                evidence_level = level if isinstance(level, str) else None
            reconciliation_status = None
            if isinstance(report.get("reconciliation"), Mapping):
                status = report["reconciliation"].get("status")
                reconciliation_status = status if isinstance(status, str) else None
            authorization_state = "development_only"
            if row.kind == "validation_plan" and row.validation_plan_id:
                plan = await self.session.get(
                    ValidationPlanRecord, row.validation_plan_id
                )
                if isinstance(plan, ValidationPlanRecord):
                    if plan.execution_state in _OOS_EXECUTION_STATES:
                        authorization_state = "unauthorized_oos"
                    elif plan.authorization_status in {"revoked", "invalid"}:
                        authorization_state = plan.authorization_status
            elif row.kind == "validation_fold" and row.validation_fold_id:
                fold = await self.session.get(
                    ValidationFoldRecord, row.validation_fold_id
                )
                if isinstance(fold, ValidationFoldRecord):
                    if fold.execution_status == "not_authorized":
                        authorization_state = "not_authorized"
                    partitions = fold.partition.get("partitions", [])
                    if any(
                        isinstance(part, Mapping) and part.get("role") == "oos"
                        for part in partitions
                    ):
                        authorization_state = "unauthorized_oos"
            links.append(
                EvidenceLink(
                    artifact_id=row.id,
                    kind=row.kind,
                    verification_status=row.verification_status,
                    execution_status=row.execution_status,
                    report=report,
                    configuration_fingerprint=row.configuration_fingerprint,
                    reconciliation_status=reconciliation_status,
                    evidence_level=evidence_level,
                    authorization_state=authorization_state,
                )
            )
        return links

    async def _selection_diagnostics(
        self,
        definition: HypothesisDefinition,
        links: list[EvidenceLink],
    ) -> dict[str, Any]:
        family_hypotheses = await self.repository.count_family(definition.research_family)
        configurations = {
            link.configuration_fingerprint
            for link in links
            if link.configuration_fingerprint
        }
        distinct = set(configurations) or {
            link.artifact_id
            for link in links
            if link.verification_status != "unavailable"
        }
        diagnostics = assess_selection_bias(
            BiasInput(
                linked_experiments=sum(
                    1 for link in links if link.kind == "development_experiment"
                ),
                distinct_configurations=len(distinct),
                recorded_variants=definition.selection_disclosure.variants_tested,
                family_hypotheses=family_hypotheses,
                selection=definition.selection_disclosure,
                validation_link_count=sum(
                    1
                    for link in links
                    if link.kind in {"validation_plan", "validation_fold"}
                ),
                oos_link_count=sum(
                    1 for link in links if link.kind == "oos_partition"
                ),
                oos_authorization_states=tuple(
                    link.authorization_state for link in links
                ),
            )
        )
        return diagnostics.as_dict()

    async def assess(
        self, hypothesis_id: str, request: HypothesisAssessmentCreateRequest
    ) -> HypothesisAssessmentRecord:
        """Assess one frozen version against all links attached to that version."""
        version = await self._version_or_current(hypothesis_id, request.version)
        version_record = await self.repository.require_version(hypothesis_id, version)
        definition = definition_from_version(version_record)
        links = await self._evidence_links(hypothesis_id, version)
        diagnostics = await self._selection_diagnostics(definition, links)
        family_hypotheses = int(diagnostics["family_hypotheses"])
        result = assess_hypothesis(
            AssessmentContext(
                definition=definition,
                links=links,
                family_hypotheses=family_hypotheses,
                include_proposed=request.include_proposed,
            )
        )
        summary = dict(result.summary)
        summary["include_proposed"] = request.include_proposed
        summary["multiple_testing"] = diagnostics
        summary_digest = canonical_digest(summary)
        record_id = assessment_identifier(
            hypothesis_id=hypothesis_id,
            hypothesis_version=version,
            criteria_fingerprint=result.criteria_fingerprint,
            input_fingerprint=result.input_fingerprint,
        )
        is_new = await self.session.get(HypothesisAssessmentRecord, record_id) is None
        record = HypothesisAssessmentRecord(
            id=record_id,
            hypothesis_id=hypothesis_id,
            hypothesis_version=version,
            criteria_fingerprint=result.criteria_fingerprint,
            input_fingerprint=result.input_fingerprint,
            outcome=result.outcome,
            summary=summary,
            summary_digest=summary_digest,
        )
        record = await self.repository.create_assessment(record)
        if is_new:
            await self.session.commit()
            await self._refresh(record)
        return record

    async def transition(
        self, hypothesis_id: str, request: HypothesisTransitionRequest
    ) -> HypothesisRecord:
        """Append a lifecycle event only when the recorded evidence allows it."""
        parent = await self.repository.require(hypothesis_id)
        outcome: AssessmentOutcome | None = None
        evidence_fingerprint: str | None = None
        if request.assessment_id:
            assessment = await self.session.get(
                HypothesisAssessmentRecord, request.assessment_id
            )
            if not isinstance(assessment, HypothesisAssessmentRecord):
                raise HypothesisServiceError("assessment not found")
            if assessment.hypothesis_id != hypothesis_id:
                raise HypothesisServiceError("assessment belongs to another hypothesis")
            if assessment.hypothesis_version != parent.current_version:
                raise HypothesisServiceError("assessment is not for the current version")
            raw_outcome = assessment.summary.get("outcome")
            outcome = raw_outcome if isinstance(raw_outcome, str) else None
            evidence_fingerprint = assessment.input_fingerprint
            version_record = await self.repository.require_version(
                hypothesis_id, parent.current_version
            )
            fresh_definition = definition_from_version(version_record)
            fresh_links = await self._evidence_links(
                hypothesis_id, parent.current_version
            )
            fresh_diagnostics = await self._selection_diagnostics(
                fresh_definition, fresh_links
            )
            fresh = assess_hypothesis(
                AssessmentContext(
                    definition=fresh_definition,
                    links=fresh_links,
                    family_hypotheses=int(fresh_diagnostics["family_hypotheses"]),
                    include_proposed=bool(
                        assessment.summary.get("include_proposed", False)
                    ),
                )
            )
            if (
                fresh.input_fingerprint != assessment.input_fingerprint
                or fresh.criteria_fingerprint != assessment.criteria_fingerprint
            ):
                raise HypothesisServiceError("assessment is stale for current evidence")
        links = await self._evidence_links(hypothesis_id, parent.current_version)
        has_verified_evidence = any(
            link.verification_status == "verified" for link in links
        )
        issues = validate_transition(
            parent.status,
            request.to_status,
            assessment_outcome=outcome,
            has_verified_evidence=has_verified_evidence,
        )
        if issues:
            raise HypothesisServiceError("; ".join(issues))
        event = HypothesisEventRecord(
            id=_new_id("he"),
            hypothesis_id=hypothesis_id,
            from_status=parent.status,
            to_status=request.to_status,
            reason=request.reason,
            assessment_id=request.assessment_id,
            evidence_fingerprint=evidence_fingerprint,
        )
        updated = await self.repository.transition(
            hypothesis_id,
            from_status=parent.status,
            to_status=request.to_status,
            event=event,
        )
        await self.session.commit()
        await self._refresh(updated)
        return updated

    async def detail(self, hypothesis_id: str, *, limit: int = 200) -> dict[str, Any]:
        """Return persisted data with explicit staleness and limitations."""
        parent = await self.repository.require(hypothesis_id)
        versions = await self.repository.list_versions(hypothesis_id, limit=limit)
        version_records = [
            {
                "version": row.version,
                "definition_fingerprint": row.definition_fingerprint,
                "previous_fingerprint": row.previous_fingerprint,
                "change_rationale": row.change_rationale,
                "created_at": row.created_at,
                "definition": _as_mapping(row.definition),
            }
            for row in versions
        ]
        links = await self.repository.list_links(hypothesis_id, limit=limit)
        events = await self.repository.list_events(hypothesis_id, limit=limit)
        assessments = await self.repository.list_assessments(hypothesis_id, limit=limit)
        assessment_rows: list[dict[str, Any]] = []
        for row in assessments:
            include_proposed = bool(row.summary.get("include_proposed", False))
            definition = definition_from_version(
                await self.repository.require_version(
                    hypothesis_id, row.hypothesis_version
                )
            )
            current_links = await self._evidence_links(
                hypothesis_id, row.hypothesis_version
            )
            diagnostics = await self._selection_diagnostics(definition, current_links)
            fresh = assess_hypothesis(
                AssessmentContext(
                    definition=definition,
                    links=current_links,
                    family_hypotheses=int(diagnostics["family_hypotheses"]),
                    include_proposed=include_proposed,
                )
            )
            assessment_rows.append(
                {
                    "id": row.id,
                    "hypothesis_version": row.hypothesis_version,
                    "criteria_fingerprint": row.criteria_fingerprint,
                    "input_fingerprint": row.input_fingerprint,
                    "outcome": row.outcome,
                    "summary": row.summary,
                    "summary_digest": row.summary_digest,
                    "created_at": row.created_at,
                    "is_stale": fresh.input_fingerprint != row.input_fingerprint,
                }
            )
        latest_version = await self.repository.require_version(
            hypothesis_id, parent.current_version
        )
        definition = definition_from_version(latest_version)
        evidence_links = await self._evidence_links(
            hypothesis_id, parent.current_version
        )
        multiple_testing = await self._selection_diagnostics(definition, evidence_links)
        summary = HypothesisSummary(
            hypothesis_id=parent.hypothesis_id,
            current_version=parent.current_version,
            status=parent.status,
            research_family=parent.research_family,
            latest_fingerprint=parent.latest_fingerprint,
            created_at=parent.created_at,
            updated_at=parent.updated_at,
        )
        return HypothesisDetailResponse(
            summary=summary,
            definition=_as_mapping(latest_version.definition),
            versions=version_records,
            links=links,
            events=events,
            assessments=assessment_rows,
            multiple_testing=multiple_testing,
        ).model_dump(mode="json")

    async def list(self, *, limit: int = 50, offset: int = 0) -> dict[str, Any]:
        rows, has_more = await self.repository.list_hypotheses(
            limit=limit, offset=offset
        )
        return HypothesisListResponse(
            hypotheses=[HypothesisSummary.model_validate(row) for row in rows],
            limit=max(1, min(limit, 500)),
            has_more=has_more,
        ).model_dump(mode="json")
