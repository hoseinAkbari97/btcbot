from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from conftest import make_candle
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.backtest import BacktestRunRecord
from app.models.validation import ValidationFoldRecord
from app.repositories.market_data import MarketDataRepository
from app.schemas.market_data import Timeframe
from app.schemas.validation import ValidationPlanDefinition, WalkForwardConfig
from app.services.validation.authorization import AuthorizationGate, AuthorizationRecord
from app.services.validation.service import ValidationService, fold_role

START = datetime(2024, 1, 1, tzinfo=UTC)


class FixedProvider:
    def __init__(self, record: AuthorizationRecord) -> None:
        self.record = record

    def find(self, reference: str) -> AuthorizationRecord | None:
        return self.record if reference == self.record.reference else None


def make_definition(source_ids: tuple[str, ...]) -> ValidationPlanDefinition:
    return ValidationPlanDefinition.model_validate(
        {
            "symbol": "BTCUSDT",
            "timeframe": "5m",
            "dataset_fingerprint": "a" * 64,
            "source_ids": source_ids,
            "partitions": (
                {
                    "role": "development",
                    "start": START + timedelta(minutes=20),
                    "end": START + timedelta(minutes=110),
                    "context_start": START,
                },
            ),
            "strategy_name": "buy_and_hold",
            "strategy_version": "1",
            "configuration_fingerprint": "b" * 64,
            "initial_capital": Decimal("10000.00"),
            "fee_rate": Decimal("0.0004"),
            "spread_rate": Decimal("0.0001"),
            "slippage_rate": Decimal("0.0001"),
            "warmup_bars": 1,
            "created_at": START,
            "authorization_reference": "test-reference",
        }
    )


def make_config() -> WalkForwardConfig:
    return WalkForwardConfig(
        start=START,
        end=START + timedelta(minutes=110),
        train_seconds=20 * 60,
        test_seconds=60 * 60,
        step_seconds=60 * 60,
        max_folds=1,
    )


async def seed(db_session: AsyncSession) -> tuple[str, ...]:
    repository = MarketDataRepository(db_session)
    source, instrument = await repository.ensure_catalog(
        "source-a", "https://example.test/a", "BTCUSDT"
    )
    await repository.upsert_candles(
        [make_candle(minute, timeframe=Timeframe.M5) for minute in range(120)],
        source.id,
        instrument.id,
    )
    await db_session.flush()
    return (source.id,)


def test_fold_role_uses_most_restrictive_partition() -> None:
    assert fold_role([{"role": "development"}, {"role": "test"}]) == "test"
    assert fold_role([{"role": "oos"}, {"role": "development"}]) == "oos"


@pytest.mark.asyncio
async def test_default_gate_prepares_and_executes_nothing(
    db_session: AsyncSession,
) -> None:
    source_ids = await seed(db_session)
    service = ValidationService(db_session)
    plan = await service.create_plan(make_definition(source_ids))

    await service.prepare_folds(plan.plan_id, make_config())
    folds = (await service.repository.list_folds(plan.plan_id))
    assert len(folds) == 1
    assert folds[0].dataset_fingerprint == "unavailable"
    assert folds[0].execution_status == "not_authorized"

    outcome = await service.execute_fold(folds[0].id)
    assert outcome.state == "not_authorized"
    assert outcome.run_id is None
    assert await db_session.scalar(select(func.count()).select_from(BacktestRunRecord)) == 0


@pytest.mark.asyncio
async def test_explicitly_authorized_development_fold_executes_with_manifest(
    db_session: AsyncSession,
) -> None:
    source_ids = await seed(db_session)
    provider = FixedProvider(
        AuthorizationRecord(
            reference="test-reference",
            stage="stage3i-test",
            gate="gate1",
            status="active",
            roles=("development", "test"),
        )
    )
    service = ValidationService(db_session, AuthorizationGate([provider]))
    plan = await service.create_plan(make_definition(source_ids))
    await service.prepare_folds(plan.plan_id, make_config())
    fold = (await service.repository.list_folds(plan.plan_id))[0]
    assert fold.dataset_fingerprint != "unavailable"

    outcome = await service.execute_fold(fold.id)
    assert outcome.state == "executed", outcome.reason
    assert outcome.run_id is not None
    assert outcome.report_id is not None
    assert outcome.verification_status in {"verified", "partial"}

    stored = await db_session.get(ValidationFoldRecord, fold.id)
    assert stored is not None
    assert stored.run_id == outcome.run_id
    assert stored.report_id == outcome.report_id
