"""Strict, partition-scoped candle loading for temporal validation.

A run is allowed to consume exactly one evaluated partition. Earlier candles may
be loaded only as declared warm-up context, are never part of the evaluated
dataset identity, and are reported separately. Any truncation, duplicate source
row, out-of-window row, or fingerprint mismatch is a hard failure.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.market_data import MarketDataRepository
from app.schemas.market_data import CandleData, Timeframe
from app.schemas.validation import TemporalPartition, ValidationPlan
from app.services.backtest.engine import Trade
from app.services.provenance.dataset import DatasetIdentity, dataset_rows_identity

from .partitions import classify_candle_time

#: Bounded streaming batch; total rows remain bounded by the plan's max_candles.
BATCH_SIZE = 5_000


def _as_utc(value: datetime) -> datetime:
    """SQLite drops tzinfo on read; stored candle times are UTC by contract."""
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


class PartitionIntegrityError(ValueError):
    """The selected candles do not match the assigned partition."""


@dataclass(frozen=True)
class PartitionSelection:
    """Exact candles a partition run may consume and the excluded context."""

    evaluated: tuple[CandleData, ...]
    evaluated_sources: tuple[str, ...]
    context_count: int
    context_start: datetime | None
    identity: DatasetIdentity

    def as_dict(self) -> dict[str, object]:
        return {
            "context_start": self.context_start.isoformat() if self.context_start else None,
            "context_candles": self.context_count,
            "evaluated_candles": len(self.evaluated),
            "evaluated_first_open": (
                self.evaluated[0].open_time.isoformat() if self.evaluated else None
            ),
            "evaluated_last_open": (
                self.evaluated[-1].open_time.isoformat() if self.evaluated else None
            ),
            "dataset_fingerprint": self.identity.fingerprint,
        }


def resolve_context_start(
    plan: ValidationPlan, partition: TemporalPartition
) -> datetime | None:
    """Honour an explicit context start, or derive it from configured warm-up."""
    timeframe = Timeframe(plan.timeframe)
    required = plan.warmup_bars * timeframe.seconds
    if required <= 0:
        return partition.context_start
    derived = partition.start - timedelta(seconds=required)
    if partition.context_start is None:
        return derived
    if partition.context_start > derived:
        raise PartitionIntegrityError(
            "warm-up context is shorter than the plan's declared warmup_bars"
        )
    return partition.context_start


async def load_partition_selection(
    session: AsyncSession,
    plan: ValidationPlan,
    partition: TemporalPartition,
    *,
    expected_fingerprint: str | None = None,
) -> PartitionSelection:
    """Load and verify the exact candles assigned to one evaluated partition."""
    context_start = resolve_context_start(plan, partition)
    window = (
        partition.model_copy(update={"context_start": context_start})
        if context_start is not None and context_start != partition.context_start
        else partition
    )
    load_start = context_start if context_start is not None else partition.start
    repository = MarketDataRepository(session)
    timeframe = Timeframe(plan.timeframe)

    rows: list[tuple[CandleData, str]] = []
    async for batch in repository.iter_candle_provenance_batches(
        plan.symbol,
        timeframe,
        load_start,
        partition.end,
        plan.source_ids,
        batch_size=min(BATCH_SIZE, max(1, plan.max_candles + 1)),
        max_rows=plan.max_candles + 1,
    ):
        rows.extend(batch)

    if len(rows) > plan.max_candles:
        raise PartitionIntegrityError(
            "partition selection exceeds max_candles; refusing truncated window"
        )

    evaluated: list[tuple[CandleData, str]] = []
    context_count = 0
    previous_open = None
    seen_source_rows: set[tuple[datetime, str]] = set()
    for candle, source_id in rows:
        open_time = _as_utc(candle.open_time)
        position = classify_candle_time(window, open_time)
        if position == "after" or position == "before_context":
            raise PartitionIntegrityError("candle outside the assigned partition window")
        if open_time < load_start or open_time >= partition.end:
            raise PartitionIntegrityError("candle outside the assigned partition window")
        if source_id not in plan.source_ids:
            raise PartitionIntegrityError("candle came from a source not pinned by the plan")
        if previous_open is not None and open_time < previous_open:
            raise PartitionIntegrityError("candles are not in chronological order")
        key = (open_time, source_id)
        if key in seen_source_rows:
            raise PartitionIntegrityError("duplicate candle for one source and open_time")
        seen_source_rows.add(key)
        previous_open = open_time
        if position == "evaluated":
            evaluated.append((candle, source_id))
        else:
            context_count += 1

    if context_start is not None and context_count < plan.warmup_bars:
        raise PartitionIntegrityError(
            "fewer warm-up candles than the plan's declared warmup_bars"
        )
    if len(evaluated) < 2:
        raise PartitionIntegrityError("partition has fewer than two evaluated candles")

    identity = dataset_rows_identity(evaluated, symbol=plan.symbol, timeframe=timeframe)
    if identity.duplicate_open_times:
        raise PartitionIntegrityError("evaluated candles contain duplicate open times")
    if expected_fingerprint is not None and identity.fingerprint != expected_fingerprint:
        raise PartitionIntegrityError(
            "evaluated dataset fingerprint does not match the recorded fold identity"
        )

    return PartitionSelection(
        evaluated=tuple(candle for candle, _ in evaluated),
        evaluated_sources=tuple(source for _, source in evaluated),
        context_count=context_count,
        context_start=context_start,
        identity=identity,
    )


def validate_trade_boundaries(
    trades: Sequence[Trade], partition: TemporalPartition
) -> tuple[str, ...]:
    """Reject any trade whose signal, entry or exit crosses the partition end.

    Exits are checked too: an exit at or after the exclusive end would use a
    candle that this partition run was never allowed to see.
    """
    issues: list[str] = []
    for index, trade in enumerate(trades):
        signal_time = _as_utc(trade.signal_time) if trade.signal_time else None
        entry_time = _as_utc(trade.entry_time)
        exit_time = _as_utc(trade.exit_time)
        for label, value in (
            ("signal", signal_time),
            ("entry", entry_time),
            ("exit", exit_time),
        ):
            if value is None:
                continue
            if value < partition.start or value >= partition.end:
                issues.append(f"trade {index} {label} at {value.isoformat()} crosses the partition")
    return tuple(issues)
