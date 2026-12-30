"""Stage 3BB independent adversarial re-audit of the Stage 3BA remediation.

All fixtures are independently constructed deterministic synthetic candles.
No historical OHLCV row, development/validation dataset, quarantine row, or
untouched-test row is read or evaluated.  The suite exercises the public and
internal trust-boundary interfaces and records both preserved protections and
any unresolved provenance/trust issue found by the audit.
"""

from __future__ import annotations

import copy
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from _stage3bb_independent_fixtures import (
    H4,
    Q,
    q6,
    synthetic_period,
)

from app.schemas.market_data import CandleData, Timeframe
from app.services.backtest.stage3as.integrity import (
    _assert_finite_json,
    _assert_finite_float_or_none,
    _close_float,
    _require_float_or_none,
    canonical_decimal_string,
    validate_source_artifact,
)

ZERO = Decimal("0")
START_DEV = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def base_dev() -> tuple[list[CandleData], dict[str, Any]]:
    return synthetic_period("development")


@pytest.fixture(scope="module")
def base_val() -> tuple[list[CandleData], dict[str, Any]]:
    return synthetic_period("validation")


@pytest.fixture(scope="module")
def crash_dev() -> tuple[list[CandleData], dict[str, Any]]:
    return synthetic_period("development", crash_bar=260, crash_divisor=6)


@pytest.fixture(scope="module")
def flat_val() -> tuple[list[CandleData], dict[str, Any]]:
    return synthetic_period("validation", flat=True)


def clean_dev(
    base_dev: tuple[list[CandleData], dict[str, Any]],
) -> tuple[list[CandleData], dict[str, Any]]:
    candles, artifact = base_dev
    return list(candles), copy.deepcopy(artifact)


# ---------------------------------------------------------------------------
# F1 - independently constructed non-finite and unusual numeric attacks
# ---------------------------------------------------------------------------


def test_stage3bb_f1_close_float_rejects_nonfinite_booleans_and_subclasses() -> None:
    class IntSubclass(int):
        pass

    class FloatSubclass(float):
        pass

    bad_observations: list[object] = [
        float("nan"),
        float("inf"),
        float("-inf"),
        True,
        False,
        Decimal("1.0"),
        IntSubclass(1),
        FloatSubclass(1.0),
        "1.0",
        None,
    ]
    for observed in bad_observations:
        with pytest.raises(ValueError):
            _close_float(observed, 1.0, field_name="audit.observed")

    bad_expectations: list[object] = [
        float("nan"),
        float("inf"),
        float("-inf"),
        True,
        Decimal("1.0"),
        FloatSubclass(1.0),
        "1.0",
        None,
    ]
    for expected in bad_expectations:
        with pytest.raises((ValueError, TypeError)):
            _close_float(1.0, expected, field_name="audit.expected")  # type: ignore[arg-type]

    # Finite boundary values are accepted only when they equal the expected
    # finite value; arithmetic that overflows to infinity must never pass.
    _close_float(5e-324, 5e-324, field_name="audit.tiny")
    _close_float(1.7976931348623157e308, 1.7976931348623157e308, field_name="audit.huge")
    with pytest.raises(ValueError):
        _close_float(1e308, -1e308, field_name="audit.overflow_difference")
    with pytest.raises((ValueError, OverflowError)):
        _close_float(10**400, 0.0, field_name="audit.overflow_int")
    with pytest.raises(ValueError):
        _close_float(1e-6, 0.0, field_name="audit.tolerance")


def test_stage3bb_f1_exact_json_finiteness_walker_rejects_coercions() -> None:
    class FloatSubclass(float):
        pass

    class DictSubclass(dict):
        pass

    too_deep: object = 1
    for _ in range(130):
        too_deep = [too_deep]
    for bad in (
        float("nan"),
        float("inf"),
        float("-inf"),
        [1, {"nested": [float("nan")]}],
        {"a": {"b": float("inf")}},
        FloatSubclass(1.0),
        Decimal("1.0"),
        (1, 2),
        DictSubclass({"a": 1}),
        {1: "non-string-key"},
        {"too_deep": too_deep},
    ):
        with pytest.raises(ValueError):
            _assert_finite_json(bad, path="audit")

    # Exact JSON scalars/containers remain accepted.
    _assert_finite_json(
        {"ok": [None, True, False, 0, 1, "x", 1.5, {"nested": []}]},
        path="audit",
    )


