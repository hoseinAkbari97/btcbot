"""Pure partition-boundary checks for chronological validation.

Every evaluated interval is half-open: ``[start, end)``. Optional warm-up
context is also half-open, ``[context_start, start)``, and is never evaluated.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Literal

from app.schemas.validation import TemporalPartition

CandlePosition = Literal["before_context", "context", "evaluated", "after"]


def validate_partition_order(partitions: Sequence[TemporalPartition]) -> tuple[str, ...]:
    """Check ordering, overlap and warm-up reach without loading any candles."""
    if not partitions:
        return ("at least one partition is required",)
    issues: list[str] = []
    for index in range(1, len(partitions)):
        previous, current = partitions[index - 1], partitions[index]
        if current.start < previous.start:
            issues.append(f"partition {index} is not chronologically ordered")
        if current.start < previous.end:
            issues.append(f"partition {index} overlaps the preceding partition")
        if current.context_start is not None and current.context_start < previous.end:
            issues.append(
                f"partition {index} warm-up context reaches into an earlier partition"
            )
    return tuple(issues)


def partition_contains(
    outer: TemporalPartition, inner: TemporalPartition
) -> tuple[str, ...]:
    """Check that an inner fold window stays inside a frozen plan partition."""
    issues: list[str] = []
    if inner.role != outer.role:
        issues.append(f"role {inner.role!r} is not covered by plan role {outer.role!r}")
    if inner.start < outer.start or inner.end > outer.end:
        issues.append(f"fold window leaves plan partition {outer.role!r}")
    if inner.context_start is not None:
        if outer.context_start is None or inner.context_start < outer.context_start:
            issues.append(f"fold warm-up context leaves plan partition {outer.role!r}")
    return tuple(issues)


def find_missing_intervals(
    partitions: Sequence[TemporalPartition],
    *,
    expected_start: datetime | None = None,
    expected_end: datetime | None = None,
) -> tuple[tuple[datetime, datetime], ...]:
    """Return uncovered gaps inside an expected outer interval."""
    if not partitions:
        if (
            expected_start is not None
            and expected_end is not None
            and expected_start < expected_end
        ):
            return ((expected_start, expected_end),)
        return ()
    ordered = sorted(partitions, key=lambda item: item.start)
    gaps: list[tuple[datetime, datetime]] = []
    cursor = expected_start or ordered[0].start
    for partition in ordered:
        if partition.start > cursor:
            gaps.append((cursor, partition.start))
        cursor = max(cursor, partition.end)
    if expected_end is not None and cursor < expected_end:
        gaps.append((cursor, expected_end))
    return tuple(gaps)


def classify_candle_time(
    partition: TemporalPartition, open_time: datetime
) -> CandlePosition:
    """Classify one candle without allowing it to become evaluated by accident."""
    if open_time >= partition.end:
        return "after"
    if open_time >= partition.start:
        return "evaluated"
    if partition.context_start is not None and open_time >= partition.context_start:
        return "context"
    return "before_context"


def is_evaluated_candle(partition: TemporalPartition, open_time: datetime) -> bool:
    """True only for candles inside the evaluated half-open window."""
    return classify_candle_time(partition, open_time) == "evaluated"
