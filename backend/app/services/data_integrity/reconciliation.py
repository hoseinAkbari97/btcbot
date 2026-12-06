"""Prove that persisted candles match a declared source population.

A plausible row count is not reconciliation. This module rebuilds the canonical
fingerprint from the rows actually stored for one pinned source and interval and
compares it with the fingerprint of the source population, together with the
count, the first/last open time and duplicate detection. The pass is bounded and
streaming: no candle list is materialized.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.market_data import MarketDataRepository
from app.schemas.market_data import CandleData, Timeframe
from app.services.provenance.dataset import DatasetFingerprintBuilder


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def _normalized(candle: CandleData) -> CandleData:
    """Stored candle times are UTC by contract; SQLite drops the offset on read.

    The canonical serializer keeps naive timestamps as written rather than
    inventing a timezone, so the stored side must be re-stamped before hashing or
    a correct population would never match its source fingerprint.
    """
    if candle.open_time.tzinfo is not None and candle.close_time.tzinfo is not None:
        return candle
    return candle.model_copy(
        update={
            "open_time": _as_utc(candle.open_time),
            "close_time": _as_utc(candle.close_time),
        }
    )


@dataclass(frozen=True)
class ReconciliationResult:
    """Outcome of comparing the stored population with the declared one."""

    status: str
    symbol: str
    timeframe: str
    source_ids: tuple[str, ...]
    expected_fingerprint: str
    observed_fingerprint: str
    expected_count: int
    observed_count: int
    expected_first: datetime | None
    observed_first: datetime | None
    expected_last: datetime | None
    observed_last: datetime | None
    duplicate_open_times: int
    mismatches: tuple[str, ...]

    @property
    def passed(self) -> bool:
        return self.status == "passed"

    def as_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "symbol": self.symbol,
            "timeframe": self.timeframe,
            "source_ids": list(self.source_ids),
            "expected_fingerprint": self.expected_fingerprint,
            "observed_fingerprint": self.observed_fingerprint,
            "expected_count": self.expected_count,
            "observed_count": self.observed_count,
            "expected_first": self.expected_first.isoformat() if self.expected_first else None,
            "observed_first": self.observed_first.isoformat() if self.observed_first else None,
            "expected_last": self.expected_last.isoformat() if self.expected_last else None,
            "observed_last": self.observed_last.isoformat() if self.observed_last else None,
            "duplicate_open_times": self.duplicate_open_times,
            "mismatches": list(self.mismatches),
        }


async def reconcile_candle_population(
    session: AsyncSession,
    *,
    symbol: str,
    timeframe: Timeframe,
    start: datetime,
    end: datetime,
    source_ids: tuple[str, ...],
    expected_fingerprint: str,
    expected_count: int,
    expected_first: datetime | None = None,
    expected_last: datetime | None = None,
    batch_size: int = 1_000,
) -> ReconciliationResult:
    """Recompute the stored fingerprint and report every difference.

    ``expected_count + 1`` rows are requested so an unexpected extra row is
    observed rather than silently clipped by the bound.
    """
    if batch_size < 1:
        raise ValueError("batch_size must be positive")
    if expected_count < 1:
        raise ValueError("expected_count must be positive")

    repository = MarketDataRepository(session)
    builder = DatasetFingerprintBuilder(symbol=symbol, timeframe=timeframe.value)
    observed = 0
    async for batch in repository.iter_candle_provenance_batches(
        symbol,
        timeframe,
        start,
        end,
        source_ids,
        batch_size=batch_size,
        max_rows=expected_count + 1,
    ):
        for candle, source_id in batch:
            builder.add(_normalized(candle), source_id)
            observed += 1
    identity = builder.build()

    observed_first = _as_utc(identity.first_open_time)
    observed_last = _as_utc(identity.last_open_time)
    expected_start = _as_utc(expected_first)
    expected_end = _as_utc(expected_last)

    mismatches: list[str] = []
    if identity.fingerprint != expected_fingerprint:
        mismatches.append("content fingerprint differs")
    if identity.candle_count != expected_count:
        mismatches.append(
            f"candle count differs: expected {expected_count}, observed {identity.candle_count}"
        )
    if expected_start is not None and observed_first != expected_start:
        mismatches.append(
            f"first open time differs: expected {expected_start}, observed {observed_first}"
        )
    if expected_end is not None and observed_last != expected_end:
        mismatches.append(
            f"last open time differs: expected {expected_end}, observed {observed_last}"
        )
    if identity.duplicate_open_times:
        mismatches.append(f"{identity.duplicate_open_times} duplicate open times in stored rows")

    return ReconciliationResult(
        status="passed" if not mismatches else "failed",
        symbol=symbol,
        timeframe=timeframe.value,
        source_ids=tuple(source_ids),
        expected_fingerprint=expected_fingerprint,
        observed_fingerprint=identity.fingerprint,
        expected_count=expected_count,
        observed_count=identity.candle_count,
        expected_first=expected_start,
        observed_first=observed_first,
        expected_last=expected_end,
        observed_last=observed_last,
        duplicate_open_times=identity.duplicate_open_times,
        mismatches=tuple(mismatches),
    )


__all__ = ["ReconciliationResult", "reconcile_candle_population"]
