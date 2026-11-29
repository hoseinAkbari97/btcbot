"""Explicit schemas for Stage 3I temporal validation.

Timestamps are half-open UTC intervals: ``start`` is inclusive and ``end`` is
exclusive. ``context_start`` may supply earlier candles for indicator warm-up,
but never contributes to evaluated performance.
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

PartitionRole = Literal["development", "validation", "test", "oos"]
PlanAuthorizationStatus = Literal[
    "unavailable", "not_authorized", "authorized", "revoked", "invalid"
]
PlanExecutionState = Literal[
    "plan_created",
    "development_execution_completed",
    "validation_execution_completed",
    "oos_authorized",
    "oos_execution_completed",
    "oos_result_verified",
]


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


class ValidationPlanDefinition(BaseModel):
    """Immutable identity of a temporal validation plan, before fingerprinting."""

    model_config = ConfigDict(frozen=True)

    schema_version: str = "3i.0"
    symbol: str = Field(..., min_length=6, max_length=20)
    timeframe: str = Field(..., min_length=1, max_length=10)
    dataset_fingerprint: str = Field(..., pattern=r"^[0-9a-f]{64}$")
    source_ids: tuple[str, ...] = Field(..., min_length=1)
    partitions: tuple[TemporalPartition, ...] = Field(..., min_length=1)
    strategy_name: str = Field(..., min_length=1, max_length=80)
    strategy_version: str = Field(..., min_length=1, max_length=80)
    strategy_contract_version: str = Field(default="3c.0")
    parameters: dict[str, Any] = Field(default_factory=dict)
    configuration_fingerprint: str = Field(..., pattern=r"^[0-9a-f]{64}$")
    initial_capital: Decimal = Field(..., gt=0)
    accounting_currency: str = Field(default="USDT", min_length=3, max_length=10)
    fee_rate: Decimal = Field(..., ge=0)
    spread_rate: Decimal = Field(..., ge=0)
    slippage_rate: Decimal = Field(..., ge=0)
    latency_bars: int = Field(default=1, ge=1, le=10)
    cost_scale: Decimal = Field(default=Decimal("1"), gt=0)
    allow_short: bool = False
    max_candles: int = Field(default=5000, ge=100, le=100_000)
    warmup_bars: int = Field(default=0, ge=0)
    accounting_model_version: str | None = None
    engine_version: str | None = None
    evaluation_method_version: str = Field(default="3d.1", min_length=1)
    authorization_reference: str | None = Field(default=None, max_length=128)
    authorization_status: PlanAuthorizationStatus = "unavailable"
    created_at: datetime

    @field_validator("created_at")
    @classmethod
    def normalize_created_at(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("created_at must be timezone-aware")
        return value.astimezone(UTC)

    @field_validator("source_ids")
    @classmethod
    def clean_source_ids(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if any(not item.strip() for item in value):
            raise ValueError("source_ids must contain non-empty identifiers")
        if len(set(value)) != len(value):
            raise ValueError("source_ids must be unique")
        return value

    @field_validator("symbol")
    @classmethod
    def normalize_symbol(cls, value: str) -> str:
        return value.replace("/", "").upper()


class ValidationPlan(ValidationPlanDefinition):
    """A fingerprinted plan whose identity cannot change after creation."""

    plan_id: str = Field(..., pattern=r"^vp_[0-9a-f]{32}$")
    plan_fingerprint: str = Field(..., pattern=r"^[0-9a-f]{64}$")
