from datetime import UTC, datetime, timedelta

from app.schemas.validation import TemporalPartition
from app.services.validation.partitions import (
    classify_candle_time,
    find_missing_intervals,
    is_evaluated_candle,
    validate_partition_order,
)

DAY = timedelta(days=1)
START = datetime(2024, 1, 1, tzinfo=UTC)


def partition(role: str, start_offset: int, end_offset: int, context: int | None = None):
    return TemporalPartition.model_validate(
        {
            "role": role,
            "start": START + DAY * start_offset,
            "end": START + DAY * end_offset,
            "context_start": None if context is None else START + DAY * context,
        }
    )


def test_partition_order_accepts_gaps_and_rejects_empty_or_overlaps() -> None:
    assert validate_partition_order([]) == ("at least one partition is required",)
    ordered = [partition("development", 0, 10), partition("oos", 20, 30)]
    assert validate_partition_order(ordered) == ()

    issues = validate_partition_order([partition("development", 0, 10), partition("oos", 9, 20)])
    assert any("overlaps" in item for item in issues)

    reversed_order = [partition("oos", 20, 30), partition("development", 0, 10)]
    issues = validate_partition_order(reversed_order)
    assert any("chronologically ordered" in item for item in issues)


def test_partition_context_cannot_reach_into_an_earlier_partition() -> None:
    partitions = [partition("development", 0, 10), partition("validation", 20, 30, context=5)]
    assert any("warm-up context" in item for item in validate_partition_order(partitions))

    allowed = [partition("development", 0, 10), partition("validation", 20, 30, context=15)]
    assert validate_partition_order(allowed) == ()


def test_missing_intervals_include_outer_edges_and_internal_gaps() -> None:
    partitions = [partition("development", 1, 3), partition("validation", 5, 7)]
    gaps = find_missing_intervals(
        partitions, expected_start=START, expected_end=START + DAY * 10
    )
    assert gaps == (
        (START, START + DAY),
        (START + DAY * 3, START + DAY * 5),
        (START + DAY * 7, START + DAY * 10),
    )
    assert find_missing_intervals([partition("development", 0, 1)]) == ()


def test_half_open_boundaries_and_warmup_context_are_explicit() -> None:
    value = partition("development", 10, 20, context=5)
    assert classify_candle_time(value, START + DAY * 5) == "context"
    assert classify_candle_time(value, START + DAY * 9) == "context"
    assert classify_candle_time(value, START + DAY * 10) == "evaluated"
    assert classify_candle_time(value, START + DAY * 19) == "evaluated"
    assert classify_candle_time(value, START + DAY * 20) == "after"
    assert classify_candle_time(value, START + DAY * 4) == "before_context"
    assert is_evaluated_candle(value, START + DAY * 10) is True
    assert is_evaluated_candle(value, START + DAY * 9) is False
