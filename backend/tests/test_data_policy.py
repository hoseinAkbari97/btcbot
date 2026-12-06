"""Synthetic tests for the versioned data-access policy."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from app.services.data_integrity.policy import (
    DATA_POLICY_VERSION,
    DEFAULT_DATA_ACCESS_POLICY,
    DEVELOPMENT_END,
    DEVELOPMENT_START,
    RESERVED_START,
    DataAccessPolicy,
    DataPolicyError,
    enforce_development_interval,
)

START = datetime(2021, 1, 1, tzinfo=UTC)
END = datetime(2024, 1, 1, tzinfo=UTC)


def test_permitted_interval_passes_and_records_the_policy_version() -> None:
    policy = enforce_development_interval(
        requested_start=START, requested_end=END
    )
    assert policy.version == DATA_POLICY_VERSION
    assert policy.development_start == DEVELOPMENT_START
    assert policy.development_end == DEVELOPMENT_END
    assert policy.reserved_start == RESERVED_START


def test_interval_crossing_the_reserved_boundary_fails() -> None:
    with pytest.raises(DataPolicyError, match="ends after"):
        enforce_development_interval(
            requested_start=datetime(2024, 6, 1, tzinfo=UTC),
            requested_end=datetime(2024, 7, 1, 0, 0, 1, tzinfo=UTC),
        )


def test_interval_starting_before_development_fails() -> None:
    with pytest.raises(DataPolicyError, match="starts before"):
        enforce_development_interval(
            requested_start=datetime(2020, 12, 31, 23, tzinfo=UTC),
            requested_end=END,
        )


def test_warmup_crossing_the_lower_boundary_fails() -> None:
    with pytest.raises(DataPolicyError, match="warm-up interval starts before"):
        enforce_development_interval(
            requested_start=START,
            requested_end=END,
            warmup_start=datetime(2020, 12, 31, 23, tzinfo=UTC),
        )


def test_missing_policy_fails_closed() -> None:
    with pytest.raises(DataPolicyError, match="no authoritative"):
        enforce_development_interval(
            requested_start=START, requested_end=END, policy=None
        )


def test_naive_timestamps_are_refused() -> None:
    with pytest.raises(DataPolicyError, match="timezone-aware"):
        enforce_development_interval(
            requested_start=datetime(2021, 1, 1),
            requested_end=END,
        )


def test_policy_rejects_inconsistent_bounds() -> None:
    with pytest.raises(ValueError, match="meet exactly"):
        DataAccessPolicy(
            version="bad",
            development_start=START,
            development_end=datetime(2024, 6, 1, tzinfo=UTC),
            reserved_start=RESERVED_START,
            reserved_end=datetime(2026, 9, 1, tzinfo=UTC),
        )


def test_default_policy_is_consistent() -> None:
    assert DEFAULT_DATA_ACCESS_POLICY.development_end == RESERVED_START
    assert DEFAULT_DATA_ACCESS_POLICY.as_dict()["version"] == DATA_POLICY_VERSION
