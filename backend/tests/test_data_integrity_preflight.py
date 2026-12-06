"""Synthetic tests for the fail-closed candle preflight."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from conftest import make_candle

from app.schemas.market_data import CandleData, Timeframe
from app.services.backtest.runner import CandleSelection
from app.services.data_integrity.preflight import (
    CHECKS,
    PreflightError,
    PreflightSpec,
    run_preflight,
)
from app.services.provenance.dataset import dataset_identity

BASE = datetime(2024, 1, 1, tzinfo=UTC)
SOURCE = "source-a"
STEP = timedelta(minutes=5)


def selection(
    candles: list[CandleData],
    *,
    start: datetime = BASE,
    end: datetime | None = None,
    source_id: str = SOURCE,
) -> CandleSelection:
    evaluation = sum(1 for candle in candles if candle.open_time >= start)
    end = end or start + timedelta(seconds=5 * 60 * evaluation)
    identity = dataset_identity(
        candles, [source_id] * len(candles), symbol="BTCUSDT", timeframe=Timeframe.M5
    )
    warmup_count = len(candles) - evaluation
    return CandleSelection(
        candles=tuple(candles),
        source_ids=tuple(source_id for _ in candles),
        identity=identity,
        requested_start=start,
        requested_end=end,
        warmup_start=start,
        warmup_count=warmup_count,
        evaluation_count=evaluation,
        max_candles=len(candles),
    )


def spec(
    *,
    start: datetime = BASE,
    end: datetime | None = None,
    warmup_bars: int = 0,
    max_candles: int = 100,
    source_id: str = SOURCE,
) -> PreflightSpec:
    return PreflightSpec(
        symbol="BTCUSDT",
        timeframe=Timeframe.M5,
        requested_start=start,
        requested_end=end or start + timedelta(minutes=25),
        warmup_bars=warmup_bars,
        max_candles=max_candles,
        source_id=source_id,
        policy_version="3u.1",
    )


def series(count: int, *, first_minute: int = 0) -> list[CandleData]:
    return [make_candle(first_minute + index * 5) for index in range(count)]


def test_contiguous_closed_selection_passes() -> None:
    candles = series(5)
    report = run_preflight(selection(candles), spec())
    assert report.status == "passed"
    assert report.policy_version == "3u.1"
    assert report.evaluation_count == 5
    assert report.expected_evaluation_count == 5
    assert report.warmup_count == 0
    assert report.observed_total_count == 5
    assert report.duplicate_open_times == 0
    assert report.checks == CHECKS
    assert report.dataset_fingerprint == selection(candles).identity.fingerprint
    assert report.as_dict()["source_id"] == SOURCE


def test_warmup_prefix_is_counted_separately() -> None:
    candles = series(7)
    start = BASE + timedelta(minutes=10)
    report = run_preflight(
        selection(candles, start=start),
        spec(start=start, warmup_bars=2),
    )
    assert report.warmup_count == 2
    assert report.evaluation_count == 5
    assert report.expected_total_count == 7


def test_a_missing_interval_fails() -> None:
    candles = [make_candle(0), make_candle(5), make_candle(15), make_candle(20), make_candle(25)]
    with pytest.raises(PreflightError, match="missing 1 expected"):
        run_preflight(selection(candles), spec())


def test_a_truncated_tail_fails() -> None:
    with pytest.raises(PreflightError, match="at the end"):
        run_preflight(selection(series(4), end=BASE + timedelta(minutes=25)), spec())


def test_duplicate_open_times_fail() -> None:
    candles = [make_candle(0), make_candle(0), *series(3, first_minute=5)]
    with pytest.raises(PreflightError, match="duplicate"):
        run_preflight(selection(candles), spec())


def test_out_of_order_candles_fail() -> None:
    candles = [make_candle(0), make_candle(5), make_candle(10), make_candle(5), make_candle(15)]
    with pytest.raises(PreflightError, match="chronological"):
        run_preflight(selection(candles), spec())


def test_open_candles_fail() -> None:
    candles = series(5)
    candles[-1] = candles[-1].model_copy(update={"is_closed": False})
    with pytest.raises(PreflightError, match="not closed"):
        run_preflight(selection(candles), spec())


def test_a_second_source_fails() -> None:
    candles = series(5)
    loaded = selection(candles)
    mixed = CandleSelection(
        candles=loaded.candles,
        source_ids=(SOURCE, SOURCE, "other", SOURCE, SOURCE),
        identity=loaded.identity,
        requested_start=loaded.requested_start,
        requested_end=loaded.requested_end,
        warmup_start=loaded.warmup_start,
        warmup_count=0,
        evaluation_count=5,
        max_candles=5,
    )
    with pytest.raises(PreflightError, match="other than the pinned source"):
        run_preflight(mixed, spec())


def test_inconsistent_warmup_count_fails() -> None:
    loaded = selection(series(5))
    inconsistent = CandleSelection(
        candles=loaded.candles,
        source_ids=loaded.source_ids,
        identity=loaded.identity,
        requested_start=loaded.requested_start,
        requested_end=loaded.requested_end,
        warmup_start=loaded.warmup_start,
        warmup_count=2,
        evaluation_count=loaded.evaluation_count,
        max_candles=5,
    )
    with pytest.raises(PreflightError, match="warm-up count"):
        run_preflight(inconsistent, spec())


def test_evaluation_over_the_limit_fails() -> None:
    with pytest.raises(PreflightError, match="max_candles"):
        run_preflight(selection(series(5)), spec(max_candles=4))


def test_a_misaligned_interval_fails() -> None:
    with pytest.raises(PreflightError, match="aligned to the timeframe"):
        run_preflight(
            selection(series(3), end=BASE + timedelta(minutes=14)),
            spec(end=BASE + timedelta(minutes=14)),
        )


def test_a_selection_for_another_window_fails() -> None:
    with pytest.raises(PreflightError, match="requested start"):
        run_preflight(
            selection(series(5), start=BASE + timedelta(minutes=5)),
            spec(),
        )
