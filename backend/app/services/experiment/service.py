"""Stage 3E experiment orchestration.

Coordinates the existing strategy registry, capability validation, backtest
runner, persistence layer, evaluation service and comparison service. It does
not reimplement any of their internal logic.

Execution is synchronous: the repository has no job queue, and short research
experiments follow the same inline path as ``POST /api/v1/backtests/run``.
"""

from __future__ import annotations

import hashlib
import json
import logging
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.backtest import BacktestRunRecord
from app.models.evaluation import EvaluationReportRecord
from app.models.experiment import ExperimentRecord
from app.models.provenance import RunManifestRecord
from app.repositories.backtest import BacktestRepository
from app.repositories.evaluation import EvaluationReportRepository
from app.repositories.experiment import ExperimentRepository
from app.repositories.hypothesis import HypothesisRepository
from app.repositories.provenance import RunManifestRepository
from app.schemas.experiment import (
    ExperimentBatchItem,
    ExperimentSubmission,
)
from app.schemas.market_data import Timeframe
from app.services.backtest.costs import BacktestCosts
from app.services.backtest.engine import RunMode
from app.services.backtest.registry import default_registry
from app.services.backtest.risk import RiskEngine
from app.services.backtest.runner import (
    LIBRARY_VERSION,
    BacktestResult,
    CandleSelection,
    current_git_commit,
    dataset_fingerprint,
    load_experiment_selection,
    run_backtest,
    warmup_start_for,
)
from app.services.data_integrity.policy import DataAccessPolicy, enforce_development_interval
from app.services.validation.authorization import AuthorizationGate
from app.services.data_integrity.preflight import PreflightReport, PreflightSpec, run_preflight
from app.services.evaluation.config import EvaluationConfig
from app.services.evaluation.service import EvaluationService
from app.services.provenance.canonical import canonical_digest
from app.services.provenance.manifest import RunManifest
from app.services.provenance.source import (
    IngestionIdentity,
    SourceIdentityError,
    resolve_ingestion_identity,
)
from app.services.provenance.strategy import StrategyIdentity, strategy_identity
from app.services.strategy.adapter import prepare_strategy
from app.services.strategy.capabilities import (
    CapabilityError,
    ConfigError,
    StrategyEnvironment,
)

logger = logging.getLogger(__name__)

REGISTERED = "REGISTERED"
DRAFT = "DRAFT"
VALIDATING = "VALIDATING"
REJECTED = "REJECTED"
QUEUED = "QUEUED"
RUNNING = "RUNNING"
BACKTEST_COMPLETED = "BACKTEST_COMPLETED"
EVALUATING = "EVALUATING"
COMPLETED = "COMPLETED"
FAILED = "FAILED"
CANCELLED = "CANCELLED"

EXPERIMENT_STATES = (
    REGISTERED,
    DRAFT,
    VALIDATING,
    REJECTED,
    QUEUED,
    RUNNING,
    BACKTEST_COMPLETED,
    EVALUATING,
    COMPLETED,
    FAILED,
    CANCELLED,
)
TERMINAL_STATES = frozenset({COMPLETED, FAILED, CANCELLED, REJECTED})
CANCELLABLE_STATES = frozenset({REGISTERED, DRAFT, VALIDATING, QUEUED})
TRANSITIONS: dict[str, frozenset[str]] = {
    REGISTERED: frozenset({CANCELLED}),
    DRAFT: frozenset({VALIDATING, CANCELLED, REJECTED}),
    VALIDATING: frozenset({QUEUED, REJECTED, CANCELLED}),
    QUEUED: frozenset({RUNNING, CANCELLED}),
    RUNNING: frozenset({BACKTEST_COMPLETED, FAILED, CANCELLED}),
    BACKTEST_COMPLETED: frozenset({EVALUATING, FAILED}),
    EVALUATING: frozenset({COMPLETED, FAILED}),
    COMPLETED: frozenset(),
    FAILED: frozenset(),
    CANCELLED: frozenset(),
    REJECTED: frozenset(),
}


