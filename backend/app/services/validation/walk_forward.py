"""Deterministic, strategy-independent walk-forward fold generation.

Folds are built from real UTC timestamps. The builder never loads candles,
optimizes parameters, or evaluates a strategy; it only computes exact ordered
intervals and the observations excluded at each boundary.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from app.schemas.validation import (
    ExcludedInterval,
    PartitionRole,
    TemporalPartition,
    WalkForwardConfig,
    WalkForwardFold,
)

from .partitions import validate_partition_order


def _apply_boundaries(
    config: WalkForwardConfig,
    raw: list[tuple[PartitionRole, datetime, datetime]],
) -> tuple[list[TemporalPartition], list[ExcludedInterval]]:
    purge = timedelta(seconds=config.purge_seconds)
    embargo = timedelta(seconds=config.embargo_seconds)
    warmup = timedelta(seconds=config.warmup_context_seconds)
    excluded: list[ExcludedInterval] = []

    adjusted: list[tuple[PartitionRole, datetime, datetime]] = []
    for index, (role, start, end) in enumerate(raw):
        current_start, current_end = start, end
        if index > 0:
            previous_end = adjusted[-1][2]
            if config.purge_seconds:
                trimmed = previous_end - purge
                excluded.append(ExcludedInterval(start=trimmed, end=previous_end, reason="purge"))
                adjusted[-1] = (adjusted[-1][0], adjusted[-1][1], trimmed)
            if config.embargo_seconds:
                shifted = current_start + embargo
                excluded.append(
                    ExcludedInterval(
                        start=current_start, end=shifted, reason="embargo"
                    )
                )
                current_start = shifted
        adjusted.append((role, current_start, current_end))

    partitions: list[TemporalPartition] = []
    for index, (role, start, end) in enumerate(adjusted):
        context_start = None
        if config.warmup_context_seconds:
            floor = config.start if index == 0 else adjusted[index - 1][2]
            context_start = max(start - warmup, floor)
            if context_start >= start:
                context_start = None
            else:
                excluded.append(
                    ExcludedInterval(
                        start=context_start, end=start, reason="warmup_context"
                    )
                )
        partitions.append(
            TemporalPartition(
                role=role,
                start=start,
                end=end,
                context_start=context_start,
            )
        )
    return partitions, excluded


def build_walk_forward_folds(config: WalkForwardConfig) -> tuple[WalkForwardFold, ...]:
    """Return ordered folds with exact evaluated, excluded and context windows."""
    train = timedelta(seconds=config.train_seconds)
    validation = (
        timedelta(seconds=config.validation_seconds)
        if config.validation_seconds is not None
        else timedelta(0)
    )
    test = timedelta(seconds=config.test_seconds)
    step = timedelta(seconds=config.step_seconds)
    window = train + validation + test

    folds: list[WalkForwardFold] = []
    cursor = config.start
    while cursor + window <= config.end and len(folds) < config.max_folds:
        train_start = config.start if config.expanding else cursor
        train_end = cursor + train
        validation_start = train_end
        validation_end = validation_start + validation
        test_start = validation_end
        test_end = test_start + test
        raw: list[tuple[PartitionRole, datetime, datetime]] = [
            ("development", train_start, train_end)
        ]
        if config.validation_seconds is not None:
            raw.append(("validation", validation_start, validation_end))
        raw.append(("test", test_start, test_end))

        partitions, excluded = _apply_boundaries(config, raw)
        issues = validate_partition_order(partitions)
        if issues:
            raise ValueError("fold " + str(len(folds)) + ": " + "; ".join(issues))

        warnings: list[str] = []
        if config.warmup_context_seconds:
            warnings.append("warm-up context is recorded but never evaluated")
        if config.purge_seconds:
            warnings.append("purge intervals are excluded before boundaries")
        if config.embargo_seconds:
            warnings.append("embargo intervals are excluded after boundaries")
        folds.append(
            WalkForwardFold(
                fold_index=len(folds),
                partitions=tuple(partitions),
                excluded=tuple(excluded),
                warnings=tuple(warnings),
            )
        )
        cursor += step

    if not folds:
        raise ValueError("no walk-forward fold fits inside the configured window")
    return tuple(folds)
