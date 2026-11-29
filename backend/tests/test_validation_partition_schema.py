from datetime import UTC, datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.schemas.validation import TemporalPartition


def partition(**overrides: object) -> TemporalPartition:
    start = datetime(2024, 1, 1, tzinfo=UTC)
    values: dict[str, object] = {
        "role": "development",
        "start": start,
        "end": start + timedelta(days=30),
    }
    values.update(overrides)
    return TemporalPartition.model_validate(values)


def test_partition_normalizes_aware_timestamps_to_utc() -> None:
    offset = timezone(timedelta(hours=2))
    value = partition(
        start=datetime(2024, 1, 1, 2, tzinfo=offset),
        end=datetime(2024, 2, 1, 2, tzinfo=offset),
    )
    assert value.start == datetime(2024, 1, 1, tzinfo=UTC)
    assert value.end == datetime(2024, 2, 1, tzinfo=UTC)


def test_partition_rejects_naive_or_inverted_bounds() -> None:
    with pytest.raises(ValidationError, match="timezone-aware"):
        partition(start=datetime(2024, 1, 1))
    with pytest.raises(ValidationError, match="must be before"):
        partition(end=datetime(2023, 1, 1, tzinfo=UTC))


def test_context_start_is_optional_but_must_precede_evaluated_start() -> None:
    start = datetime(2024, 1, 1, tzinfo=UTC)
    earlier = start - timedelta(days=7)
    assert partition(context_start=earlier).context_start == earlier
    with pytest.raises(ValidationError, match="context must end before"):
        partition(context_start=start)


def test_partition_is_frozen() -> None:
    value = partition()
    with pytest.raises(ValidationError):
        value.role = "oos"