@dataclass
class ExperimentResult:
    """Outcome of one orchestrated experiment."""

    experiment: ExperimentRecord
    backtest_run: Any | None = None
    evaluation_report: dict[str, Any] | None = None
    report_id: str | None = None
    failure_stage: str | None = None
    failure_reason: str | None = None
    reused: bool = False

    @property
    def succeeded(self) -> bool:
        return self.experiment.status == COMPLETED


@dataclass
class _ValidatedRequest:
    """Artifacts produced by validating an experiment definition."""

    request: ExperimentSubmission
    configuration: dict[str, Any]
    config_fingerprint: str
    hypothesis_fingerprint: str | None
    timeframe: Timeframe
    policy: DataAccessPolicy
    ingestion: IngestionIdentity
    selection: CandleSelection
    preflight: PreflightReport
    candles: list[Any]
    strategy_version: str
    strategy_identity_record: StrategyIdentity
    dataset_version: str


class _ValidationFailure(Exception):
    """Raised when an experiment definition fails a validation gate."""

    def __init__(
        self,
        stage: str,
        reason: str,
        configuration: dict[str, Any],
        hypothesis_fingerprint: str | None = None,
    ) -> None:
        super().__init__(reason)
        self.stage = stage
        self.reason = reason
        self.configuration = configuration
        self.hypothesis_fingerprint = hypothesis_fingerprint


