from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.schemas.validation import ValidationPlanDefinition
from app.services.validation.plans import (
    build_validation_plan,
    plan_payload,
    validation_plan_fingerprint,
    verify_plan_payload,
)

CREATED = datetime(2026, 1, 1, tzinfo=UTC)
START = datetime(2021, 1, 1, tzinfo=UTC)
DATASET_FINGERPRINT = "a" * 64
CONFIG_FINGERPRINT = "b" * 64


def definition(**overrides: object) -> ValidationPlanDefinition:
    values: dict[str, object] = {
        "symbol": "BTCUSDT",
        "timeframe": "15m",
        "dataset_fingerprint": DATASET_FINGERPRINT,
        "source_ids": ("binance",),
        "partitions": (
            {
                "role": "development",
                "start": START,
                "end": START + timedelta(days=30),
            },
            {
                "role": "validation",
                "start": START + timedelta(days=40),
                "end": START + timedelta(days=50),
            },
        ),
        "strategy_name": "candidate_b",
        "strategy_version": "1.0.0",
        "parameters": {"fast": 10, "slow": 20},
        "configuration_fingerprint": CONFIG_FINGERPRINT,
        "initial_capital": Decimal("1000.00"),
        "fee_rate": Decimal("0.0004"),
        "spread_rate": Decimal("0.0001"),
        "slippage_rate": Decimal("0.0001"),
        "created_at": CREATED,
    }
    values.update(overrides)
    return ValidationPlanDefinition.model_validate(values)


def test_plan_identity_is_deterministic_and_derived_from_fingerprint() -> None:
    first = build_validation_plan(definition())
    second = build_validation_plan(definition())

    assert first.plan_fingerprint == second.plan_fingerprint
    assert first.plan_id == "vp_" + first.plan_fingerprint[:32]
    assert first.schema_version == "3i.0"
    assert first.partitions[0].role == "development"
    assert first.partitions[1].role == "validation"


def test_lifecycle_fields_do_not_change_the_frozen_plan_identity() -> None:
    original = definition()
    changed = definition(
        created_at=CREATED + timedelta(days=1),
        authorization_reference="external-gate5",
        authorization_status="authorized",
    )
    assert validation_plan_fingerprint(original) == validation_plan_fingerprint(changed)


def test_scientific_inputs_change_the_plan_fingerprint() -> None:
    baseline = validation_plan_fingerprint(definition())
    changes = (
        {"strategy_version": "1.0.1"},
        {"fee_rate": Decimal("0.0005")},
        {"dataset_fingerprint": "c" * 64},
        {"parameters": {"fast": 11, "slow": 20}},
        {"source_ids": ("binance", "kraken")},
        {"latency_bars": 2},
    )
    for change in changes:
        assert validation_plan_fingerprint(definition(**change)) != baseline


def test_stored_payload_round_trips_to_the_same_fingerprint() -> None:
    plan = build_validation_plan(definition())
    payload = plan_payload(plan)
    assert verify_plan_payload(payload, plan.plan_fingerprint) is True
    assert verify_plan_payload({**payload, "fee_rate": "0.0009"}, plan.plan_fingerprint) is False
    assert verify_plan_payload({"schema_version": "3i.0"}, "0" * 64) is False


def test_plan_rejects_invalid_partitions_and_is_frozen() -> None:
    overlap = definition(
        partitions=(
            {
                "role": "development",
                "start": START,
                "end": START + timedelta(days=30),
            },
            {
                "role": "validation",
                "start": START + timedelta(days=20),
                "end": START + timedelta(days=40),
            },
        )
    )
    with pytest.raises(ValueError, match="invalid validation partitions"):
        build_validation_plan(overlap)

    plan = build_validation_plan(definition())
    with pytest.raises(ValidationError):
        plan.authorization_status = "authorized"
