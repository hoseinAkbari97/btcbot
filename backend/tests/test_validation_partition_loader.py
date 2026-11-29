from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from conftest import make_candle
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.market_data import MarketDataRepository
from app.schemas.market_data import Timeframe
from app.schemas.validation import (
    TemporalPartition,
    ValidationPlan,
    ValidationPlanDefinition,
)
from app.services.provenance.dataset import dataset_rows_identity
from app.services.validation.partition_loader import (
    PartitionIntegrityError,
    load_partition_selection,
    resolve_context_start,
)
from app.services.validation.plans import build_validation_plan

START = datetime(2024, 1, 1, tzinfo=UTC)


def make_partition(**overrides: object) -> TemporalPartition:
    values: dict[str, object] = {
        "role": "test",
        "start": START + timedelta(minutes=5),
        "end": START + timedelta(minutes=10),
        "context_start": START,
    }
    values.update(overrides)
    return TemporalPartition.model_validate(values)


def make_plan(partition: TemporalPartition, **overrides: object) -> ValidationPlan:
    values: dict[str, object] = {
        "symbol": "BTCUSDT",
        "timeframe": "5m",
        "dataset_fingerprint": "a" * 64,
        "source_ids": ("source-a",),
        "partitions": (partition,),
        "strategy_name": "candidate_b",
        "strategy_version": "1.0.0",
        "configuration_fingerprint": "b" * 64,
        "initial_capital": Decimal("1000.00"),
        "fee_rate": Decimal("0.0004"),
        "spread_rate": Decimal("0.0001"),
        "slippage_rate": Decimal("0.0001"),
        "warmup_bars": 1,
        "created_at": START,
    }
    values.update(overrides)
    return build_validation_plan(ValidationPlanDefinition.model_validate(values))


async def seed(
    db_session: AsyncSession, *, second_source: bool = False, count: int = 11
) -> tuple[str, ...]:
    repository = MarketDataRepository(db_session)
    source_a, instrument = await repository.ensure_catalog(
        "source-a", "https://example.test/a", "BTCUSDT"
    )
    await repository.upsert_candles(
        [make_candle(minute, timeframe=Timeframe.M5) for minute in range(count)],
        source_a.id,
        instrument.id,
    )
    identifiers = [source_a.id]
    if second_source:
        source_b, _ = await repository.ensure_catalog(
            "source-b", "https://example.test/b", "BTCUSDT"
        )
        await repository.upsert_candles(
            [make_candle(6, timeframe=Timeframe.M5, close="51000")],
            source_b.id,
            instrument.id,
        )
        identifiers.append(source_b.id)
    await db_session.flush()
    return tuple(identifiers)


@pytest.mark.asyncio
async def test_loader_keeps_warmup_out_of_evaluated_identity(
    db_session: AsyncSession,
) -> None:
    source_ids = await seed(db_session)
    partition = make_partition()
    plan = make_plan(partition, source_ids=source_ids)

    selection = await load_partition_selection(db_session, plan, partition)
    assert selection.context_count == 5
    assert len(selection.evaluated) == 5
    assert selection.evaluated[0].open_time.replace(tzinfo=UTC) == partition.start
    last = selection.evaluated[-1].open_time.replace(tzinfo=UTC)
    assert last == partition.end - timedelta(minutes=1)
    expected = dataset_rows_identity(
        list(zip(selection.evaluated, selection.evaluated_sources, strict=True)),
        symbol="BTCUSDT",
        timeframe=Timeframe.M5,
    )
    assert selection.identity.fingerprint == expected.fingerprint
    assert selection.as_dict()["context_candles"] == 5


@pytest.mark.asyncio
async def test_loader_rejects_fingerprint_mismatch_and_truncation(
    db_session: AsyncSession,
) -> None:
    source_ids = await seed(db_session, count=120)
    partition = make_partition()

    with pytest.raises(PartitionIntegrityError, match="fingerprint"):
        await load_partition_selection(
            db_session,
            make_plan(partition, source_ids=source_ids),
            partition,
            expected_fingerprint="c" * 64,
        )
    wide = make_partition(
        start=START + timedelta(minutes=100),
        end=START + timedelta(minutes=120),
        context_start=START,
    )
    with pytest.raises(PartitionIntegrityError, match="max_candles"):
        await load_partition_selection(
            db_session,
            make_plan(wide, source_ids=source_ids, warmup_bars=0, max_candles=100),
            wide,
        )


@pytest.mark.asyncio
async def test_loader_rejects_short_warmup_and_unpinned_duplicate_sources(
    db_session: AsyncSession,
) -> None:
    source_ids = await seed(db_session, second_source=True)
    short = make_partition(context_start=START + timedelta(minutes=4))
    plan = make_plan(short, source_ids=source_ids)
    with pytest.raises(PartitionIntegrityError, match="shorter than"):
        resolve_context_start(plan, short)

    both = make_plan(make_partition(), source_ids=source_ids)
    with pytest.raises(PartitionIntegrityError, match="duplicate open times"):
        await load_partition_selection(db_session, both, make_partition())


@pytest.mark.asyncio
async def test_loader_uses_only_pinned_source(db_session: AsyncSession) -> None:
    source_ids = await seed(db_session, second_source=True)
    partition = make_partition()
    selection = await load_partition_selection(
        db_session, make_plan(partition, source_ids=(source_ids[0],)), partition
    )
    assert selection.evaluated_sources == (source_ids[0],) * 5
    assert len(selection.evaluated) == 5
