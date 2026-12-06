"""Fail-closed preflight over an already loaded candle selection.

The rules are deliberately stricter than the legacy runner:

- exactly one pinned source;
- every bar belongs to the requested symbol, timeframe and source;
- every bar is closed;
- timestamps are strictly chronological with no duplicate or missing bar;
- warm-up is an exact, separately counted prefix;
- evaluation candles stay within the configured limit;
- the whole selection has a canonical fingerprint.

A gap is always a failure here. The repository has no authoritative market-
closure calendar, so it cannot distinguish a legitimate closure from missing
data; the safe default is to refuse.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from app.schemas.market_data import Timeframe
from app.services.backtest.runner import CandleSelection, warmup_start_for


class PreflightError(ValueError):
    """The loaded selection cannot be proven fit for execution."""


def _as_utc(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def _steps(start: datetime, end: datetime, step: timedelta) -> int:
    seconds = (end - start).total_seconds()
    if seconds <= 0 or seconds % step.total_seconds() != 0:
        raise PreflightError("requested interval is not aligned to the timeframe")
    return int(seconds // step.total_seconds())


@dataclass(frozen=True)
class PreflightSpec:
    """The immutable request the selection must satisfy."""

    symbol: str
    timeframe: Timeframe
    requested_start: datetime
    requested_end: datetime
    warmup_bars: int
    max_candles: int
    source_id: str
    policy_version: str


@dataclass(frozen=True)
class PreflightReport:
    """What was checked and what the selection actually contained."""

    status: str
    policy_version: str
    symbol: str
    timeframe: str
    source_id: str
    requested_start: datetime
    requested_end: datetime
    warmup_start: datetime
    warmup_bars: int
    warmup_count: int
    evaluation_count: int
    expected_evaluation_count: int
    expected_total_count: int
    observed_total_count: int
    max_candles: int
    first_open_time: datetime | None
    last_open_time: datetime | None
    duplicate_open_times: int
    dataset_fingerprint: str
    fingerprint_version: str
    checks: tuple[str, ...]

    def as_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "policy_version": self.policy_version,
            "symbol": self.symbol,
            "timeframe": self.timeframe,
            "source_id": self.source_id,
            "requested_start": self.requested_start.isoformat(),
            "requested_end": self.requested_end.isoformat(),
            "warmup_start": self.warmup_start.isoformat(),
            "warmup_bars": self.warmup_bars,
            "warmup_count": self.warmup_count,
            "evaluation_count": self.evaluation_count,
            "expected_evaluation_count": self.expected_evaluation_count,
            "expected_total_count": self.expected_total_count,
            "observed_total_count": self.observed_total_count,
            "max_candles": self.max_candles,
            "first_open_time": (
                self.first_open_time.isoformat() if self.first_open_time else None
            ),
            "last_open_time": (
                self.last_open_time.isoformat() if self.last_open_time else None
            ),
            "duplicate_open_times": self.duplicate_open_times,
            "dataset_fingerprint": self.dataset_fingerprint,
            "fingerprint_version": self.fingerprint_version,
            "checks": list(self.checks),
        }


CHECKS = (
    "single_pinned_source",
    "symbol_and_timeframe_match",
    "candles_are_closed",
    "chronological_order",
    "no_duplicate_open_times",
    "no_missing_intervals",
    "exact_warmup_prefix",
    "evaluation_within_max_candles",
    "full_requested_interval",
    "canonical_consumed_fingerprint",
)


def run_preflight(selection: CandleSelection, spec: PreflightSpec) -> PreflightReport:
    """Validate the selection and return its immutable preflight report."""
    if spec.warmup_bars < 0:
        raise PreflightError("warmup_bars cannot be negative")
    if spec.max_candles < 2:
        raise PreflightError("max_candles must be at least 2")
    if not spec.source_id.strip():
        raise PreflightError("a single pinned source_id is required")
    if spec.requested_start >= spec.requested_end:
        raise PreflightError("requested interval must be non-empty")

    if selection.requested_start != spec.requested_start:
        raise PreflightError("selection does not describe the requested start")
    if selection.requested_end != spec.requested_end:
        raise PreflightError("selection does not describe the requested end")
    if selection.evaluation_count is None:
        raise PreflightError("selection did not record an evaluation count")
    if selection.identity.candle_count != len(selection.candles):
        raise PreflightError("dataset identity count does not match the selection")

    step = timedelta(seconds=spec.timeframe.seconds)
    warmup_start = warmup_start_for(
        spec.requested_start, spec.timeframe, spec.warmup_bars
    )
    expected_total = _steps(warmup_start, spec.requested_end, step)
    expected_evaluation = _steps(spec.requested_start, spec.requested_end, step)

    if not selection.candles:
        raise PreflightError("selection contains no candles")
    if any(source != spec.source_id for source in selection.source_ids):
        raise PreflightError("selection contains a source other than the pinned source")
    if set(selection.identity.source_ids) != {spec.source_id}:
        raise PreflightError("dataset identity does not name exactly the pinned source")

    previous: datetime | None = None
    duplicates = 0
    expected = warmup_start
    warmup_count = 0
    evaluation_count = 0
    first_open: datetime | None = None
    last_open: datetime | None = None

    for candle in selection.candles:
        if candle.symbol != spec.symbol:
            raise PreflightError("selection contains a candle for another symbol")
        if candle.timeframe != spec.timeframe:
            raise PreflightError("selection contains a candle for another timeframe")
        if not candle.is_closed:
            raise PreflightError("selection contains a candle that is not closed")

        open_time = _as_utc(candle.open_time)
        if previous is not None and open_time < previous:
            raise PreflightError("selection is not in chronological order")
        if previous is not None and open_time == previous:
            duplicates += 1
            raise PreflightError("selection contains duplicate open times")
        if open_time != expected:
            if open_time < expected:
                raise PreflightError("selection contains duplicate open times")
            missing = _steps(expected, open_time, step)
            raise PreflightError(
                f"selection is missing {missing} expected candle interval(s)"
            )

        if open_time < spec.requested_start:
            warmup_count += 1
        else:
            evaluation_count += 1
        first_open = first_open or open_time
        last_open = open_time
        previous = open_time
        expected += step

    if expected != spec.requested_end:
        missing = _steps(expected, spec.requested_end, step)
        raise PreflightError(
            f"selection is missing {missing} expected candle interval(s) at the end"
        )
    if selection.identity.duplicate_open_times != 0:
        raise PreflightError("dataset identity contains duplicate open times")
    if warmup_count != spec.warmup_bars:
        raise PreflightError(
            f"warm-up coverage is {warmup_count} bars, expected {spec.warmup_bars}"
        )
    if selection.warmup_count != warmup_count:
        raise PreflightError("selection warm-up count is inconsistent")
    if evaluation_count != selection.evaluation_count:
        raise PreflightError("selection evaluation count is inconsistent")
    if evaluation_count != expected_evaluation:
        raise PreflightError(
            f"evaluation count is {evaluation_count}, expected {expected_evaluation}"
        )
    if evaluation_count < 2:
        raise PreflightError("selection has fewer than two evaluation candles")
    if evaluation_count > spec.max_candles:
        raise PreflightError(
            "requested interval requires more evaluation candles than max_candles allows"
        )
    if len(selection.candles) != expected_total:
        raise PreflightError(
            f"selection has {len(selection.candles)} candles, expected {expected_total}"
        )

    return PreflightReport(
        status="passed",
        policy_version=spec.policy_version,
        symbol=spec.symbol,
        timeframe=spec.timeframe.value,
        source_id=spec.source_id,
        requested_start=spec.requested_start,
        requested_end=spec.requested_end,
        warmup_start=warmup_start,
        warmup_bars=spec.warmup_bars,
        warmup_count=warmup_count,
        evaluation_count=evaluation_count,
        expected_evaluation_count=expected_evaluation,
        expected_total_count=expected_total,
        observed_total_count=len(selection.candles),
        max_candles=spec.max_candles,
        first_open_time=first_open,
        last_open_time=last_open,
        duplicate_open_times=duplicates,
        dataset_fingerprint=selection.identity.fingerprint,
        fingerprint_version=selection.identity.version,
        checks=CHECKS,
    )


__all__ = [
    "CHECKS",
    "PreflightError",
    "PreflightReport",
    "PreflightSpec",
    "run_preflight",
]