class ExperimentOrchestrationService:
    """Validate, execute, evaluate and link one experiment at a time."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.experiments = ExperimentRepository(session)
        self.reports = EvaluationReportRepository(session)
        self.runs = BacktestRepository(session)
        self.manifests = RunManifestRepository(session)
        self.hypotheses = HypothesisRepository(session)

    # -- configuration and fingerprints ----------------------------------

    @staticmethod
    def configuration_of(request: ExperimentSubmission) -> dict[str, Any]:
        """JSON-safe frozen definition, excluding transport-only replay flags."""
        payload = request.model_dump(mode="json")
        payload.pop("replay", None)
        payload.pop("client_idempotency_key", None)
        return payload

    @staticmethod
    def fingerprint(configuration: dict[str, Any]) -> str:
        raw = json.dumps(configuration, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(raw.encode()).hexdigest()

    async def resolve_hypothesis_binding(
        self, request: ExperimentSubmission
    ) -> str | None:
        """Resolve the exact immutable hypothesis version named at creation.

        This is a pre-registration traceability check only. Hypothesis status is
        deliberately ignored: no lifecycle state is treated as execution
        authorization or approval.
        """
        if request.hypothesis_id is None or request.hypothesis_version is None:
            return None
        version = await self.hypotheses.require_version(
            request.hypothesis_id, request.hypothesis_version
        )
        return version.definition_fingerprint

    def idempotency_key(
        self,
        configuration_fingerprint: str,
        dataset_version: str | None,
        strategy_version: str,
        client_key: str | None,
        *,
        replay: bool,
    ) -> str:
        """Stable key for the same definition over the same data and code.

        A replay is deliberately distinct: it gets a fresh key and a parent
        link, so two executions are recorded without overwriting either one.
        """
        raw = ":".join(
            (
                configuration_fingerprint,
                dataset_version or "",
                strategy_version,
                current_git_commit() or LIBRARY_VERSION,
                client_key or "",
            )
        )
        digest = hashlib.sha256(raw.encode()).hexdigest()
        if replay:
            digest = hashlib.sha256(
                f"{digest}:{uuid.uuid4().hex}".encode()
            ).hexdigest()
        return digest

    @staticmethod
    def strategy_version(strategy: str) -> str:
        capabilities = default_registry.definition(strategy).capabilities
        return capabilities.version if capabilities is not None else "1"

    @staticmethod
    def _manifest_record(
        *,
        experiment: ExperimentRecord,
        run: BacktestRunRecord,
        result: BacktestResult,
        request: ExperimentSubmission,
        selection: CandleSelection,
        strategy: StrategyIdentity,
        costs: BacktestCosts,
        ingestion: IngestionIdentity,
        policy: DataAccessPolicy,
        preflight: PreflightReport,
    ) -> RunManifestRecord:
        """Describe a run from the facts captured during its execution."""
        parameters = BacktestRepository._json_safe(result.run.parameters)
        risk_limits = (
            BacktestRepository._json_safe(vars(request.risk_limits.to_limits()))
            if request.risk_limits is not None
            else None
        )
        unavailable: list[str] = []
        if result.git_commit is None:
            unavailable.append("git_commit_unavailable")
        if strategy.source_sha256 is None:
            unavailable.append("strategy_source_unavailable")

        manifest = RunManifest(
            run_id=run.id,
            experiment_id=experiment.id,
            configuration_fingerprint=experiment.configuration_fingerprint,
            strategy=strategy,
            dataset=selection.identity,
            market={
                "symbol": request.symbol,
                "timeframe": request.timeframe,
                "period_start": request.start.isoformat(),
                "period_end": request.end.isoformat(),
                "max_candles": request.max_candles,
                "initial_capital": str(request.initial_capital),
                "accounting_currency": request.accounting_currency,
                "parameters_fingerprint": canonical_digest(parameters),
                "hypothesis": {
                    "hypothesis_id": experiment.hypothesis_id,
                    "hypothesis_version": experiment.hypothesis_version,
                    "definition_fingerprint": experiment.hypothesis_definition_fingerprint,
                },
                # What was pinned, what the policy allowed, and what the
                # preflight actually observed. The ingestion fingerprint is the
                # whole accepted batch; the dataset fingerprint above is the
                # exact consumed rows. They are only equal for a full-batch run.
                "data_integrity": {
                    "policy": policy.as_dict(),
                    "ingestion": ingestion.as_dict(),
                    "preflight": preflight.as_dict(),
                },
            },
            execution={
                "mode": result.run.mode,
                "accounting_model_version": result.run.accounting_model_version,
                "git_commit": result.git_commit,
                "library_version": result.library_version,
                "evaluation_method_version": request.evaluation.method_version,
                "allow_short": request.allow_short,
                "risk_limits": risk_limits,
                "random_seed": result.random_seed,
            },
            cost_model={
                "fee_rate": str(costs.fee_rate),
                "spread_rate": str(costs.spread_rate),
                "slippage_rate": str(costs.slippage_rate),
                "latency_bars": costs.latency_bars,
                "cost_scale": str(request.cost_scale),
            },
            declared_outputs={
                "final_equity": str(run.final_equity),
                "trade_count": len(result.run.trades),
                "bars_processed": result.run.bars_processed,
                "legacy_dataset_version": run.dataset_version,
            },
            unavailable=tuple(unavailable),
        )
        stored = manifest.as_dict()
        return RunManifestRecord(
            run_id=run.id,
            experiment_id=experiment.id,
            schema_version=stored["schema_version"],
            manifest_fingerprint=stored["manifest_fingerprint"],
            manifest=stored["manifest"],
        )

    # -- lifecycle --------------------------------------------------------

    async def transition(self, experiment: ExperimentRecord, status: str) -> None:
        if status not in EXPERIMENT_STATES:
            raise ValueError(f"invalid experiment status {status!r}")
        allowed = TRANSITIONS[experiment.status]
        if status not in allowed:
            raise ValueError(
                f"invalid transition {experiment.status} -> {status}"
            )
        await self.experiments.set_status(experiment, status)

    async def cancel(self, experiment_id: str) -> ExperimentRecord:
        """Cancel a non-terminal experiment without altering its results."""
        record = await self.experiments.get(experiment_id)
        if record is None:
            raise LookupError(f"experiment {experiment_id} not found")
        if record.status not in CANCELLABLE_STATES:
            raise ValueError(
                f"experiment {experiment_id} is {record.status} and cannot be cancelled"
            )
        await self.transition(record, CANCELLED)
        return record

    async def _reject(
        self,
        request: ExperimentSubmission,
        configuration: dict[str, Any],
        stage: str,
        reason: str,
        *,
        hypothesis_fingerprint: str | None = None,
    ) -> ExperimentResult:
        fingerprint = configuration["configuration_fingerprint"]
        record = ExperimentRecord(
            strategy_name=request.strategy,
            symbol=request.symbol,
            timeframe=request.timeframe,
            period_start=request.start,
            period_end=request.end,
            initial_capital=request.initial_capital,
            accounting_currency=request.accounting_currency,
            configuration=configuration,
            configuration_fingerprint=fingerprint,
            idempotency_key=self.idempotency_key(
                fingerprint,
                None,
                self.strategy_version(request.strategy)
                if request.strategy in default_registry
                else "unknown",
                request.client_idempotency_key,
                replay=request.replay,
            ),
            hypothesis_id=request.hypothesis_id,
            hypothesis_version=request.hypothesis_version,
            hypothesis_definition_fingerprint=hypothesis_fingerprint,
            status=REJECTED,
            notes=request.notes,
        )
        await self.experiments.save(record)
        await self.experiments.set_failure(record, stage, reason)
        return ExperimentResult(experiment=record, failure_stage=stage, failure_reason=reason)

    async def _fail(
        self,
        record: ExperimentRecord,
        stage: str,
        reason: str,
        *,
        backtest_run: Any | None = None,
    ) -> ExperimentResult:
        if record.status in CANCELLABLE_STATES:
            await self.transition(record, FAILED)
        else:
            await self.experiments.set_status(record, FAILED)
        await self.experiments.set_failure(record, stage, reason)
        logger.warning(
            "experiment failed",
            extra={"event": "EXPERIMENT_FAILED", "experiment_id": record.id, "stage": stage},
        )
        return ExperimentResult(
            experiment=record,
            backtest_run=backtest_run,
            failure_stage=stage,
            failure_reason=reason,
        )

    # -- submission -------------------------------------------------------

    async def submit(self, request: ExperimentSubmission) -> ExperimentResult:
        """Validate, execute and evaluate an experiment definition."""
        configuration = self.configuration_of(request)
        config_fingerprint = self.fingerprint(configuration)
        configuration["configuration_fingerprint"] = config_fingerprint

        # 0. Resolve pre-registration before touching candle data. Invalid,
        # unavailable or mismatched versions reject the definition immediately.
        try:
            hypothesis_fingerprint = await self.resolve_hypothesis_binding(request)
        except ValueError as error:
            return await self._reject(
                request,
                configuration,
                "hypothesis",
                f"invalid hypothesis binding: {error}",
            )

        # 1. Authoritative interval policy runs before any candle is read. The
        # warm-up prefix is checked separately because it can reach backwards
        # across the authorized lower bound while the evaluated window does not.
        try:
            timeframe = Timeframe(request.timeframe)
            warmup_start = warmup_start_for(
                request.start, timeframe, request.warmup_bars
            )
            policy = enforce_development_interval(
                requested_start=request.start,
                requested_end=request.end,
                warmup_start=warmup_start if request.warmup_bars > 0 else None,
            )
        except ValueError as error:
            return await self._reject(
                request,
                configuration,
                "policy",
                f"data policy check failed: {error}",
                hypothesis_fingerprint=hypothesis_fingerprint,
            )

        # 2. Pin one source and one ingestion batch, then load and preflight the
        # exact rows. A missing source/ingestion is a rejection, never a fallback
        # to "all rows for this symbol". Any gap, duplicate, open bar, truncation
        # or warm-up mismatch aborts before the runner is invoked.
        try:
            if request.source_id is None or not request.source_id.strip():
                raise SourceIdentityError(
                    "source_id is required; an experiment must pin one source"
                )
            if request.ingestion_id is None or not request.ingestion_id.strip():
                raise SourceIdentityError(
                    "ingestion_id is required; an experiment must pin one ingestion batch"
                )
            ingestion = await resolve_ingestion_identity(
                self.session,
                source_id=request.source_id,
                ingestion_id=request.ingestion_id,
                symbol=request.symbol,
                timeframe=timeframe,
                requested_start=warmup_start,
                requested_end=request.end,
            )
            selection = await load_experiment_selection(
                self.session,
                symbol=request.symbol,
                timeframe=timeframe,
                start=request.start,
                end=request.end,
                max_candles=request.max_candles,
                source_id=request.source_id,
                warmup_bars=request.warmup_bars,
            )
            preflight = run_preflight(
                selection,
                PreflightSpec(
                    symbol=request.symbol,
                    timeframe=timeframe,
                    requested_start=request.start,
                    requested_end=request.end,
                    warmup_bars=request.warmup_bars,
                    max_candles=request.max_candles,
                    source_id=request.source_id,
                    policy_version=policy.version,
                ),
            )
            candles = selection.as_list()
        except Exception as error:
            return await self._reject(
                request,
                configuration,
                "data",
                f"data verification failed: {error}",
                hypothesis_fingerprint=hypothesis_fingerprint,
            )

        dataset_version = dataset_fingerprint(candles)
        if request.strategy not in default_registry:
            return await self._reject(
                request,
                configuration,
                "validation",
                f"unknown strategy {request.strategy!r}",
                hypothesis_fingerprint=hypothesis_fingerprint,
            )
        strategy_identity_record = strategy_identity(request.strategy)
        strategy_version = strategy_identity_record.version
        key = self.idempotency_key(
            config_fingerprint,
            dataset_version,
            strategy_version,
            request.client_idempotency_key,
            replay=request.replay,
        )
        if not request.replay:
            existing = await self.experiments.find_by_idempotency_key(key)
            if existing is not None:
                return ExperimentResult(experiment=existing, reused=True)

        parent_id: str | None = None
        if request.replay:
            existing = await self.experiments.find_by_idempotency_key(
                self.idempotency_key(
                    config_fingerprint,
                    dataset_version,
                    strategy_version,
                    request.client_idempotency_key,
                    replay=False,
                )
            )
            parent_id = existing.id if existing is not None else None

        environment = StrategyEnvironment(
            symbol=request.symbol,
            timeframe=timeframe.value,
            instruments=(request.symbol,),
            input_data=frozenset({"ohlcv"}),
            available_bars=len(candles),
        )
        try:
            prepare_strategy(request.strategy, request.parameters, environment)
        except (CapabilityError, ConfigError, TypeError, ValueError) as error:
            return await self._reject(
                request,
                configuration,
                "capability",
                str(error),
                hypothesis_fingerprint=hypothesis_fingerprint,
            )

        record = ExperimentRecord(
            strategy_name=request.strategy,
            strategy_version=strategy_version,
            symbol=request.symbol,
            timeframe=request.timeframe,
            period_start=request.start,
            period_end=request.end,
            initial_capital=request.initial_capital,
            accounting_currency=request.accounting_currency,
            configuration=configuration,
            configuration_fingerprint=config_fingerprint,
            idempotency_key=key,
            parent_experiment_id=parent_id,
            hypothesis_id=request.hypothesis_id,
            hypothesis_version=request.hypothesis_version,
            hypothesis_definition_fingerprint=hypothesis_fingerprint,
            status=DRAFT,
            notes=request.notes,
        )
        await self.experiments.save(record)
        await self.transition(record, VALIDATING)
        await self.transition(record, QUEUED)
        await self.transition(record, RUNNING)

        # 3. Execute through the existing runner, then persist the run.
        costs = BacktestCosts(
            fee_rate=request.fee_rate,
            spread_rate=request.spread_rate,
            slippage_rate=request.slippage_rate,
            latency_bars=request.latency_bars,
        ).scaled(request.cost_scale)
        risk = (
            RiskEngine(request.risk_limits.to_limits(), request.initial_capital)
            if request.risk_limits is not None
            else None
        )
        try:
            result = run_backtest(
                candles,
                symbol=request.symbol,
                timeframe=timeframe,
                strategy_name=request.strategy,
                costs=costs,
                initial_capital=request.initial_capital,
                parameters=request.parameters,
                allow_short=request.allow_short,
                risk=risk,
                mode=RunMode.RESEARCH,
                strategy_version=strategy_version,
            )
            run_record = await self.runs.save(result, notes=f"experiment {record.id}")
        except Exception as error:
            return await self._fail(record, "backtest", str(error))

        await self.transition(record, BACKTEST_COMPLETED)
        await self.experiments.link_backtest(
            record,
            run_record.id,
            dataset_version=run_record.dataset_version,
            engine_version=run_record.git_commit or LIBRARY_VERSION,
            random_seed=run_record.random_seed,
        )

        # 3b. Freeze the inputs and declared outputs that execution actually
        # knew. Historical runs have no row; new runs get exactly one.
        try:
            manifest_record = self._manifest_record(
                experiment=record,
                run=run_record,
                result=result,
                request=request,
                selection=selection,
                strategy=strategy_identity_record,
                costs=costs,
                ingestion=ingestion,
                policy=policy,
                preflight=preflight,
            )
            await self.manifests.create(manifest_record)
        except Exception as error:
            return await self._fail(
                record, "manifest", str(error), backtest_run=run_record
            )

        # 4. Evaluate the persisted run. A failure here never erases the run.
        await self.transition(record, EVALUATING)
        try:
            settings = request.evaluation
            config = EvaluationConfig().with_overrides(
                resamples=settings.resamples,
                confidence=settings.confidence,
                seed=settings.seed,
                min_trades_for_inference=settings.min_trades_for_inference,
                method_version=settings.method_version,
            )
            report = await EvaluationService(self.session, config).evaluate(run_record.id)
            payload = report.as_dict()
            generated_at: datetime | None = None
            if payload.get("generated_at"):
                generated_at = datetime.fromisoformat(str(payload["generated_at"]))
            report_record = await self.reports.save(
                EvaluationReportRecord(
                    experiment_id=record.id,
                    run_id=run_record.id,
                    report=payload,
                    report_digest=report.digest(),
                    config_fingerprint=report.config_fingerprint,
                    input_fingerprint=report.input_fingerprint,
                    method_version=report.method_version,
                    generated_at=generated_at,
                )
            )
        except Exception as error:
            return await self._fail(
                record, "evaluation", str(error), backtest_run=run_record
            )

        await self.experiments.link_evaluation(record, report_record.id)
        await self.transition(record, COMPLETED)
        return ExperimentResult(
            experiment=record,
            backtest_run=run_record,
            evaluation_report=payload,
            report_id=report_record.id,
        )

    async def register(self, request: ExperimentSubmission) -> ExperimentResult:
        """Validate and persist an experiment definition without executing it.

        Registration performs every governance and data-integrity gate that
        ``submit`` performs, but stops before the backtest runner, evaluation
        service, manifest creation or any execution. The persisted record has
        status ``REGISTERED`` and no linked run or evaluation report.
        """
        configuration = self.configuration_of(request)
        config_fingerprint = self.fingerprint(configuration)
        configuration["configuration_fingerprint"] = config_fingerprint

        # 0. Hypothesis binding.
        try:
            hypothesis_fingerprint = await self.resolve_hypothesis_binding(request)
        except ValueError as error:
            return await self._reject(
                request,
                configuration,
                "hypothesis",
                f"invalid hypothesis binding: {error}",
            )

        # 1. Interval policy, including warm-up.
        try:
            timeframe = Timeframe(request.timeframe)
            warmup_start = warmup_start_for(
                request.start, timeframe, request.warmup_bars
            )
            policy = enforce_development_interval(
                requested_start=request.start,
                requested_end=request.end,
                warmup_start=warmup_start if request.warmup_bars > 0 else None,
            )
        except ValueError as error:
            return await self._reject(
                request,
                configuration,
                "policy",
                f"data policy check failed: {error}",
                hypothesis_fingerprint=hypothesis_fingerprint,
            )

        # 2. Source, ingestion, selection, preflight.
        try:
            if request.source_id is None or not request.source_id.strip():
                raise SourceIdentityError(
                    "source_id is required; an experiment must pin one source"
                )
            if request.ingestion_id is None or not request.ingestion_id.strip():
                raise SourceIdentityError(
                    "ingestion_id is required; an experiment must pin one ingestion batch"
                )
            ingestion = await resolve_ingestion_identity(
                self.session,
                source_id=request.source_id,
                ingestion_id=request.ingestion_id,
                symbol=request.symbol,
                timeframe=timeframe,
                requested_start=warmup_start,
                requested_end=request.end,
            )
            selection = await load_experiment_selection(
                self.session,
                symbol=request.symbol,
                timeframe=timeframe,
                start=request.start,
                end=request.end,
                max_candles=request.max_candles,
                source_id=request.source_id,
                warmup_bars=request.warmup_bars,
            )
            preflight = run_preflight(
                selection,
                PreflightSpec(
                    symbol=request.symbol,
                    timeframe=timeframe,
                    requested_start=request.start,
                    requested_end=request.end,
                    warmup_bars=request.warmup_bars,
                    max_candles=request.max_candles,
                    source_id=request.source_id,
                    policy_version=policy.version,
                ),
            )
            candles = selection.as_list()
        except Exception as error:
            return await self._reject(
                request,
                configuration,
                "data",
                f"data verification failed: {error}",
                hypothesis_fingerprint=hypothesis_fingerprint,
            )

        if request.strategy not in default_registry:
            return await self._reject(
                request,
                configuration,
                "validation",
                f"unknown strategy {request.strategy!r}",
                hypothesis_fingerprint=hypothesis_fingerprint,
            )
        strategy_identity_record = strategy_identity(request.strategy)
        strategy_version = strategy_identity_record.version

        environment = StrategyEnvironment(
            symbol=request.symbol,
            timeframe=timeframe.value,
            instruments=(request.symbol,),
            input_data=frozenset({"ohlcv"}),
            available_bars=len(candles),
        )
        try:
            prepare_strategy(request.strategy, request.parameters, environment)
        except (CapabilityError, ConfigError, TypeError, ValueError) as error:
            return await self._reject(
                request,
                configuration,
                "capability",
                str(error),
                hypothesis_fingerprint=hypothesis_fingerprint,
            )

        dataset_version = dataset_fingerprint(candles)
        key = self.idempotency_key(
            config_fingerprint,
            dataset_version,
            strategy_version,
            request.client_idempotency_key,
            replay=request.replay,
        )
        if not request.replay:
            existing = await self.experiments.find_by_idempotency_key(key)
            if existing is not None:
                return ExperimentResult(experiment=existing, reused=True)

        parent_id: str | None = None
        if request.replay:
            existing = await self.experiments.find_by_idempotency_key(
                self.idempotency_key(
                    config_fingerprint,
                    dataset_version,
                    strategy_version,
                    request.client_idempotency_key,
                    replay=False,
                )
            )
            parent_id = existing.id if existing is not None else None

        record = ExperimentRecord(
            strategy_name=request.strategy,
            strategy_version=strategy_version,
            symbol=request.symbol,
            timeframe=request.timeframe,
            period_start=request.start,
            period_end=request.end,
            initial_capital=request.initial_capital,
            accounting_currency=request.accounting_currency,
            configuration=configuration,
            configuration_fingerprint=config_fingerprint,
            idempotency_key=key,
            parent_experiment_id=parent_id,
            hypothesis_id=request.hypothesis_id,
            hypothesis_version=request.hypothesis_version,
            hypothesis_definition_fingerprint=hypothesis_fingerprint,
            status=REGISTERED,
            notes=request.notes,
        )
        await self.experiments.save(record)
        return ExperimentResult(experiment=record)

    async def execute_registered(
        self, experiment_id: str, *, authorized: bool = False,
        authorization_reference: str | None = None,
    ) -> ExperimentResult:
        """Explicit execution path for a registered experiment.

        Deny-by-default: execution is refused unless ``authorized`` is True and
        the supplied authorization reference is accepted by the authorization
        gate. Even then, execution is not implemented in this stage.
        """
        if not authorized:
            raise PermissionError(
                "execution of a registered experiment requires explicit authorization"
            )
        gate = AuthorizationGate()
        decision = gate.authorize("development", authorization_reference)
        if not decision.allowed:
            raise PermissionError(
                f"execution not authorized: {decision.reason}"
            )
        raise NotImplementedError(
            "execution of registered experiments is not enabled in this stage"
        )

    async def submit_batch(
        self, requests: list[ExperimentSubmission]
    ) -> list[ExperimentBatchItem]:
        """Run bounded explicit submissions sequentially with failure isolation."""
        items: list[ExperimentBatchItem] = []
        for index, request in enumerate(requests):
            try:
                result = await self.submit(request)
            except Exception as error:  # one bad definition cannot stop the batch
                items.append(
                    ExperimentBatchItem(
                        index=index,
                        status=FAILED,
                        failure_stage="submission",
                        failure_reason=str(error),
                    )
                )
                continue
            items.append(
                ExperimentBatchItem(
                    index=index,
                    status=result.experiment.status,
                    experiment_id=result.experiment.id,
                    failure_stage=result.failure_stage,
                    failure_reason=result.failure_reason,
                )
            )
        return items
