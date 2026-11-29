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
