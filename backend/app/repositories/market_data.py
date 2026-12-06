from collections.abc import AsyncIterator, Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import Select, func, select, tuple_
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.market_data import Candle, DataSource, Instrument, Market
from app.schemas.market_data import CandleData, Timeframe

#: PostgreSQL caps a single statement at 32767 bind parameters (protocol limit,
#: not a configuration choice). A multi-week backfill is a few thousand rows and
#: exceeds it, and asyncpg reports only "the number of query arguments cannot
#: exceed 32767" with no hint that the batch size is the cause.
#:
#: The cost per row is *measured*, not derived from the column count: compiling
#: one 16-column candle insert binds 17 parameters, so dividing the limit by the
#: column count overshoots by a row and lands just over the cap. One spare is
#: carried as headroom on top of the measured figure.
_MAX_BIND_PARAMS = 32_767
_PARAMS_PER_ROW = 18


class MarketDataRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def ensure_catalog(
        self,
        provider_name: str,
        provider_url: str,
        symbol: str,
        *,
        provider_type: str = "exchange",
        metadata: dict[str, Any] | None = None,
    ) -> tuple[DataSource, Instrument]:
        source = await self.session.scalar(
            select(DataSource).where(DataSource.name == provider_name)
        )
        if source is None:
            source = DataSource(
                name=provider_name,
                provider_type=provider_type,
                base_url=provider_url,
                metadata_json=metadata or {"market_data_only": True},
            )
            self.session.add(source)

        market = await self.session.scalar(select(Market).where(Market.name == "binance_spot"))
        if market is None:
            market = Market(name="binance_spot", venue="Binance", market_type="spot")
            self.session.add(market)
            await self.session.flush()

        instrument = await self.session.scalar(
            select(Instrument).where(Instrument.market_id == market.id, Instrument.symbol == symbol)
        )
        if instrument is None:
            base_asset, quote_asset = self._split_symbol(symbol)
            instrument = Instrument(
                market_id=market.id,
                symbol=symbol,
                base_asset=base_asset,
                quote_asset=quote_asset,
            )
            self.session.add(instrument)
        await self.session.flush()
        return source, instrument

    async def upsert_candles(
        self,
        candles: list[CandleData],
        source_id: str,
        instrument_id: str,
    ) -> int:
        if not candles:
            return 0
        rows = [
            {
                "instrument_id": instrument_id,
                "source_id": source_id,
                **candle.model_dump(mode="python"),
                "timeframe": candle.timeframe.value,
            }
            for candle in candles
        ]
        # Chunked rather than one statement: a single INSERT this large exceeds
        # the protocol's 32767 bind-parameter ceiling, and the driver reports
        # that as an InterfaceError with no mention of batch size. Each chunk is
        # an independent upsert, so a partial failure leaves a prefix written --
        # and re-running is safe, since re-upserting is a no-op.
        chunk_size = max(1, _MAX_BIND_PARAMS // _PARAMS_PER_ROW)
        dialect = self.session.bind.dialect.name if self.session.bind else "postgresql"
        insert = sqlite_insert(Candle) if dialect == "sqlite" else postgres_insert(Candle)

        # A fresh statement per chunk, not one statement built up with repeated
        # .values() calls: SQLAlchemy's .values() is additive, so accumulating
        # chunks onto a single statement re-binds every earlier row each time
        # and the final execute still carries the whole set -- which is the
        # original limit, unchanged, just spread over more statements.
        conflict = {
            column: insert.excluded[column]
            for column in (
                "close_time",
                "open",
                "high",
                "low",
                "close",
                "volume",
                "quote_volume",
                "trade_count",
                "taker_buy_base_volume",
                "taker_buy_quote_volume",
                "is_closed",
            )
        }
        for start in range(0, len(rows), chunk_size):
            statement = insert.values(rows[start : start + chunk_size]).on_conflict_do_update(
                index_elements=["instrument_id", "source_id", "timeframe", "open_time"],
                set_=conflict,
            )
            await self.session.execute(statement)
        return len(rows)

    async def latest_open_time(
        self, instrument_id: str, timeframe: Timeframe
    ) -> datetime | None:
        """Newest stored bar for this instrument and timeframe, or None if empty.

        The scheduled ingestion path reads its resume point from here rather
        than remembering it in memory, which is what makes the job restartable:
        a fresh process re-reads the same answer and carries on. Filtering on
        ``instrument_id`` rather than the denormalized ``symbol`` column matters
        once more than one instrument exists, since ``symbol`` alone cannot
        distinguish the same ticker across venues.
        """
        result = await self.session.scalar(
            select(func.max(Candle.open_time)).where(
                Candle.instrument_id == instrument_id,
                Candle.timeframe == timeframe.value,
            )
        )
        return result if isinstance(result, datetime) else None

    async def list_candles(
        self,
        symbol: str,
        timeframe: Timeframe,
        start: datetime | None,
        end: datetime | None,
        limit: int,
        *,
        source_ids: Sequence[str] | None = None,
    ) -> list[Candle]:
        """Return a bounded chronological candle selection.

        Equal timestamps are possible across sources. Ordering therefore includes
        source and row id so the same stored rows always produce the same engine
        input. ``source_ids`` narrows a run to the sources that actually supplied
        it instead of silently mixing providers.
        """
        query: Select[tuple[Candle]] = select(Candle).where(
            Candle.symbol == symbol, Candle.timeframe == timeframe.value
        )
        if source_ids is not None:
            identifiers = tuple(source_ids)
            if not identifiers:
                return []
            query = query.where(Candle.source_id.in_(identifiers))
        if start:
            query = query.where(Candle.open_time >= start)
        if end:
            query = query.where(Candle.open_time < end)
        query = query.order_by(
            Candle.open_time.desc(), Candle.source_id.desc(), Candle.id.desc()
        ).limit(limit)
        candles = list((await self.session.scalars(query)).all())
        candles.reverse()
        return candles

    async def list_candles_ascending(
        self,
        symbol: str,
        timeframe: Timeframe,
        start: datetime,
        end: datetime,
        limit: int,
        *,
        source_ids: Sequence[str],
    ) -> list[Candle]:
        """Return the earliest bounded rows in deterministic ascending order.

        The experiment path uses this rather than :meth:`list_candles`: asking
        for the newest ``N`` rows and reversing them silently drops the earliest
        part of a requested window. Here the interval is applied first and the
        caller passes ``limit + 1`` so an over-limit window is detectable instead
        of being truncated.
        """
        identifiers = tuple(source_ids)
        if not identifiers:
            return []
        query: Select[tuple[Candle]] = (
            select(Candle)
            .where(
                Candle.symbol == symbol,
                Candle.timeframe == timeframe.value,
                Candle.source_id.in_(identifiers),
                Candle.open_time >= start,
                Candle.open_time < end,
            )
            .order_by(Candle.open_time.asc(), Candle.source_id.asc(), Candle.id.asc())
            .limit(limit)
        )
        return list((await self.session.scalars(query)).all())

    async def iter_candle_provenance_batches(
        self,
        symbol: str,
        timeframe: Timeframe,
        start: datetime | None,
        end: datetime | None,
        source_ids: Sequence[str],
        *,
        batch_size: int,
        max_rows: int,
    ) -> AsyncIterator[list[tuple[CandleData, str]]]:
        """Stream bounded, deterministic rows for dataset fingerprinting.

        A tuple keyset covers ``(open_time, source_id, id)`` because duplicate
        timestamps are legal across sources. ``max_rows`` is mandatory: a
        verifier can bound total work by the candle count recorded in the
        manifest instead of loading an unbounded history.
        """
        if batch_size < 1 or max_rows < 0:
            raise ValueError("batch_size must be positive and max_rows non-negative")
        identifiers = tuple(source_ids)
        if not identifiers or max_rows == 0:
            return
        cursor: tuple[datetime, str, str] | None = None
        emitted = 0
        while emitted < max_rows:
            query: Select[tuple[Candle]] = select(Candle).where(
                Candle.symbol == symbol,
                Candle.timeframe == timeframe.value,
                Candle.source_id.in_(identifiers),
            )
            if start:
                query = query.where(Candle.open_time >= start)
            if end:
                query = query.where(Candle.open_time < end)
            if cursor is not None:
                query = query.where(
                    tuple_(Candle.open_time, Candle.source_id, Candle.id) > cursor
                )
            query = query.order_by(
                Candle.open_time.asc(), Candle.source_id.asc(), Candle.id.asc()
            ).limit(min(batch_size, max_rows - emitted))
            rows = list((await self.session.scalars(query)).all())
            if not rows:
                return
            batch = [(self._candle_data(row), row.source_id) for row in rows]
            yield batch
            emitted += len(batch)
            last = rows[-1]
            cursor = (last.open_time, last.source_id, last.id)

    @staticmethod
    def _candle_data(row: Candle) -> CandleData:
        return CandleData(
            symbol=row.symbol,
            timeframe=Timeframe(row.timeframe),
            open_time=row.open_time,
            close_time=row.close_time,
            open=row.open,
            high=row.high,
            low=row.low,
            close=row.close,
            volume=row.volume,
            quote_volume=row.quote_volume,
            trade_count=row.trade_count,
            taker_buy_base_volume=row.taker_buy_base_volume,
            taker_buy_quote_volume=row.taker_buy_quote_volume,
            is_closed=row.is_closed,
        )

    @staticmethod
    def _split_symbol(symbol: str) -> tuple[str, str]:
        for quote in ("USDT", "USDC", "BTC", "ETH"):
            if symbol.endswith(quote):
                return symbol[: -len(quote)], quote
        raise ValueError(f"cannot infer base and quote assets from {symbol}")
