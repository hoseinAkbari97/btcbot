"""Synthetic tests for the strict experiment candle loader."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from conftest import make_candle
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.market_data import MarketDataRepository
from app.schemas.market_data import Timeframe
from app.services.backtest.runner import (
    CandleLimitExceeded,
    CandleSelectionError,
    load_experiment_selection,
    warmup_start_for,
)

BASE = datetime(2024, 1, 1, tzinfo=UTC)


async def seed(
    session: AsyncSession,
    *,
    count: int,
    source_name: str = "selection-source",
    start_minute: int = 0,
) -> str:
    repository = MarketDataRepository(session)
    source, instrument = await repository.ensure_catalog(
        source_name, f"https://{source_name}.invalid", "BTCUSDT"
    )
    await repository.upsert_candles(
        [make_candle(start_minute + index * 5) for index in range(count)],
        source.id,
        instrument.id,
    )
    await session.flush()
    return source.id


async def test_interval_is_filtered_before_the_limit_is_applied(
    db_session: AsyncSession,
) -> None:
    source_id = await seed(db_session, count=120)
    with pytest.raises(CandleLimitExceeded, match="refusing to truncate"):
        await load_experiment_selection(
            db_session,
            symbol="BTCUSDT",
            timeframe=Timeframe.M5,
            start=BASE + timedelta(minutes=500),
            end=BASE + timedelta(minutes=600),
            max_candles=10,
            source_id=source_id,
            warmup_bars=0,
        )


async def test_an_exact_fit_is_not_treated_as_truncation(
    db_session: AsyncSession,
) -> None:
    source_id = await seed(db_session, count=10)
    selection = await load_experiment_selection(
        db_session,
        symbol="BTCUSDT",
        timeframe=Timeframe.M5,
        start=BASE,
        end=BASE + timedelta(minutes=50),
        max_candles=10,
        source_id=source_id,
        warmup_bars=0,
    )
    assert len(selection.candles) == 10
    assert selection.evaluation_count == 10
    assert selection.warmup_count == 0
    assert selection.source_ids == (source_id,) * 10


async def test_warmup_is_counted_separately_from_the_evaluation_limit(
    db_session: AsyncSession,
) -> None:
    source_id = await seed(db_session, count=11)
    start = BASE + timedelta(minutes=25)
    end = BASE + timedelta(minutes=45)
    selection = await load_experiment_selection(
        db_session,
        symbol="BTCUSDT",
        timeframe=Timeframe.M5,
        start=start,
        end=end,
        max_candles=4,
        source_id=source_id,
        warmup_bars=3,
    )
    assert selection.warmup_count == 3
    assert selection.evaluation_count == 4
    assert len(selection.candles) == 7
    assert selection.warmup_start == warmup_start_for(start, Timeframe.M5, 3)

    with pytest.raises(CandleLimitExceeded):
        await load_experiment_selection(
            db_session,
            symbol="BTCUSDT",
            timeframe=Timeframe.M5,
            start=start,
            end=end,
            max_candles=3,
            source_id=source_id,
            warmup_bars=3,
        )


async def test_only_the_pinned_source_is_selected(db_session: AsyncSession) -> None:
    source_a = await seed(db_session, count=5, source_name="selection-a")
    source_b = await seed(db_session, count=5, source_name="selection-b")
    selection = await load_experiment_selection(
        db_session,
        symbol="BTCUSDT",
        timeframe=Timeframe.M5,
        start=BASE,
        end=BASE + timedelta(minutes=25),
        max_candles=10,
        source_id=source_a,
        warmup_bars=0,
    )
    assert selection.source_ids == (source_a,) * 5
    assert source_b not in selection.source_ids


async def test_missing_source_is_refused(db_session: AsyncSession) -> None:
    with pytest.raises(CandleSelectionError, match="source_id"):
        await load_experiment_selection(
            db_session,
            symbol="BTCUSDT",
            timeframe=Timeframe.M5,
            start=BASE,
            end=BASE + timedelta(minutes=5),
            max_candles=10,
            source_id="   ",
            warmup_bars=0,
        )
