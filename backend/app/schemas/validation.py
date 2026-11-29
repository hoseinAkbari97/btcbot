"""Explicit schemas for Stage 3I temporal validation.

Timestamps are half-open UTC intervals: ``start`` is inclusive and ``end`` is
exclusive. ``context_start`` may supply earlier candles for indicator warm-up,
but never contributes to evaluated performance.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

PartitionRole = Literal["development", "validation", "test", "oos"]


class TemporalPartition(BaseModel):
    """One ordered, non-overlapping temporal partition in a validation plan."""

    model_config = ConfigDict(frozen=True)

    role: PartitionRole
    start: datetime = Field(..., description="Inclusive evaluated-window start (UTC)")
    end: datetime = Field(..., description="Exclusive evaluated-window end (UTC)")
    context_start: datetime | None = Field(
        default=None,
        description="Inclusive warm-up context start; context is never evaluated",
    )

    @field_validator("start", "end", "context_start")
    @classmethod
    def normalize_utc(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("partition timestamps must be timezone-aware")
        return value.astimezone(UTC)

    @model_validator(mode="after")
    def check_bounds(self) -> TemporalPartition:
        if self.start >= self.end:
            raise ValueError("partition start must be before end")
        if self.context_start is not None and self.context_start >= self.start:
            raise ValueError("warm-up context must end before the evaluated start")
        return self


class WalkForwardConfig(BaseModel):
    """Frozen chronological fold definition; no strategy family is assumed."""

    model_config = ConfigDict(frozen=True)

    start: datetime
    end: datetime
    train_seconds: int = Field(..., gt=0)
    validation_seconds: int | None = Field(default=None, gt=0)
    test_seconds: int = Field(..., gt=0)
    step_seconds: int = Field(..., gt=0)
    expanding: bool = True
    purge_seconds: int = Field(default=0, ge=0)
    embargo_seconds: int = Field(default=0, ge=0)
    warmup_context_seconds: int = Field(default=0, ge=0)
    max_folds: int = Field(default=20, ge=1, le=200)

    @field_validator("start", "end")
    @classmethod
    def normalize_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("walk-forward timestamps must be timezone-aware")
        return value.astimezone(UTC)

    @model_validator(mode="after")
    def check_bounds(self) -> WalkForwardConfig:
        if self.start >= self.end:
            raise ValueError("walk-forward start must be before end")
        if self.step_seconds < self.test_seconds + self.embargo_seconds:
            raise ValueError("step must not overlap a test window or its embargo")
        return self


class ExcludedInterval(BaseModel):
    """An explicitly recorded interval that is not evaluated performance."""

    model_config = ConfigDict(frozen=True)

    start: datetime
    end: datetime
    reason: Literal["purge", "embargo", "warmup_context"]

    @model_validator(mode="after")
    def check_bounds(self) -> ExcludedInterval:
        if self.start >= self.end:
            raise ValueError("excluded interval start must be before end")
        return self


class WalkForwardFold(BaseModel):
    """One independently auditable fold of a walk-forward plan."""

    model_config = ConfigDict(frozen=True)

    fold_index: int = Field(..., ge=0)
    partitions: tuple[TemporalPartition, ...]
    excluded: tuple[ExcludedInterval, ...]
    warnings: tuple[str, ...] = ()
