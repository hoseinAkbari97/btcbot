"""Temporal validation orchestration with deny-by-default execution.

The service never reads a partition whose role lacks an explicit authorization
record. A fold may be created and visibly marked ``not_authorized`` without
touching any candle in it. Execution, when explicitly authorized, reuses the
existing backtest engine, Stage 3H manifest and evaluation report paths.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, cast

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.evaluation import EvaluationReportRecord
from app.models.provenance import RunManifestRecord
from app.models.validation import ValidationFoldRecord
from app.repositories.backtest import BacktestRepository
from app.repositories.provenance import RunManifestRepository
from app.repositories.validation import ValidationRepository
from app.schemas.market_data import Timeframe
from app.schemas.validation import (
    PartitionRole,
    PlanAuthorizationStatus,
    PlanExecutionState,
    TemporalPartition,
    ValidationPlan,
    ValidationPlanDefinition,
    WalkForwardConfig,
    WalkForwardFold,
)
from app.services.backtest.costs import BacktestCosts
from app.services.backtest.runner import run_backtest
from app.services.evaluation.service import EvaluationService
from app.services.provenance.canonical import canonical_digest
from app.services.provenance.manifest import RunManifest, manifest_digest
from app.services.provenance.strategy import strategy_identity

from .authorization import AuthorizationDecision, AuthorizationGate
from .partition_loader import (
    PartitionIntegrityError,
    load_partition_selection,
    validate_trade_boundaries,
)
from .partitions import (
    find_missing_intervals,
    partition_contains,
    validate_partition_order,
)
from .plans import build_validation_plan
from .walk_forward import build_walk_forward_folds

_ROLE_RANK = {"development": 0, "test": 1, "validation": 2, "oos": 3}
_UNAVAILABLE_FINGERPRINT = "unavailable"


@dataclass(frozen=True)
class FoldExecutionOutcome:
    """Explicit result of one fold attempt; failures remain visible."""

    fold_index: int
    state: str
    run_id: str | None = None
    report_id: str | None = None
    verification_status: str = "unavailable"
    reason: str | None = None
    warnings: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        return {
            "fold_index": self.fold_index,
            "state": self.state,
            "run_id": self.run_id,
            "report_id": self.report_id,
            "verification_status": self.verification_status,
            "reason": self.reason,
            "warnings": list(self.warnings),
        }


def fold_role(partitions: list[dict[str, Any]]) -> PartitionRole:
    """Return the most restrictive role present in a fold."""
    roles = [str(item.get("role", "")) for item in partitions]
    if not roles:
        return "development"
    return cast(
        PartitionRole, max(roles, key=lambda role: _ROLE_RANK.get(role, -1))
    )


def _reconstruct_plan(payload: dict[str, Any], plan_id: str, fingerprint: str) -> ValidationPlan:
    return ValidationPlan.model_validate(
        {**payload, "plan_id": plan_id, "plan_fingerprint": fingerprint}
    )


def _partitions_from_fold(payload: dict[str, Any]) -> tuple[TemporalPartition, ...]:
    raw = payload.get("partitions")
    if raw is None:
        raw = [payload]
    return tuple(TemporalPartition.model_validate(item) for item in raw)


def _evaluated_partition(partitions: tuple[TemporalPartition, ...]) -> TemporalPartition:
    return max(partitions, key=lambda item: _ROLE_RANK.get(item.role, -1))


class ValidationService:
    def __init__(self, session: AsyncSession, gate: AuthorizationGate | None = None) -> None:
        self.session = session
        self.gate = gate or AuthorizationGate()
        self.repository = ValidationRepository(session)

    async def create_plan(self, definition: ValidationPlanDefinition) -> ValidationPlan:
        """Persist a frozen plan; no fold is read or executed here."""
        plan = build_validation_plan(definition)
        await self.repository.create_plan(plan)
        return plan

    async def prepare_folds(
        self, plan_id: str, config: WalkForwardConfig
    ) -> list[FoldExecutionOutcome]:
        """Create visible folds, fingerprinting only authorized partitions."""
        record = await self.repository.get_plan(plan_id)
        if record is None:
            raise ValueError(f"validation plan {plan_id!r} does not exist")
        plan = _reconstruct_plan(record.plan, record.plan_id, record.plan_fingerprint)
        folds = build_walk_forward_folds(config)
        self._require_folds_within_plan(plan, folds)
        folds = self._with_gap_warnings(plan, folds)
        return await self._persist_folds(plan, folds)

    @staticmethod
    def _require_folds_within_plan(
        plan: ValidationPlan, folds: Sequence[WalkForwardFold]
    ) -> None:
        """Reject fold geometry that escapes the plan's frozen partitions."""
        for fold in folds:
            for partition in fold.partitions:
                if not any(
                    not partition_contains(outer, partition)
                    for outer in plan.partitions
                ):
                    raise ValueError(
                        f"fold {fold.fold_index} partition {partition.role!r} "
                        "leaves the frozen plan window"
                    )

    @staticmethod
    def _with_gap_warnings(
        plan: ValidationPlan, folds: Sequence[WalkForwardFold]
    ) -> tuple[WalkForwardFold, ...]:
        """Disclose uncovered intervals inside the frozen plan window."""
        gaps = find_missing_intervals(
            plan.partitions,
            expected_start=min(item.start for item in plan.partitions),
            expected_end=max(item.end for item in plan.partitions),
        )
        warnings = tuple(
            f"plan gap [{start.isoformat()}, {end.isoformat()}) is not evaluated"
            for start, end in gaps
        )
        if not warnings:
            return tuple(folds)
        return tuple(
            fold.model_copy(update={"warnings": fold.warnings + warnings})
            for fold in folds
        )

    async def _persist_folds(
        self, plan: ValidationPlan, folds: Sequence[WalkForwardFold]
    ) -> list[FoldExecutionOutcome]:
        for fold in folds:
            role = fold_role([item.model_dump(mode="json") for item in fold.partitions])
            decision = self.gate.authorize(role, plan.authorization_reference)
            if not decision.allowed:
                created = await self.repository.create_folds(
                    plan,
                    (fold,),
                    dataset_fingerprint=_UNAVAILABLE_FINGERPRINT,
                )
                await self.repository.link_fold_result(
                    created[0].id,
                    run_id=None,
                    report_id=None,
                    verification_status="unavailable",
                    execution_status="not_authorized",
                    failure_reason=decision.reason,
                )
                continue
            evaluated = _evaluated_partition(fold.partitions)
            selection = await load_partition_selection(self.session, plan, evaluated)
            await self.repository.create_folds(
                plan, (fold,), dataset_fingerprint=selection.identity.fingerprint
            )
        return [
            FoldExecutionOutcome(
                fold_index=fold.fold_index,
                state="prepared",
                warnings=fold.warnings,
            )
            for fold in folds
        ]

    async def prepare_plan_partitions(self, plan_id: str) -> list[FoldExecutionOutcome]:
        """Create inspectable one-partition folds; OOS stays visibly unauthorized.

        Indices from 1000 upward distinguish these partition-inspection entries
        from walk-forward folds and keep both sets addressable by fold ID.
        """
        record = await self.repository.get_plan(plan_id)
        if record is None:
            raise ValueError(f"validation plan {plan_id!r} does not exist")
        plan = _reconstruct_plan(record.plan, record.plan_id, record.plan_fingerprint)
        inspection = tuple(
            WalkForwardFold(
                fold_index=1000 + index,
                partitions=(partition,),
                excluded=(),
                warnings=("plan partition inspection fold, not a walk-forward fold",),
            )
            for index, partition in enumerate(plan.partitions)
        )
        return await self._persist_folds(
            plan, self._with_gap_warnings(plan, inspection)
        )

    async def authorize_oos(self, plan_id: str) -> FoldExecutionOutcome:
        """Record OOS authorization only from an existing governance record."""
        record = await self.repository.get_plan(plan_id)
        if record is None:
            raise ValueError(f"validation plan {plan_id!r} does not exist")
        plan = _reconstruct_plan(record.plan, record.plan_id, record.plan_fingerprint)
        decision = self.gate.authorize("oos", plan.authorization_reference)
        if not decision.allowed:
            return FoldExecutionOutcome(
                fold_index=-1, state="not_authorized", reason=decision.reason
            )
        await self.repository.set_lifecycle(
            plan_id,
            authorization_status=decision.state,
            execution_state="oos_authorized",
        )
        return FoldExecutionOutcome(fold_index=-1, state="oos_authorized")

    async def verify_oos(self, plan_id: str) -> FoldExecutionOutcome:
        """Mark OOS verified only after every OOS fold is executed and verified."""
        record = await self.repository.get_plan(plan_id)
        if record is None:
            raise ValueError(f"validation plan {plan_id!r} does not exist")
        if record.execution_state != "oos_execution_completed":
            return FoldExecutionOutcome(
                fold_index=-1,
                state="not_verifiable",
                reason="no verified OOS execution has been recorded",
            )
        folds = await self.repository.list_folds(plan_id)
        oos_folds = [
            fold
            for fold in folds
            if any(
                item.get("role") == "oos"
                for item in fold.partition.get("partitions", [fold.partition])
            )
        ]
        if not oos_folds or any(
            fold.verification_status != "verified" for fold in oos_folds
        ):
            return FoldExecutionOutcome(
                fold_index=-1,
                state="not_verifiable",
                reason="OOS folds are missing or not fully verified",
            )
        await self.repository.set_lifecycle(
            plan_id,
            authorization_status=cast(PlanAuthorizationStatus, record.authorization_status),
            execution_state="oos_result_verified",
        )
        return FoldExecutionOutcome(fold_index=-1, state="oos_result_verified")

    async def execute_fold(
        self, fold_id: str, *, authorization_reference: str | None = None
    ) -> FoldExecutionOutcome:
        """Run one fold only when its partition role is explicitly authorized."""
        fold = await self.session.get(ValidationFoldRecord, fold_id)
        if fold is None:
            raise ValueError(f"validation fold {fold_id!r} does not exist")
        plan_record = await self.repository.get_plan(fold.plan_id)
        if plan_record is None:
            raise ValueError(f"validation plan {fold.plan_id!r} does not exist")
        plan = _reconstruct_plan(
            plan_record.plan, plan_record.plan_id, plan_record.plan_fingerprint
        )
        partitions = _partitions_from_fold(fold.partition)
        issues = validate_partition_order(partitions)
        if issues:
            raise ValueError("stored fold partitions are invalid: " + "; ".join(issues))
        partition = _evaluated_partition(partitions)
        reference = authorization_reference or plan.authorization_reference
        decision: AuthorizationDecision = self.gate.authorize(partition.role, reference)
        if not decision.allowed:
            await self.repository.link_fold_result(
                fold_id,
                run_id=None,
                report_id=None,
                verification_status="unavailable",
                execution_status="not_authorized",
                failure_reason=decision.reason,
            )
            return FoldExecutionOutcome(
                fold_index=fold.fold_index,
                state="not_authorized",
                reason=decision.reason,
            )

        expected = (
            fold.dataset_fingerprint
            if len(fold.dataset_fingerprint) == 64
            else None
        )
        try:
            selection = await load_partition_selection(
                self.session, plan, partition, expected_fingerprint=expected
            )
        except PartitionIntegrityError as error:
            await self.repository.link_fold_result(
                fold_id,
                run_id=None,
                report_id=None,
                verification_status="unavailable",
                execution_status="failed",
                failure_reason=str(error),
            )
            return FoldExecutionOutcome(
                fold_index=fold.fold_index, state="failed", reason=str(error)
            )

        costs = BacktestCosts(
            fee_rate=plan.fee_rate,
            spread_rate=plan.spread_rate,
            slippage_rate=plan.slippage_rate,
            latency_bars=plan.latency_bars,
        ).scaled(plan.cost_scale)
        result = run_backtest(
            list(selection.evaluated),
            symbol=plan.symbol,
            timeframe=Timeframe(plan.timeframe),
            strategy_name=plan.strategy_name,
            costs=costs,
            initial_capital=plan.initial_capital,
            parameters=dict(plan.parameters),
            allow_short=plan.allow_short,
            strategy_version=plan.strategy_version,
        )
        boundary_issues = validate_trade_boundaries(result.run.trades, partition)
        if boundary_issues:
            reason = "; ".join(boundary_issues)
            await self.repository.link_fold_result(
                fold_id,
                run_id=None,
                report_id=None,
                verification_status="unavailable",
                execution_status="failed",
                failure_reason=reason,
            )
            return FoldExecutionOutcome(
                fold_index=fold.fold_index, state="failed", reason=reason
            )

        run = await BacktestRepository(self.session).save(
            result, notes=f"stage3i fold {fold.fold_index} role {partition.role}"
        )

        manifest = RunManifest(
            run_id=run.id,
            experiment_id=None,
            configuration_fingerprint=plan.configuration_fingerprint,
            strategy=strategy_identity(plan.strategy_name),
            dataset=selection.identity,
            market={
                "symbol": plan.symbol,
                "timeframe": plan.timeframe,
                "period_start": partition.start.isoformat(),
                "period_end": partition.end.isoformat(),
                "partition_role": partition.role,
                "plan_fingerprint": plan.plan_fingerprint,
                "fold_index": fold.fold_index,
                "initial_capital": str(plan.initial_capital),
                "parameters_fingerprint": canonical_digest(
                    BacktestRepository._json_safe(dict(plan.parameters))
                ),
            },
            execution={
                "mode": run.mode,
                "accounting_model_version": run.accounting_model_version,
                "git_commit": result.git_commit,
                "library_version": result.library_version,
                "evaluation_method_version": plan.evaluation_method_version,
                "allow_short": plan.allow_short,
                "random_seed": result.random_seed,
            },
            cost_model={
                "fee_rate": str(costs.fee_rate),
                "spread_rate": str(costs.spread_rate),
                "slippage_rate": str(costs.slippage_rate),
                "latency_bars": costs.latency_bars,
                "cost_scale": str(plan.cost_scale),
            },
            declared_outputs={
                "final_equity": str(run.final_equity),
                "trade_count": len(result.run.trades),
                "bars_processed": result.run.bars_processed,
                "legacy_dataset_version": run.dataset_version,
                "warmup_context_candles": selection.context_count,
            },
            unavailable=("stage3i_plan_has_no_experiment_id",),
        )
        stored = manifest.as_dict()
        await RunManifestRepository(self.session).create(
            RunManifestRecord(
                run_id=run.id,
                experiment_id=None,
                schema_version=stored["schema_version"],
                manifest_fingerprint=stored["manifest_fingerprint"],
                manifest=stored["manifest"],
            )
        )

        report = await EvaluationService(self.session).evaluate(run.id)
        report_payload = report.as_dict()
        report_record = EvaluationReportRecord(
            run_id=run.id,
            report=report_payload,
            report_digest=report.digest(),
            config_fingerprint=report.config_fingerprint,
            input_fingerprint=report.input_fingerprint,
            method_version=report.method_version,
        )
        self.session.add(report_record)
        await self.session.flush()

        verified = (
            manifest_digest(stored["manifest"]) == stored["manifest_fingerprint"]
            and selection.identity.fingerprint == fold.dataset_fingerprint
            and report.digest() == report_record.report_digest
        )
        status = "verified" if verified else "partial"
        await self.repository.link_fold_result(
            fold_id,
            run_id=run.id,
            report_id=report_record.id,
            verification_status=status,
            execution_status="completed",
        )
        await self.repository.set_lifecycle(
            plan.plan_id,
            authorization_status=decision.state,
            execution_state=_execution_state(partition.role),
        )
        return FoldExecutionOutcome(
            fold_index=fold.fold_index,
            state="executed",
            run_id=run.id,
            report_id=report_record.id,
            verification_status=status,
            warnings=("integrity verification is not strategy validation",),
        )


def _execution_state(role: str) -> PlanExecutionState:
    if role == "oos":
        return "oos_execution_completed"
    if role in {"validation", "test"}:
        return "validation_execution_completed"
    return "development_execution_completed"
