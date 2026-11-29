from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from app.schemas.validation import WalkForwardConfig
from app.services.validation.walk_forward import build_walk_forward_folds

START = datetime(2024, 1, 1, tzinfo=UTC)


def config(**overrides: object) -> WalkForwardConfig:
    values: dict[str, object] = {
        "start": START,
        "end": START + timedelta(seconds=4000),
        "train_seconds": 1000,
        "validation_seconds": 500,
        "test_seconds": 500,
        "step_seconds": 1000,
        "max_folds": 3,
    }
    values.update(overrides)
    return WalkForwardConfig.model_validate(values)


def test_expanding_windows_grow_training_and_advance_test() -> None:
    folds = build_walk_forward_folds(config())
    assert len(folds) == 3
    assert [fold.fold_index for fold in folds] == [0, 1, 2]

    first, second = folds[0], folds[1]
    assert first.partitions[0].start == START
    assert first.partitions[0].end == START + timedelta(seconds=1000)
    assert first.partitions[-1].start == START + timedelta(seconds=1500)
    assert second.partitions[0].start == START
    assert second.partitions[0].end == START + timedelta(seconds=2000)
    assert second.partitions[-1].start == START + timedelta(seconds=2500)


def test_rolling_windows_move_training_start() -> None:
    folds = build_walk_forward_folds(config(expanding=False))
    assert [fold.partitions[0].start for fold in folds] == [
        START,
        START + timedelta(seconds=1000),
        START + timedelta(seconds=2000),
    ]
    assert [fold.partitions[0].end for fold in folds] == [
        START + timedelta(seconds=1000),
        START + timedelta(seconds=2000),
        START + timedelta(seconds=3000),
    ]


def test_purge_and_embargo_are_recorded_and_applied() -> None:
    fold = build_walk_forward_folds(config(purge_seconds=100, embargo_seconds=50))[0]
    train, validation, test = fold.partitions
    assert (train.end - START).total_seconds() == 900
    assert (validation.start - START).total_seconds() == 1050
    assert (validation.end - START).total_seconds() == 1400
    assert (test.start - START).total_seconds() == 1550

    reasons = [item.reason for item in fold.excluded]
    assert reasons.count("purge") == 2
    assert reasons.count("embargo") == 2
    assert any("purge" in item for item in fold.warnings)
    assert any("embargo" in item for item in fold.warnings)


def test_warmup_context_is_recorded_but_not_evaluated() -> None:
    fold = build_walk_forward_folds(
        config(purge_seconds=100, embargo_seconds=50, warmup_context_seconds=200)
    )[0]
    validation, test = fold.partitions[1], fold.partitions[2]
    assert validation.context_start == validation.end - timedelta(seconds=500)
    assert test.context_start == validation.end
    context_items = [item for item in fold.excluded if item.reason == "warmup_context"]
    assert len(context_items) == 2
    assert all(item.end in {validation.start, test.start} for item in context_items)


def test_optional_validation_partition_and_max_folds_are_honoured() -> None:
    folds = build_walk_forward_folds(config(validation_seconds=None, max_folds=2))
    assert len(folds) == 2
    assert [item.role for item in folds[0].partitions] == ["development", "test"]


def test_invalid_step_and_insufficient_window_are_rejected() -> None:
    with pytest.raises(ValidationError, match="step must not overlap"):
        config(step_seconds=500, embargo_seconds=100)
    with pytest.raises(ValueError, match="no walk-forward fold"):
        build_walk_forward_folds(config(end=START + timedelta(seconds=1999)))


def test_walk_forward_config_is_frozen() -> None:
    value = config()
    with pytest.raises(ValidationError):
        value.step_seconds = 2000