def test_stage3bb_f1_decimal_and_optional_float_helpers_reject_nonfinite() -> None:
    for bad in (
        float("nan"),
        float("inf"),
        float("-inf"),
        True,
        Decimal("NaN"),
        Decimal("sNaN"),
        Decimal("Infinity"),
        Decimal("-Infinity"),
        "NaN",
        "Infinity",
        "-Infinity",
        "sNaN",
    ):
        with pytest.raises(ValueError):
            canonical_decimal_string(bad, field_name="audit")

    for bad_float in (float("nan"), float("inf"), float("-inf")):
        with pytest.raises(ValueError):
            _require_float_or_none(bad_float, field_name="audit")
        with pytest.raises(ValueError):
            _assert_finite_float_or_none(bad_float, field_name="audit")
        with pytest.raises(ValueError):
            _assert_finite_float_or_none(
                bad_float, field_name="audit", allow_none=False
            )
    with pytest.raises(ValueError):
        _require_float_or_none(None, field_name="audit", allow_none=False)
    with pytest.raises(ValueError):
        _assert_finite_float_or_none(None, field_name="audit", allow_none=False)
    assert _require_float_or_none(1, field_name="audit") == 1.0


def test_stage3bb_f1_nested_artifact_nonfinite_rejected(
    base_dev: tuple[list[CandleData], dict[str, Any]],
) -> None:
    mutation_paths: list[tuple[tuple[Any, ...], Any]] = [
        (("candidate", "net_return"), float("nan")),
        (("statistics", "max_drawdown"), float("inf")),
        (("statistics", "trade", "gross_expectancy_bp"), float("-inf")),
        (("benchmarks", "cash", "total_return"), float("nan")),
        (("statistics", "portfolio_bootstraps", "primary", "mean"), float("inf")),
        (("statistics", "exposure", "average_exposure_fraction"), float("nan")),
        (("candidate", "trades", 0, "quantity"), float("nan")),
    ]
    for path, value in mutation_paths:
        candles, artifact = clean_dev(base_dev)
        target: Any = artifact
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value
        with pytest.raises(ValueError):
            validate_source_artifact(
                artifact, expected_label="development", candles=candles
            )

    candles, artifact = clean_dev(base_dev)
    first_half = next(iter(artifact["regime_analysis"]["by_calendar_half_year"].values()))
    first_half["gross_expectancy_bp"] = float("nan")
    with pytest.raises(ValueError):
        validate_source_artifact(artifact, expected_label="development", candles=candles)


def test_stage3bb_f1_nonfinite_survives_json_roundtrip_but_is_rejected(
    base_dev: tuple[list[CandleData], dict[str, Any]],
) -> None:
    candles, artifact = clean_dev(base_dev)
    artifact["statistics"]["max_drawdown"] = float("nan")
    serialized = json.dumps(artifact, allow_nan=True)
    assert "NaN" in serialized
    reparsed = json.loads(serialized)
    with pytest.raises(ValueError):
        validate_source_artifact(reparsed, expected_label="development", candles=candles)

    _, clean_artifact = clean_dev(base_dev)
    strict_roundtrip = json.loads(json.dumps(clean_artifact, allow_nan=False))
    validated = validate_source_artifact(
        strict_roundtrip, expected_label="development", candles=candles
    )
    assert validated.decision == "INCONCLUSIVE"


def test_stage3bb_f1_bools_and_numeric_subclasses_rejected_in_reports(
    base_dev: tuple[list[CandleData], dict[str, Any]],
) -> None:
    class LegitInt(int):
        pass

    mutation_paths: list[tuple[tuple[Any, ...], Any]] = [
        (("statistics", "max_drawdown"), True),
        (("statistics", "trade", "gross_expectancy_bp"), False),
        (("benchmarks", "cash", "total_return"), True),
        (("candidate", "net_return"), LegitInt(0)),
    ]
    for path, value in mutation_paths:
        candles, artifact = clean_dev(base_dev)
        target: Any = artifact
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value
        with pytest.raises(ValueError):
            validate_source_artifact(
                artifact, expected_label="development", candles=candles
            )
