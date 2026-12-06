"""Versioned, deny-by-default data-access policy.

The bounds here restate the governance intervals recorded in
``docs/STAGE3N_AUTHORIZED_DATA_INTERVAL.md`` and
``app.services.research.split_filter``:

- development: ``[2021-01-01T00:00:00Z, 2024-07-01T00:00:00Z)``
- reserved:    ``[2024-07-01T00:00:00Z, 2026-09-01T00:00:00Z)``

They are **not** a new research decision. The policy version is recorded with
every run so a later reviewer can see which boundary was enforced.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

#: Bump this whenever a bound or rule changes. It travels in the run manifest.
DATA_POLICY_VERSION = "3u.1"

DEVELOPMENT_START = datetime(2021, 1, 1, tzinfo=UTC)
DEVELOPMENT_END = datetime(2024, 7, 1, tzinfo=UTC)
RESERVED_START = datetime(2024, 7, 1, tzinfo=UTC)
RESERVED_END = datetime(2026, 9, 1, tzinfo=UTC)


class DataPolicyError(ValueError):
    """A requested interval is not authorized by the active policy."""


@dataclass(frozen=True)
class DataAccessPolicy:
    """One immutable set of authorized and reserved bounds."""

    version: str
    development_start: datetime
    development_end: datetime
    reserved_start: datetime
    reserved_end: datetime

    def __post_init__(self) -> None:
        if not self.version.strip():
            raise ValueError("data policy version must be non-empty")
        for label, value in (
            ("development_start", self.development_start),
            ("development_end", self.development_end),
            ("reserved_start", self.reserved_start),
            ("reserved_end", self.reserved_end),
        ):
            if value.tzinfo is None or value.utcoffset() is None:
                raise ValueError(f"{label} must be timezone-aware")
        if self.development_start >= self.development_end:
            raise ValueError("development interval must be non-empty")
        if self.development_end != self.reserved_start:
            raise ValueError("development and reserved intervals must meet exactly")
        if self.reserved_start >= self.reserved_end:
            raise ValueError("reserved interval must be non-empty")

    def check(
        self,
        *,
        requested_start: datetime,
        requested_end: datetime,
        warmup_start: datetime | None = None,
    ) -> None:
        """Reject any interval, or warm-up prefix, outside development.

        Every comparison is against the policy object, never against a caller
        supplied per-request flag. ``warmup_start`` is checked separately because
        a request can be fully inside development while its warm-up prefix
        reaches backwards across the authorized lower bound.
        """
        _require_aware("requested_start", requested_start)
        _require_aware("requested_end", requested_end)
        if requested_start >= requested_end:
            raise DataPolicyError("requested interval must be non-empty")
        if requested_start < self.development_start:
            raise DataPolicyError(
                "requested interval starts before the authorized development interval"
            )
        if requested_end > self.development_end:
            raise DataPolicyError(
                "requested interval ends after the authorized development interval"
            )
        if warmup_start is not None:
            _require_aware("warmup_start", warmup_start)
            if warmup_start < self.development_start:
                raise DataPolicyError(
                    "warm-up interval starts before the authorized development interval"
                )
            if warmup_start >= requested_start:
                raise DataPolicyError("warm-up must start before the evaluated interval")

    def as_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "development_start": self.development_start.isoformat(),
            "development_end": self.development_end.isoformat(),
            "reserved_start": self.reserved_start.isoformat(),
            "reserved_end": self.reserved_end.isoformat(),
        }


def _require_aware(label: str, value: datetime) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise DataPolicyError(f"{label} must be timezone-aware")


DEFAULT_DATA_ACCESS_POLICY = DataAccessPolicy(
    version=DATA_POLICY_VERSION,
    development_start=DEVELOPMENT_START,
    development_end=DEVELOPMENT_END,
    reserved_start=RESERVED_START,
    reserved_end=RESERVED_END,
)


def enforce_development_interval(
    *,
    requested_start: datetime,
    requested_end: datetime,
    warmup_start: datetime | None = None,
    policy: DataAccessPolicy | None = DEFAULT_DATA_ACCESS_POLICY,
) -> DataAccessPolicy:
    """Return the policy after checking the interval, or refuse when absent.

    ``policy=None`` is deliberately a failure, not a bypass: a caller that has no
    authoritative policy must not be interpreted as having an unrestricted one.
    """
    if policy is None:
        raise DataPolicyError("no authoritative data-access policy is configured")
    policy.check(
        requested_start=requested_start,
        requested_end=requested_end,
        warmup_start=warmup_start,
    )
    return policy


__all__ = [
    "DATA_POLICY_VERSION",
    "DEFAULT_DATA_ACCESS_POLICY",
    "DEVELOPMENT_END",
    "DEVELOPMENT_START",
    "RESERVED_END",
    "RESERVED_START",
    "DataAccessPolicy",
    "DataPolicyError",
    "enforce_development_interval",
]
