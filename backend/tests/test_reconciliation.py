"""Synthetic reconciliation tests: stored rows versus a declared population.

The declared population is built from the same fixtures that are inserted, so a
pass means the comparison logic is wired to the actual stored rows, not merely
to an expected count.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.market_data import Candle
from app.repositories.market_data import MarketDataRepository
from app.schemas.market_data import CandleData, Timeframe
from app.services.data_integrity.reconciliation import reconcile_candle_population
from app.services.provenance.dataset import dataset_identity

START = datetime(2024, 1, 1, tzinfo=UTC)
END = START + timedelta(minutes=50)


def _candle(minute: int) -> CandleData:
    open_time = START + timedelta(minutes=minute)
    return CandleData(
        symbol="BTCUSDT",
        timeframe=Timeframe.M5,
        open_time=open_time,
        close_time=open_time + timedelta(minutes=5) - timedelta(milliseconds=1),
        open="100",
        high="101",
        low="99",
        close=str(100 + minute),
        volume="10",
        quote_volume="5000",
        trade_count=10,
        taker_buy_base_volume="5",
        taker_buy_quote_volume="2500",
        is_closed=True,
    )


CANDLES = [_candle(minute) for minute in range(0, 50, 5)]


async def _seed(db_session: AsyncSession) -> tuple[str, str]:
    repository = MarketDataRepository(db_session)
    source, instrument = await repository.ensure_catalog("fixture", "", "BTCUSDT")
    await repository.upsert_candles(CANDLES, source.id, instrument.id)
    await db_session.commit()
    return source.id, instrument.id


async def _reconcile(db_session: AsyncSession, source_id: str):
    identity = dataset_identity(CANDLES, [source_id] * len(CANDLES), symbol="BTCUSDT",
                                timeframe=Timeframe.M5)
    return await reconcile_candle_population(
        db_session,
        symbol="BTCUSDT",
        timeframe=Timeframe.M5,
        start=START,
        end=END,
        source_ids=(source_id,),
        expected_fingerprint=identity.fingerprint,
        expected_count=identity.candle_count,
        expected_first=identity.first_open_time,
        expected_last=identity.last_open_time,
    )


async def test_matching_population_passes(db_session: AsyncSession) -> None:
    source_id, _ = await _seed(db_session)

    result = await _reconcile(db_session, source_id)

    assert result.status == "passed"
    assert result.observed_count == 10
    assert result.mismatches == ()


async def test_changed_value_changes_the_fingerprint(db_session: AsyncSession) -> None:
    source_id, _ = await _seed(db_session)
    await db_session.execute(
        update(Candle)
        .where(Candle.source_id == source_id, Candle.open_time == START + timedelta(minutes=15))
        .values(close="999")
    )
    await db_session.commit()

    result = await _reconcile(db_session, source_id)

    assert result.status == "failed"
    assert "content fingerprint differs" in result.mismatches


async def test_missing_row_fails(db_session: AsyncSession) -> None:
    source_id, _ = await _seed(db_session)
    candle = await db_session.scalar(
        select(Candle).where(Candle.open_time == START + timedelta(minutes=20))
    )
    assert candle is not None
    await db_session.delete(candle)
    await db_session.commit()

    result = await _reconcile(db_session, source_id)

    assert result.status == "failed"
    assert result.observed_count == 9


async def test_extra_row_fails(db_session: AsyncSession) -> None:
    source_id, instrument_id = await _seed(db_session)
    repository = MarketDataRepository(db_session)
    await repository.upsert_candles([_candle(2)], source_id, instrument_id)
    await db_session.commit()

    result = await _reconcile(db_session, source_id)

    assert result.status == "failed"
    assert result.observed_count == 11


async def test_other_source_rows_are_not_counted(db_session: AsyncSession) -> None:
    source_id, instrument_id = await _seed(db_session)
    repository = MarketDataRepository(db_session)
    other, _ = await repository.ensure_catalog("other", "", "BTCUSDT")
    await repository.upsert_candles([_candle(45)], other.id, instrument_id)
    await db_session.commit()

    result = await _reconcile(db_session, source_id)

    assert result.status == "passed"
    assert result.observed_count == 10
