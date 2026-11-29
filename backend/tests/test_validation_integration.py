"""End-to-end leakage, provenance and partial-failure checks for Stage 3I."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from conftest import make_candle
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.backtest import BacktestRunRecord
from app.models.evaluation import EvaluationReportRecord
from app.models.market_data import Instrument
from app.models.provenance import RunManifestRecord
from app.models.validation import ValidationPlanRecord
from app.repositories.market_data import MarketDataRepository
from app.schemas.market_data import Timeframe
from app.schemas.validation import (
    TemporalPartition,
    ValidationPlanDefinition,
    WalkForwardConfig,
)
from app.services.backtest.costs import BacktestCosts
from app.services.backtest.engine import Trade
from app.services.backtest.runner import run_backtest
from app.services.provenance.manifest import manifest_digest
from app.services.validation.aggregation import aggregate_folds
from app.services.validation.authorization import AuthorizationGate, AuthorizationRecord
from app.services.validation.partition_loader import (
    load_partition_selection,
    validate_trade_boundaries,
)
from app.services.validation.plans import build_validation_plan
from app.services.validation.service import ValidationService

START = datetime(2024, 1, 1, tzinfo=UTC)
_COSTS = BacktestCosts(fee_rate=Decimal("0.0004"), spread_rate=Decimal("0.0001"))


class FixedProvider:
    def __init__(self, record: AuthorizationRecord) -> None:
        self.record = record

    def find(self, reference: str) -> AuthorizationRecord | None:
        return self.record if reference == self.record.reference else None


async def seed(db_session: AsyncSession, count: int = 20) -> tuple[str, ...]:
    repository = MarketDataRepository(db_session)
    source, instrument = await repository.ensure_catalog(
        "integration-source", "https://example.test/integration", "BTCUSDT"
    )
    await repository.upsert_candles(
        [make_candle(index * 5, timeframe=Timeframe.M5) for index in range(count)],
        source.id,
        instrument.id,
    )
    await db_session.flush()
    return (source.id,)


def partition(role: str, start_minute: int, end_minute: int) -> TemporalPartition:
    return TemporalPartition.model_validate(
        {
            "role": role,
            "start": START + timedelta(minutes=start_minute),
            "end": START + timedelta(minutes=end_minute),
            "context_start": None,
        }
    )


def definition(source_ids: tuple[str, ...]) -> ValidationPlanDefinition:
    return ValidationPlanDefinition.model_validate(
        {
            "symbol": "BTCUSDT",
            "timeframe": "5m",
            "dataset_fingerprint": "a" * 64,
            "source_ids": source_ids,
            "partitions": (
                partition("development", 0, 20),
                partition("test", 20, 80),
            ),
            "strategy_name": "buy_and_hold",
            "strategy_version": "1",
            "configuration_fingerprint": "b" * 64,
            "initial_capital": Decimal("10000.00"),
            "fee_rate": Decimal("0.0004"),
            "spread_rate": Decimal("0.0001"),
            "slippage_rate": Decimal("0.0001"),
            "warmup_bars": 0,
            "created_at": START,
        }
    )


def config(*, test_minutes: int = 60, max_folds: int = 1) -> WalkForwardConfig:
    return WalkForwardConfig(
        start=START,
        end=START + timedelta(minutes=80),
        train_seconds=20 * 60,
        test_seconds=test_minutes * 60,
        step_seconds=test_minutes * 60,
        max_folds=max_folds,
    )


def authorized_service(db_session: AsyncSession) -> ValidationService:
    provider = FixedProvider(
        AuthorizationRecord(
            reference="integration-auth",
            stage="stage3i-integration",
            gate="gate1",
            status="active",
            roles=("development", "test"),
        )
    )
    return ValidationService(db_session, AuthorizationGate([provider]))


def test_trade_with_signal_or_entry_at_boundary_is_rejected() -> None:
    window = partition("test", 20, 50)
    inside = START + timedelta(minutes=21)
    crossing = START + timedelta(minutes=50)
    late_exit = START + timedelta(minutes=51)

    clean = Trade(id=1, side="long", signal_time=inside, entry_time=inside, exit_time=inside)
    assert validate_trade_boundaries([clean], window) == ()

    crossed = Trade(
        id=2, side="long", signal_time=crossing, entry_time=inside, exit_time=inside
    )
    issues = validate_trade_boundaries([crossed], window)
    assert any("signal" in item for item in issues)

    exited_late = Trade(id=3, side="long", entry_time=inside, exit_time=late_exit)
    assert any("exit" in item for item in validate_trade_boundaries([exited_late], window))


@pytest.mark.asyncio
async def test_partition_scoped_run_cannot_liquidate_on_future_candles(
    db_session: AsyncSession,
) -> None:
    source_ids = await seed(db_session, count=30)
    plan = build_validation_plan(definition(source_ids))
    window = partition("test", 20, 80)
    selection = await load_partition_selection(db_session, plan, window)

    scoped = run_backtest(
        list(selection.evaluated),
        symbol=plan.symbol,
        timeframe=Timeframe.M5,
        strategy_name=plan.strategy_name,
        costs=_COSTS,
        initial_capital=plan.initial_capital,
    )
    assert validate_trade_boundaries(scoped.run.trades, window) == ()

    all_candles = [make_candle(index * 5, timeframe=Timeframe.M5) for index in range(30)]
    unscoped = run_backtest(
        all_candles,
        symbol=plan.symbol,
        timeframe=Timeframe.M5,
        strategy_name=plan.strategy_name,
        costs=_COSTS,
        initial_capital=plan.initial_capital,
    )
    assert validate_trade_boundaries(unscoped.run.trades, window)


@pytest.mark.asyncio
async def test_post_plan_dataset_change_fails_one_fold_and_blocks_pooling(
    db_session: AsyncSession,
) -> None:
    source_ids = await seed(db_session)
    service = authorized_service(db_session)
    frozen = definition(source_ids).model_copy(
        update={
            "authorization_reference": "integration-auth",
            "partitions": (
                partition("development", 0, 20),
                partition("test", 20, 50),
                partition("test", 50, 80),
            ),
        }
    )
    plan = await service.create_plan(frozen)
    await service.prepare_plan_partitions(plan.plan_id)
    folds = [
        fold
        for fold in await service.repository.list_folds(plan.plan_id)
        if any(item.get("role") == "test" for item in fold.partition["partitions"])
    ]
    assert len(folds) == 2

    repository = MarketDataRepository(db_session)
    instrument = (await db_session.scalars(select(Instrument))).first()
    assert instrument is not None
    changed = make_candle(25, timeframe=Timeframe.M5, close="51000")
    await repository.upsert_candles([changed], source_ids[0], instrument.id)
    await db_session.flush()

    outcomes = [await service.execute_fold(fold.id) for fold in folds]
    assert [item.state for item in outcomes] == ["failed", "executed"], [
        item.reason for item in outcomes
    ]
    assert "fingerprint" in (outcomes[0].reason or "")

    stored = await service.repository.list_folds(plan.plan_id)
    reports: dict[str, dict[str, object]] = {}
    for fold in stored:
        if fold.report_id:
            record = await db_session.get(EvaluationReportRecord, fold.report_id)
            if record is not None:
                reports[fold.report_id] = record.report
    aggregate = aggregate_folds(stored, reports)
    assert aggregate.failed_folds == 1
    assert aggregate.executed_folds == 1
    assert aggregate.pooled is None
    assert aggregate.pooling_blockers


@pytest.mark.asyncio
async def test_executed_fold_links_manifest_and_report_without_rewriting_plan(
    db_session: AsyncSession,
) -> None:
    source_ids = await seed(db_session)
    service = authorized_service(db_session)
    plan = await service.create_plan(
        definition(source_ids).model_copy(
            update={"authorization_reference": "integration-auth"}
        )
    )
    await service.prepare_folds(plan.plan_id, config())
    fold = (await service.repository.list_folds(plan.plan_id))[0]
    outcome = await service.execute_fold(fold.id)
    assert outcome.state == "executed", outcome.reason
    assert outcome.run_id and outcome.report_id

    stored_fold = await service.repository.list_folds(plan.plan_id)
    assert stored_fold[0].verification_status in {"verified", "partial"}
    assert await db_session.scalar(
        select(func.count()).select_from(RunManifestRecord).where(
            RunManifestRecord.run_id == outcome.run_id
        )
    ) == 1
    assert await db_session.scalar(
        select(func.count()).select_from(EvaluationReportRecord).where(
            EvaluationReportRecord.id == outcome.report_id
        )
    ) == 1
    assert await db_session.scalar(select(func.count()).select_from(BacktestRunRecord)) >= 1

    manifest = await db_session.scalar(
        select(RunManifestRecord).where(RunManifestRecord.run_id == outcome.run_id)
    )
    assert manifest is not None
    assert manifest_digest(manifest.manifest) == manifest.manifest_fingerprint
    assert manifest.manifest["market"]["plan_fingerprint"] == plan.plan_fingerprint

    stored_plan = await db_session.scalar(
        select(ValidationPlanRecord).where(ValidationPlanRecord.plan_id == plan.plan_id)
    )
    assert stored_plan is not None
    assert stored_plan.plan_fingerprint == plan.plan_fingerprint
    assert stored_plan.execution_state in {
        "development_execution_completed",
        "validation_execution_completed",
        "test_execution_completed",
    }
