"""Stage 3BB independent adversarial re-audit of the Stage 3BA remediation.

All fixtures are independently constructed deterministic synthetic candles.
No historical OHLCV row, development/validation dataset, quarantine row, or
untouched-test row is read or evaluated.  The suite exercises the public and
internal trust-boundary interfaces and records both preserved protections and
any unresolved provenance/trust issue found by the audit.
"""

from __future__ import annotations

import copy
import hashlib
import json
from dataclasses import FrozenInstanceError, replace
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from _stage3bb_independent_fixtures import (
    H4,
    Q,
    independent_curve_and_drawdown,
    independent_half_year,
    independent_regime_label,
    independent_trade_identities,
    make_synthetic_candles,
    q6,
    synthetic_period,
)
from pydantic import ValidationError

from app.schemas.market_data import CandleData, Timeframe
from app.services.backtest.stage3as.config import (
    FROZEN_CONFIG,
    FROZEN_CONFIG_HASH,
    EvaluationConfig,
    FrozenConfigurationError,
    validate_config,
)
from app.services.backtest.stage3as.data import (
    assert_candles_authorized,
    load_authorized_candles,
)
from app.services.backtest.stage3as.harness import combine_period_results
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


# ---------------------------------------------------------------------------
# F2 - authoritative candle provenance, mark reconstruction, and G7
# ---------------------------------------------------------------------------


def independent_closes_digest(closes: list[str]) -> str:
    digest = hashlib.sha256()
    digest.update(b"stage3ba-candle-closes-v1\n")
    for close in closes:
        digest.update(close.encode("ascii") + b"\n")
    return digest.hexdigest()


def _replace_candle(candle: CandleData, **changes: Any) -> CandleData:
    return candle.model_copy(update=changes)


def _all_json_keys(value: object) -> set[str]:
    keys: set[str] = set()
    if isinstance(value, dict):
        for key, item in value.items():
            if isinstance(key, str):
                keys.add(key)
            keys.update(_all_json_keys(item))
    elif isinstance(value, list):
        for item in value:
            keys.update(_all_json_keys(item))
    return keys


def test_stage3bb_f2_independent_cash_holdings_equity_and_drawdown(
    base_dev: tuple[list[CandleData], dict[str, Any]],
    base_val: tuple[list[CandleData], dict[str, Any]],
) -> None:
    for label, pair in (("development", base_dev), ("validation", base_val)):
        candles, artifact = pair
        validated = validate_source_artifact(
            artifact, expected_label=label, candles=candles
        )
        assert validated.decision == "INCONCLUSIVE"
        trades = artifact["candidate"]["trades"]
        assert len(trades) == artifact["candidate"]["trade_count"] > 0
        running_net = ZERO
        for trade in trades:
            identity = independent_trade_identities(trade)
            assert identity["gross"] == Decimal(trade["gross_pnl"])
            assert identity["fees"] == Decimal(trade["fees"])
            assert identity["net"] == Decimal(trade["net_pnl"])
            assert identity["total_cost"] == Decimal(trade["total_cost"])
            assert identity["gross"] - identity["total_cost"] == identity["net"]
            assert Decimal(trade["net_pnl"]) > ZERO
            running_net += Decimal(trade["net_pnl"])
        assert running_net + Decimal("1000") == Decimal(
            artifact["candidate"]["final_equity"]
        )

        expected_curve = independent_curve_and_drawdown(candles, trades)
        observed_rows = artifact["candidate"]["mark_to_market_curve"]
        assert len(observed_rows) == len(expected_curve["rows"]) == len(candles)
        for expected, observed in zip(
            expected_curve["rows"], observed_rows, strict=True
        ):
            assert observed["timestamp"] == expected["timestamp"]
            assert Decimal(observed["cash"]) == expected["cash"]
            assert Decimal(observed["position_value"]) == expected["position_value"]
            assert Decimal(observed["equity"]) == expected["equity"]
        assert expected_curve["final_equity"] == Decimal(
            artifact["candidate"]["final_equity"]
        )
        assert expected_curve["open_position_rows"] > 0
        assert artifact["statistics"]["max_drawdown"] == pytest.approx(
            expected_curve["max_drawdown"], rel=0.0, abs=1e-15
        )

        # Independent mark identity: open rows equal q6(quantity * candle.close).
        active_by_bar: dict[int, dict[str, Any]] = {}
        for trade in trades:
            for bar in range(
                int(trade["entry_bar_index"]), int(trade["exit_bar_index"])
            ):
                active_by_bar[bar] = trade
        for bar, row in enumerate(observed_rows):
            expected_position = (
                q6(Decimal(active_by_bar[bar]["quantity"]) * candles[bar].close)
                if bar in active_by_bar
                else ZERO
            )
            assert Decimal(row["position_value"]) == expected_position
            assert Decimal(row["equity"]) == q6(
                Decimal(row["cash"]) + expected_position
            )


def test_stage3bb_f2_gap_stop_loss_and_g7_independent(
    crash_dev: tuple[list[CandleData], dict[str, Any]],
) -> None:
    candles, artifact = crash_dev
    validate_source_artifact(artifact, expected_label="development", candles=candles)
    trades = artifact["candidate"]["trades"]
    stop_trades = [trade for trade in trades if trade["exit_reason"] == "stop_loss"]
    winning_trades = [
        trade for trade in trades if Decimal(trade["net_pnl"]) > ZERO
    ]
    assert stop_trades and winning_trades
    assert all(Decimal(trade["net_pnl"]) < ZERO for trade in stop_trades)
    expected_curve = independent_curve_and_drawdown(candles, trades)
    assert expected_curve["max_drawdown"] > Decimal("0.40")
    assert artifact["statistics"]["max_drawdown"] == pytest.approx(
        expected_curve["max_drawdown"], rel=0.0, abs=1e-15
    )
    g7 = next(gate for gate in artifact["gates"] if gate["gate_id"] == "G7")
    assert g7["status"] == "FAIL"
    assert g7["observed_value"] == pytest.approx(expected_curve["max_drawdown"])


def test_stage3bb_f2_authoritative_candle_schema_attacks_rejected(
    base_dev: tuple[list[CandleData], dict[str, Any]],
    base_val: tuple[list[CandleData], dict[str, Any]],
) -> None:
    candles, artifact = clean_dev(base_dev)
    original = candles[260]

    class ForgedDecimal(Decimal):
        pass

    class ForgedCandle(CandleData):
        pass

    bad_sets: list[object] = [
        None,
        "candles",
        {"candles": candles},
        [],
        candles[:-1],
        [*candles, candles[-1]],
    ]
    for bad in bad_sets:
        with pytest.raises(ValueError):
            validate_source_artifact(
                artifact, expected_label="development", candles=bad  # type: ignore[arg-type]
            )

    replacements: list[object] = [
        _replace_candle(original, close=original.close + Q),
        _replace_candle(original, symbol="ETHUSDT"),
        _replace_candle(original, timeframe=Timeframe.H1),
        _replace_candle(original, is_closed=False),
        _replace_candle(original, open_time=original.open_time + H4),
        _replace_candle(original, close_time=original.close_time + H4),
        _replace_candle(original, open=ZERO),
        _replace_candle(original, close=Decimal("NaN")),
        _replace_candle(original, high=original.close - Decimal("1")),
        _replace_candle(original, low=original.close + Decimal("1")),
        _replace_candle(original, volume=Decimal("-1")),
        _replace_candle(original, volume=Decimal("Infinity")),
        _replace_candle(original, close=ForgedDecimal(original.close)),
        _replace_candle(original, volume=ForgedDecimal(Decimal("1"))),
        ForgedCandle(**original.model_dump()),
        original.model_dump(),
        object(),
    ]
    for replacement in replacements:
        mutated = list(candles)
        mutated[260] = replacement  # type: ignore[assignment]
        with pytest.raises(ValueError):
            validate_source_artifact(
                artifact, expected_label="development", candles=mutated
            )

    for mutated in (
        [candles[1], candles[0], *candles[2:]],
        [*candles[:260], candles[260], candles[260], *candles[261:]],
        [*candles[:260], candles[261], candles[260], *candles[262:]],
    ):
        with pytest.raises(ValueError):
            validate_source_artifact(
                artifact, expected_label="development", candles=mutated
            )

    wrong_period_candles, _ = base_val
    with pytest.raises(ValueError):
        validate_source_artifact(
            artifact,
            expected_label="development",
            candles=wrong_period_candles,
        )

    # Zero volume remains a valid positive control.
    zero_volume = list(candles)
    zero_volume[260] = _replace_candle(original, volume=ZERO)
    validate_source_artifact(
        artifact, expected_label="development", candles=zero_volume
    )


def test_stage3bb_f2_self_consistent_embedded_closes_forgery_rejected_by_candles(
    base_dev: tuple[list[CandleData], dict[str, Any]],
) -> None:
    candles, artifact = clean_dev(base_dev)
    evidence = artifact["scenario_evidence"]
    original = evidence["candle_closes"][260]
    evidence["candle_closes"][260] = canonical_decimal_string(
        Decimal(original) + Decimal("10"), field_name="forged close"
    )
    evidence["market_data_sha256"] = independent_closes_digest(
        evidence["candle_closes"]
    )
    with pytest.raises(ValueError):
        validate_source_artifact(
            artifact, expected_label="development", candles=candles
        )


def test_stage3bb_f2_mark_cash_equity_and_g7_mutations_rejected(
    base_dev: tuple[list[CandleData], dict[str, Any]],
) -> None:
    bar = 260
    mutations = [
        lambda a: a["candidate"]["mark_to_market_curve"][bar].__setitem__(
            "position_value", "1.000000"
        ),
        lambda a: a["candidate"]["mark_to_market_curve"][bar].__setitem__(
            "cash", "1.000000"
        ),
        lambda a: a["candidate"]["mark_to_market_curve"][bar].__setitem__(
            "equity", "999999.000000"
        ),
        lambda a: a["scenario_evidence"]["scenarios"]["base"][
            "mark_to_market_curve"
        ][bar].__setitem__("position_value", "1.000000"),
        lambda a: a["candidate"]["mark_to_market_curve"].pop(),
        lambda a: a["candidate"]["mark_to_market_curve"].__setitem__(
            bar,
            {
                **a["candidate"]["mark_to_market_curve"][bar],
                "timestamp": a["candidate"]["mark_to_market_curve"][bar - 1][
                    "timestamp"
                ],
            },
        ),
        lambda a: a["candidate"]["mark_to_market_curve"][bar].__setitem__(
            "timestamp", "2023-01-01T00:00:00+00:00"
        ),
        lambda a: a["statistics"].__setitem__("max_drawdown", 0.0),
        lambda a: a["benchmarks"].__setitem__(
            "candidate_mean_exposure_fraction", 0.0
        ),
    ]
    for mutate in mutations:
        candles, artifact = clean_dev(base_dev)
        mutate(artifact)
        with pytest.raises((ValueError, KeyError, TypeError)):
            validate_source_artifact(
                artifact, expected_label="development", candles=candles
            )


def test_stage3bb_f2_post_validation_mutation_isolated(
    base_dev: tuple[list[CandleData], dict[str, Any]],
) -> None:
    candles, artifact = clean_dev(base_dev)
    validated = validate_source_artifact(
        artifact, expected_label="development", candles=candles
    )
    original_equity = validated.final_equity
    original_curve = copy.deepcopy(validated.base_curve)
    original_trades = copy.deepcopy(validated.trades)
    original_regime = copy.deepcopy(validated.regime_analysis)

    artifact["candidate"]["final_equity"] = "0.000000"
    artifact["candidate"]["trades"][0]["net_pnl"] = "-999999.000000"
    artifact["regime_analysis"]["by_trend_context"] = {}
    candles_copy = list(candles)
    with pytest.raises(ValidationError):
        candles_copy[260].close = Decimal("1")  # type: ignore[misc]

    assert validated.final_equity == original_equity
    assert validated.base_curve == original_curve
    assert validated.trades == original_trades
    assert validated.regime_analysis == original_regime

    # Mutating returned evidence must not mutate the caller's input either.
    validated.trades[0]["net_pnl"] = "1.000000"
    validated.regime_analysis["by_trend_context"] = {"forged": {}}
    assert artifact["candidate"]["trades"][0]["net_pnl"] == "-999999.000000"
    assert artifact["regime_analysis"]["by_trend_context"] == {}


def test_stage3bb_f2_caller_candle_pair_is_not_anchored_to_trusted_identity(
    base_dev: tuple[list[CandleData], dict[str, Any]],
    crash_dev: tuple[list[CandleData], dict[str, Any]],
) -> None:
    base_candles, base_artifact = base_dev
    crash_candles, crash_artifact = crash_dev
    keys = _all_json_keys(crash_artifact)
    assert "market_data_sha256" in keys
    assert not any(
        "dataset" in key or "fingerprint" in key or "fixture" in key for key in keys
    )

    # Both caller-supplied artifact/candle pairs are accepted even though they
    # disagree on a single synthetic gap candle and flip G7.
    base_validated = validate_source_artifact(
        base_artifact, expected_label="development", candles=base_candles
    )
    crash_validated = validate_source_artifact(
        crash_artifact, expected_label="development", candles=crash_candles
    )
    base_g7 = next(
        gate for gate in base_artifact["gates"] if gate["gate_id"] == "G7"
    )
    crash_g7 = next(
        gate for gate in crash_artifact["gates"] if gate["gate_id"] == "G7"
    )
    assert base_g7["status"] == "PASS"
    assert crash_g7["status"] == "FAIL"
    assert base_validated.final_equity != crash_validated.final_equity


def test_stage3bb_f2_interior_ohlc_and_volume_not_bound_by_embedded_closes(
    base_dev: tuple[list[CandleData], dict[str, Any]],
) -> None:
    candles, artifact = clean_dev(base_dev)
    original = candles[260]
    accepted_mutations = [
        _replace_candle(original, open=original.open + Q),
        _replace_candle(original, high=original.high + Q),
        _replace_candle(original, low=original.low - Q),
        _replace_candle(original, volume=original.volume + Q),
    ]
    for replacement in accepted_mutations:
        mutated = list(candles)
        mutated[260] = replacement
        # Current behavior: only close equality is embedded in the artifact;
        # these interior OHLC/volume changes are accepted because they do not
        # change close, marks, or observed regime labels.
        validate_source_artifact(
            artifact, expected_label="development", candles=mutated
        )


def test_stage3bb_f2_expected_full_ohlcv_identity_rejection(
    base_dev: tuple[list[CandleData], dict[str, Any]],
) -> None:
    """Security expectation documenting the unbound OHLC/volume finding."""
    candles, artifact = clean_dev(base_dev)
    original = candles[260]
    mutated = list(candles)
    mutated[260] = _replace_candle(original, open=original.open + Q)
    with pytest.raises(ValueError, match="open|OHLC|provenance"):
        validate_source_artifact(
            artifact, expected_label="development", candles=mutated
        )


def test_stage3bb_f2_expected_trust_anchor_rejects_untrusted_forged_candles(
    crash_dev: tuple[list[CandleData], dict[str, Any]],
) -> None:
    """Security expectation documenting the unresolved provenance finding.

    A caller-supplied forged artifact/candle pair has no independent trusted
    dataset or fixture identity, so this should be rejected.  The current
    implementation accepts it; this test fails until the provenance boundary
    is corrected and independently re-audited.
    """
    candles, artifact = crash_dev
    with pytest.raises(ValueError, match="trusted|provenance|dataset"):
        validate_source_artifact(
            artifact, expected_label="development", candles=candles
        )


# ---------------------------------------------------------------------------
# F2 - combined-period processing and trust boundary
# ---------------------------------------------------------------------------


def test_stage3bb_f2_combined_period_independent_reconstruction(
    base_dev: tuple[list[CandleData], dict[str, Any]],
    base_val: tuple[list[CandleData], dict[str, Any]],
) -> None:
    dev_candles, dev_artifact = base_dev
    val_candles, val_artifact = base_val
    combined = combine_period_results(
        dev_artifact,
        val_artifact,
        development_candles=dev_candles,
        validation_candles=val_candles,
    )
    assert combined["period"]["bars_processed"] == len(dev_candles) + len(val_candles)
    assert combined["candidate"]["trade_count"] == (
        dev_artifact["candidate"]["trade_count"]
        + val_artifact["candidate"]["trade_count"]
    )
    assert combined["candidate"]["development_trade_count"] == (
        dev_artifact["candidate"]["trade_count"]
    )
    assert combined["candidate"]["validation_trade_count"] == (
        val_artifact["candidate"]["trade_count"]
    )

    dev_curve = independent_curve_and_drawdown(
        dev_candles, dev_artifact["candidate"]["trades"]
    )
    val_curve = independent_curve_and_drawdown(
        val_candles, val_artifact["candidate"]["trades"]
    )
    dev_final = Decimal(dev_artifact["candidate"]["final_equity"])
    factor = dev_final / Decimal("1000")
    expected_rows: list[dict[str, Any]] = list(dev_curve["rows"])
    for row in val_curve["rows"]:
        expected_rows.append(
            {
                "timestamp": row["timestamp"],
                "cash": q6(row["cash"] * factor),
                "position_value": q6(row["position_value"] * factor),
                "equity": q6(row["equity"] * factor),
            }
        )
    observed_rows = combined["candidate"]["mark_to_market_curve"]
    assert len(observed_rows) == len(expected_rows)
    for expected, observed in zip(expected_rows, observed_rows, strict=True):
        assert observed["timestamp"] == expected["timestamp"]
        assert Decimal(observed["cash"]) == expected["cash"]
        assert Decimal(observed["position_value"]) == expected["position_value"]
        assert Decimal(observed["equity"]) == expected["equity"]

    peak = Decimal("1000")
    worst = ZERO
    for row in expected_rows:
        equity = Decimal(row["equity"])
        peak = max(peak, equity)
        worst = max(worst, (peak - equity) / peak)
    assert combined["statistics"]["max_drawdown"] == pytest.approx(
        float(worst), rel=0.0, abs=1e-15
    )

    pooled_dev = sum(
        (Decimal(t["net_pnl"]) for t in dev_artifact["candidate"]["trades"]), ZERO
    )
    pooled_val = sum(
        (
            Decimal(t["net_pnl"]) * factor
            for t in val_artifact["candidate"]["trades"]
        ),
        ZERO,
    )
    expected_final = q6(Decimal("1000") + pooled_dev + pooled_val)
    chained_final = q6(dev_final * Decimal(val_artifact["candidate"]["final_equity"]) / Decimal("1000"))
    assert Decimal(combined["candidate"]["final_equity"]) == expected_final == chained_final


def test_stage3bb_f2_combined_rejects_tampering_missing_and_wrong_period_candles(
    base_dev: tuple[list[CandleData], dict[str, Any]],
    base_val: tuple[list[CandleData], dict[str, Any]],
) -> None:
    dev_candles, dev_artifact = clean_dev(base_dev)
    val_candles, val_artifact = synthetic_period("validation")

    with pytest.raises(ValueError):
        combine_period_results(dev_artifact, val_artifact)
    with pytest.raises(ValueError):
        combine_period_results(
            dev_artifact, val_artifact, development_candles=dev_candles
        )
    with pytest.raises(ValueError):
        combine_period_results(
            dev_artifact, val_artifact, validation_candles=val_candles
        )

    # Forged validation artifact with untouched trusted validation candles.
    forged_val = copy.deepcopy(val_artifact)
    evidence = forged_val["scenario_evidence"]
    evidence["candle_closes"][0] = canonical_decimal_string(
        Decimal(evidence["candle_closes"][0]) + Decimal("1"),
        field_name="forged validation close",
    )
    evidence["market_data_sha256"] = independent_closes_digest(
        evidence["candle_closes"]
    )
    with pytest.raises(ValueError):
        combine_period_results(
            dev_artifact,
            forged_val,
            development_candles=dev_candles,
            validation_candles=val_candles,
        )

    # Forged development artifact with untouched trusted development candles.
    forged_dev = copy.deepcopy(dev_artifact)
    forged_dev["candidate"]["mark_to_market_curve"][260]["position_value"] = (
        "1.000000"
    )
    with pytest.raises(ValueError):
        combine_period_results(
            forged_dev,
            val_artifact,
            development_candles=dev_candles,
            validation_candles=val_candles,
        )

    # Any further mark tampering on either side must reject.
    for side in ("development", "validation"):
        d_candles, d_artifact = clean_dev(base_dev)
        v_candles, v_artifact = synthetic_period("validation")
        target = d_artifact if side == "development" else v_artifact
        target["candidate"]["mark_to_market_curve"][260]["cash"] = "1.000000"
        with pytest.raises(ValueError):
            combine_period_results(
                d_artifact,
                v_artifact,
                development_candles=d_candles,
                validation_candles=v_candles,
            )

    # Wrong-period candles and swapped periods.
    with pytest.raises(ValueError):
        combine_period_results(
            dev_artifact,
            val_artifact,
            development_candles=val_candles,
            validation_candles=val_candles,
        )
    with pytest.raises(ValueError):
        combine_period_results(
            dev_artifact,
            val_artifact,
            development_candles=dev_candles,
            validation_candles=dev_candles,
        )

    # Duplicate boundary candle / chronology corruption.
    dup_dev = list(dev_candles)
    dup_dev[-1] = val_candles[0]
    with pytest.raises(ValueError):
        combine_period_results(
            dev_artifact,
            val_artifact,
            development_candles=dup_dev,
            validation_candles=val_candles,
        )


def test_stage3bb_f2_combined_accepts_forged_source_and_changes_g7_and_decision(
    base_dev: tuple[list[CandleData], dict[str, Any]],
    base_val: tuple[list[CandleData], dict[str, Any]],
    crash_dev: tuple[list[CandleData], dict[str, Any]],
    flat_val: tuple[list[CandleData], dict[str, Any]],
) -> None:
    dev_candles, dev_artifact = base_dev
    val_candles, val_artifact = base_val
    crash_candles, crash_artifact = crash_dev
    flat_candles, flat_artifact = flat_val

    baseline = combine_period_results(
        dev_artifact,
        val_artifact,
        development_candles=dev_candles,
        validation_candles=val_candles,
    )
    forged_g7 = combine_period_results(
        crash_artifact,
        val_artifact,
        development_candles=crash_candles,
        validation_candles=val_candles,
    )
    forged_sample = combine_period_results(
        dev_artifact,
        flat_artifact,
        development_candles=dev_candles,
        validation_candles=flat_candles,
    )

    baseline_g7 = next(g for g in baseline["gates"] if g["gate_id"] == "G7")
    forged_g7_gate = next(g for g in forged_g7["gates"] if g["gate_id"] == "G7")
    assert baseline_g7["status"] == "PASS"
    assert forged_g7_gate["status"] == "FAIL"
    assert forged_g7["statistics"]["max_drawdown"] > Decimal("0.40")
    assert baseline["decision"] == "FAIL"
    assert forged_sample["decision"] == "INCONCLUSIVE"
    assert forged_sample["decision"] != baseline["decision"]


def test_stage3bb_f2_combined_result_is_detached_from_source_objects(
    base_dev: tuple[list[CandleData], dict[str, Any]],
    base_val: tuple[list[CandleData], dict[str, Any]],
) -> None:
    dev_candles, dev_artifact = clean_dev(base_dev)
    val_candles, val_artifact = synthetic_period("validation")
    combined = combine_period_results(
        dev_artifact,
        val_artifact,
        development_candles=dev_candles,
        validation_candles=val_candles,
    )
    combined_snapshot = copy.deepcopy(combined)
    dev_artifact["candidate"]["final_equity"] = "0.000000"
    val_artifact["candidate"]["final_equity"] = "0.000000"
    combined["candidate"]["final_equity"] = "0.000000"
    assert dev_artifact["candidate"]["final_equity"] == "0.000000"
    assert combined_snapshot["candidate"]["final_equity"] != "0.000000"


def test_stage3bb_f2_expected_combined_trust_anchor_rejects_forged_source_pair(
    crash_dev: tuple[list[CandleData], dict[str, Any]],
    base_val: tuple[list[CandleData], dict[str, Any]],
) -> None:
    """Security expectation documenting the combined-period provenance gap."""
    crash_candles, crash_artifact = crash_dev
    val_candles, val_artifact = base_val
    with pytest.raises(ValueError, match="trusted|provenance|dataset"):
        combine_period_results(
            crash_artifact,
            val_artifact,
            development_candles=crash_candles,
            validation_candles=val_candles,
        )


# ---------------------------------------------------------------------------
# F3 - independent regime-context derivation and tampering attacks
# ---------------------------------------------------------------------------


def _independent_summary_row(trades: list[dict[str, Any]]) -> dict[str, Any]:
    count = len(trades)
    gross_raw = sum((Decimal(t["gross_pnl"]) for t in trades), ZERO)
    net_raw = sum((Decimal(t["net_pnl"]) for t in trades), ZERO)
    cost_raw = sum((Decimal(t["total_cost"]) for t in trades), ZERO)
    planned_raw = sum((Decimal(t["planned_risk_amount"]) for t in trades), ZERO)
    notional_raw = sum((Decimal(t["entry_notional"]) for t in trades), ZERO)
    wins = sum(1 for t in trades if Decimal(t["net_pnl"]) > ZERO)
    return {
        "trade_count": count,
        "gross_pnl_before_costs": str(q6(gross_raw)),
        "net_pnl": str(q6(net_raw)),
        "total_cost": str(q6(cost_raw)),
        "gross_expectancy_bp": (
            float(gross_raw / notional_raw * Decimal("10000"))
            if notional_raw > ZERO
            else None
        ),
        "net_expectancy_r": (
            float(net_raw / planned_raw) if planned_raw > ZERO else None
        ),
        "win_rate": wins / count if count else None,
        "entry_notional_sum": str(q6(notional_raw)),
        "planned_risk_sum": str(q6(planned_raw)),
        "win_count": wins,
    }


def _assert_summary_sections_equal(
    observed: dict[str, Any], expected: dict[str, Any]
) -> None:
    assert set(observed) == set(expected)
    for key, expected_row in expected.items():
        observed_row = observed[key]
        assert set(observed_row) == set(expected_row)
        for field, expected_value in expected_row.items():
            if type(expected_value) is float:
                assert observed_row[field] == pytest.approx(
                    expected_value, rel=0.0, abs=1e-12
                )
            else:
                assert observed_row[field] == expected_value


def test_stage3bb_f3_regime_independently_derived_from_candles(
    base_dev: tuple[list[CandleData], dict[str, Any]],
) -> None:
    candles, artifact = base_dev
    trades = artifact["candidate"]["trades"]
    labels = [independent_regime_label(candles, trade) for trade in trades]
    trend_groups: dict[str, list[dict[str, Any]]] = {}
    vol_groups: dict[str, list[dict[str, Any]]] = {}
    combined_groups: dict[str, list[dict[str, Any]]] = {}
    half_year_groups: dict[str, list[dict[str, Any]]] = {}
    for trade, (trend, volatility, combined) in zip(trades, labels, strict=True):
        trend_groups.setdefault(trend, []).append(trade)
        vol_groups.setdefault(volatility, []).append(trade)
        combined_groups.setdefault(combined, []).append(trade)
        half_year_groups.setdefault(independent_half_year(trade), []).append(trade)

    regime = artifact["regime_analysis"]
    for section, groups in (
        ("by_trend_context", trend_groups),
        ("by_volatility_context", vol_groups),
        ("by_combined_context", combined_groups),
        ("by_calendar_half_year", half_year_groups),
    ):
        expected = {
            key: _independent_summary_row(group)
            for key, group in sorted(groups.items())
        }
        _assert_summary_sections_equal(regime[section], expected)
    assert regime["note"] == (
        "Descriptive reporting only; no rule changes or gate thresholds "
        "depend on these context labels."
    )


def test_stage3bb_f3_regime_tampering_and_schema_attacks_rejected(
    base_dev: tuple[list[CandleData], dict[str, Any]],
    base_val: tuple[list[CandleData], dict[str, Any]],
) -> None:
    _, val_artifact = base_val
    mutations = [
        lambda r: r.__setitem__("note", "forged descriptive note"),
        lambda r: r.__setitem__("trend_context_definition", "forged"),
        lambda r: r.__setitem__("volatility_context_definition", "forged"),
        lambda r: r.__setitem__(
            "by_calendar_half_year",
            copy.deepcopy(val_artifact["regime_analysis"]["by_calendar_half_year"]),
        ),
        lambda r: r["by_trend_context"].__setitem__(
            "forged_context", copy.deepcopy(next(iter(r["by_trend_context"].values())))
        ),
        lambda r: next(iter(r["by_trend_context"].values())).__setitem__(
            "gross_expectancy_bp", 99999.0
        ),
        lambda r: next(iter(r["by_trend_context"].values())).__setitem__(
            "net_expectancy_r", 999.0
        ),
        lambda r: next(iter(r["by_trend_context"].values())).__setitem__(
            "win_rate", 1.5
        ),
        lambda r: next(iter(r["by_trend_context"].values())).__setitem__(
            "trade_count", 999
        ),
        lambda r: next(iter(r["by_trend_context"].values())).__setitem__(
            "gross_expectancy_bp", float("nan")
        ),
        lambda r: next(iter(r["by_volatility_context"].values())).__setitem__(
            "net_expectancy_r", float("inf")
        ),
        lambda r: next(iter(r["by_combined_context"].values())).__setitem__(
            "unexpected", 1
        ),
        lambda r: next(iter(r["by_trend_context"].values())).__setitem__(
            "win_rate", True
        ),
        lambda r: r["by_trend_context"].__setitem__("unexpected_top", {}),
        lambda r: r.pop("note"),
    ]
    for mutate in mutations:
        candles, artifact = clean_dev(base_dev)
        mutate(artifact["regime_analysis"])
        with pytest.raises((ValueError, TypeError, KeyError)):
            validate_source_artifact(
                artifact, expected_label="development", candles=candles
            )


def test_stage3bb_f3_regime_str_subclass_rejected(
    base_dev: tuple[list[CandleData], dict[str, Any]],
) -> None:
    class ForgedString(str):
        pass

    candles, artifact = clean_dev(base_dev)
    artifact["regime_analysis"]["note"] = ForgedString("forged")
    with pytest.raises((ValueError, TypeError)):
        validate_source_artifact(
            artifact, expected_label="development", candles=candles
        )


def test_stage3bb_f3_regime_inconsistent_with_candle_evidence_rejected(
    base_dev: tuple[list[CandleData], dict[str, Any]],
) -> None:
    candles, artifact = clean_dev(base_dev)
    trades = artifact["candidate"]["trades"]
    original_labels = [independent_regime_label(candles, trade) for trade in trades]

    mutated: list[CandleData] | None = None
    for trade in trades:
        signal = int(trade["signal_bar_index"])
        candidate_candles = list(candles)
        for bar in range(max(0, signal - 20), signal + 1):
            candle = candidate_candles[bar]
            candidate_candles[bar] = candle.model_copy(
                update={
                    "high": candle.close * Decimal("1.05"),
                    "low": candle.close * Decimal("0.95"),
                }
            )
        new_labels = [
            independent_regime_label(candidate_candles, item) for item in trades
        ]
        if new_labels != original_labels:
            mutated = candidate_candles
            break
    assert mutated is not None
    with pytest.raises(ValueError):
        validate_source_artifact(
            artifact, expected_label="development", candles=mutated
        )


def test_stage3bb_f3_regime_detached_and_combined_half_year_rederived(
    base_dev: tuple[list[CandleData], dict[str, Any]],
    base_val: tuple[list[CandleData], dict[str, Any]],
) -> None:
    dev_candles, dev_artifact = clean_dev(base_dev)
    val_candles, val_artifact = base_val
    validated = validate_source_artifact(
        dev_artifact, expected_label="development", candles=dev_candles
    )
    original_regime = copy.deepcopy(validated.regime_analysis)
    combined = combine_period_results(
        dev_artifact,
        val_artifact,
        development_candles=dev_candles,
        validation_candles=val_candles,
    )
    combined_trades = combined["candidate"]["trades"]
    half_year_groups: dict[str, list[dict[str, Any]]] = {}
    for trade in combined_trades:
        half_year_groups.setdefault(independent_half_year(trade), []).append(trade)
    expected_half = {
        key: _independent_summary_row(group)
        for key, group in sorted(half_year_groups.items())
    }
    _assert_summary_sections_equal(
        combined["regime_analysis"]["by_calendar_half_year"], expected_half
    )
    assert combined["regime_analysis"]["period_context_reports"]["development"] == (
        original_regime
    )

    source_row = next(
        iter(dev_artifact["regime_analysis"]["by_trend_context"].values())
    )
    returned_row = next(iter(validated.regime_analysis["by_trend_context"].values()))
    source_row["net_pnl"] = "-999999.000000"
    assert returned_row["net_pnl"] != "-999999.000000"
    returned_row["net_pnl"] = "-1.000000"
    assert source_row["net_pnl"] == "-999999.000000"
    assert original_regime["note"] == validated.regime_analysis["note"]

    # Source regime tampering must reject inside combine as well.
    _, forged_dev = clean_dev(base_dev)
    forged_dev["regime_analysis"]["note"] = "forged combined note"
    with pytest.raises(ValueError):
        combine_period_results(
            forged_dev,
            val_artifact,
            development_candles=dev_candles,
            validation_candles=val_candles,
        )


# ---------------------------------------------------------------------------
# F4 - strict schemas, canonicalization, and immutability
# ---------------------------------------------------------------------------


def test_stage3bb_f4_extra_and_missing_schema_keys_rejected(
    base_dev: tuple[list[CandleData], dict[str, Any]],
) -> None:
    mutations = [
        lambda a: a.__setitem__("unexpected_top_level", {"forged": True}),
        lambda a: a.pop("decision_reason"),
        lambda a: a.pop("regime_analysis"),
        lambda a: a["candidate"].__setitem__("unexpected", 1),
        lambda a: a["candidate"].pop("trades"),
        lambda a: a["statistics"].__setitem__("unexpected", 1),
        lambda a: a["statistics"]["trade"].__setitem__("unexpected", 1),
        lambda a: a["statistics"]["trade"].pop("win_rate"),
        lambda a: a["statistics"]["exposure"].__setitem__("unexpected", 1),
        lambda a: a["statistics"]["folds"].__setitem__("unexpected", 1),
        lambda a: a["statistics"]["portfolio_bootstraps"].__setitem__("unexpected", 1),
        lambda a: a["statistics"]["cost_sensitivity"].__setitem__("unexpected", 1),
        lambda a: a["statistics"]["cost_sensitivity"]["net_returns"].pop("base"),
        lambda a: a["benchmarks"]["cash"].__setitem__("unexpected", 1),
        lambda a: a["benchmarks"].pop("cash"),
        lambda a: a["ledger_audit"].__setitem__("unexpected", 1),
        lambda a: a["scenario_evidence"].__setitem__("unexpected", 1),
        lambda a: a["period"].__setitem__("unexpected", 1),
        lambda a: a["period"].pop("start"),
        lambda a: a["regime_analysis"].__setitem__("unexpected", 1),
        lambda a: a["gap_stop_report"].__setitem__("unexpected", 1),
    ]
    for mutate in mutations:
        candles, artifact = clean_dev(base_dev)
        mutate(artifact)
        with pytest.raises((ValueError, TypeError, KeyError)):
            validate_source_artifact(
                artifact, expected_label="development", candles=candles
            )


def test_stage3bb_f4_string_subclasses_and_decision_values_rejected(
    base_dev: tuple[list[CandleData], dict[str, Any]],
) -> None:
    class ForgedString(str):
        pass

    for path, value in [
        (("decision",), ForgedString("INCONCLUSIVE")),
        (("decision",), "PASS"),
        (("decision",), "FAIL"),
        (("period", "label"), ForgedString("development")),
        (("candidate", "reconciliation_ok"), True),
    ]:
        candles, artifact = clean_dev(base_dev)
        target: Any = artifact
        for key in path[:-1]:
            target = target[key]
        if path[-1] == "reconciliation_ok":
            # Valid positive control: exact bool remains accepted.
            target[path[-1]] = value
            validate_source_artifact(
                artifact, expected_label="development", candles=candles
            )
        else:
            target[path[-1]] = value
            with pytest.raises((ValueError, TypeError)):
                validate_source_artifact(
                    artifact, expected_label="development", candles=candles
                )


def test_stage3bb_f4_duplicate_conflicting_trade_identities_rejected(
    base_dev: tuple[list[CandleData], dict[str, Any]],
) -> None:
    for mode in ("same_id", "same_execution_same_payload", "same_execution_conflict"):
        candles, artifact = clean_dev(base_dev)
        duplicate = copy.deepcopy(artifact["candidate"]["trades"][0])
        if mode == "same_execution_same_payload":
            duplicate["trade_id"] = 999
        elif mode == "same_execution_conflict":
            duplicate["trade_id"] = 999
            duplicate["net_pnl"] = "1.000000"
        artifact["candidate"]["trades"].append(duplicate)
        with pytest.raises(ValueError):
            validate_source_artifact(
                artifact, expected_label="development", candles=candles
            )


def test_stage3bb_f4_object_subclasses_and_frozen_validated_result_rejected(
    base_dev: tuple[list[CandleData], dict[str, Any]],
) -> None:
    class ForgedDict(dict):
        pass

    candles, artifact = clean_dev(base_dev)
    with pytest.raises(ValueError):
        validate_source_artifact(
            ForgedDict(artifact), expected_label="development", candles=candles
        )

    validated = validate_source_artifact(
        artifact, expected_label="development", candles=candles
    )
    with pytest.raises(FrozenInstanceError):
        validated.final_equity = Decimal("0")  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        validated.label = "validation"  # type: ignore[misc]


def test_stage3bb_f4_mutation_between_validation_and_combine_rejected(
    base_dev: tuple[list[CandleData], dict[str, Any]],
    base_val: tuple[list[CandleData], dict[str, Any]],
) -> None:
    dev_candles, dev_artifact = clean_dev(base_dev)
    val_candles, val_artifact = base_val
    validate_source_artifact(
        dev_artifact, expected_label="development", candles=dev_candles
    )
    validate_source_artifact(
        val_artifact, expected_label="validation", candles=val_candles
    )

    dev_artifact["candidate"]["final_equity"] = "0.000000"
    with pytest.raises(ValueError):
        combine_period_results(
            dev_artifact,
            val_artifact,
            development_candles=dev_candles,
            validation_candles=val_candles,
        )

    _, clean_dev_artifact = clean_dev(base_dev)
    mutated_candles = list(dev_candles)
    mutated_candles[260] = mutated_candles[260].model_copy(
        update={"close": mutated_candles[260].close + Q}
    )
    with pytest.raises(ValueError):
        combine_period_results(
            clean_dev_artifact,
            val_artifact,
            development_candles=mutated_candles,
            validation_candles=val_candles,
        )


def test_stage3bb_f4_canonical_decimal_and_serialization_edges(
    base_dev: tuple[list[CandleData], dict[str, Any]],
) -> None:
    assert canonical_decimal_string("+0001.500000", field_name="audit") == "1.5"
    assert canonical_decimal_string("-0.000", field_name="audit") == "0"
    assert canonical_decimal_string(Decimal("1E+3"), field_name="audit") == "1000"
    assert canonical_decimal_string(1, field_name="audit") == "1"
    for bad in ("1e", "--1", "1.2.3", "", "  "):
        with pytest.raises(ValueError):
            canonical_decimal_string(bad, field_name="audit")

    candles, artifact = clean_dev(base_dev)
    # Non-canonical embedded close spelling is rejected even if numerically equal.
    artifact["scenario_evidence"]["candle_closes"][260] = (
        artifact["scenario_evidence"]["candle_closes"][260] + "000"
    )
    artifact["scenario_evidence"]["market_data_sha256"] = independent_closes_digest(
        artifact["scenario_evidence"]["candle_closes"]
    )
    with pytest.raises(ValueError):
        validate_source_artifact(
            artifact, expected_label="development", candles=candles
        )

    _, clean = clean_dev(base_dev)
    roundtrip = json.loads(json.dumps(clean, allow_nan=False))
    validate_source_artifact(roundtrip, expected_label="development", candles=candles)


def test_stage3bb_f4_gate_report_fields_currently_not_revalidated(
    base_dev: tuple[list[CandleData], dict[str, Any]],
) -> None:
    candles, artifact = clean_dev(base_dev)
    artifact["gates"] = None
    artifact["gate_metrics"] = {"forged": True}
    artifact["decision_reason"] = "forged report claim"
    # Current behavior confirmed by the audit: these report fields are not
    # revalidated or recomputed by validate_source_artifact.
    validated = validate_source_artifact(
        artifact, expected_label="development", candles=candles
    )
    assert validated.decision == "INCONCLUSIVE"


def test_stage3bb_f4_expected_gate_metrics_schema_enforced(
    base_dev: tuple[list[CandleData], dict[str, Any]],
) -> None:
    """Security expectation documenting the unvalidated report-schema issue."""
    candles, artifact = clean_dev(base_dev)
    artifact["gate_metrics"]["max_drawdown"] = 0.0
    artifact["gates"] = None
    with pytest.raises((ValueError, TypeError)):
        validate_source_artifact(
            artifact, expected_label="development", candles=candles
        )


# ---------------------------------------------------------------------------
# Previous protections - frozen identity, authorization, and entrypoint wiring
# ---------------------------------------------------------------------------


def test_stage3bb_previous_frozen_hashes_and_config_identity_unchanged() -> None:
    root = Path(__file__).resolve().parents[2]
    prereg = root / "docs/research/stage3ap/preregistration.json"
    candidate = root / (
        "backend/app/services/backtest/stage3aq/"
        "btcusdt_4h_trend_pullback_continuation.py"
    )
    assert hashlib.sha256(prereg.read_bytes()).hexdigest() == (
        "a63a17f51c5ddd3c10c4380ba1fd61d13a2e03ba3a3358b5fdfc3922d995c484"
    )
    assert hashlib.sha256(candidate.read_bytes()).hexdigest() == (
        "6f3635715b4f65362b3019dcd0d22b3d237c121fb8777825eac714b08b40c8a6"
    )
    assert FROZEN_CONFIG_HASH == (
        "7da3ab21ddb0454fd601d7af19b987db640fc0746cf33c8e38f7ac732b465510"
    )
    assert validate_config() is FROZEN_CONFIG


def test_stage3bb_previous_config_mutations_and_subclasses_rejected() -> None:
    assert isinstance(FROZEN_CONFIG, EvaluationConfig)
    with pytest.raises(FrozenConfigurationError):
        validate_config(replace(FROZEN_CONFIG, workers=8))
    with pytest.raises(FrozenConfigurationError):
        validate_config(replace(FROZEN_CONFIG, initial_equity=Decimal("1001")))

    class ForgedConfig(EvaluationConfig):
        pass

    forged = ForgedConfig(
        **{
            field: getattr(FROZEN_CONFIG, field)
            for field in FROZEN_CONFIG.__dataclass_fields__
        }
    )
    with pytest.raises(FrozenConfigurationError):
        validate_config(forged)


def test_stage3bb_previous_forbidden_periods_rejected_before_file_access(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.services.backtest.stage3as import data as stage3as_data

    def forbidden_read(_path: Path) -> str:
        raise AssertionError("dataset file must not be read for forbidden input")

    monkeypatch.setattr(stage3as_data, "file_sha256", forbidden_read)
    for period in ("quarantine", "test_untouched", "unknown", ""):
        with pytest.raises(ValueError):
            stage3as_data.assert_period_authorized(period)
        with pytest.raises(ValueError):
            stage3as_data.load_authorized_candles(period=period)
    with pytest.raises(ValueError):
        stage3as_data.load_authorized_candles(
            period="development", dataset_path="/tmp/not-the-pinned-dataset.json"
        )


def test_stage3bb_previous_unauthorized_ranges_and_synthetic_overlap_rejected() -> None:
    from app.services.backtest.stage3as.data import (
        assert_candles_authorized,
        assert_range_authorized,
    )

    # Range-level checks, including ranges outside the authorized envelope.
    cases = [
        (
            datetime(2024, 1, 1, tzinfo=UTC),
            datetime(2024, 1, 2, tzinfo=UTC),
        ),
        (
            datetime(2024, 7, 1, tzinfo=UTC),
            datetime(2024, 7, 2, tzinfo=UTC),
        ),
        (
            datetime(2020, 12, 31, tzinfo=UTC),
            datetime(2021, 1, 2, tzinfo=UTC),
        ),
        (
            datetime(2023, 12, 31, tzinfo=UTC),
            datetime(2024, 1, 2, tzinfo=UTC),
        ),
        (
            datetime(2023, 12, 1, tzinfo=UTC),
            datetime(2024, 7, 2, tzinfo=UTC),
        ),
        (
            datetime(2022, 1, 1),  # naive timestamp
            datetime(2022, 1, 2, tzinfo=UTC),
        ),
    ]
    for start, end in cases:
        with pytest.raises(ValueError):
            assert_range_authorized(start, end)

    # Synthetic candles overlapping each forbidden split are rejected even
    # under the explicitly synthetic period label.
    for start in (
        datetime(2024, 1, 1, tzinfo=UTC),
        datetime(2024, 7, 1, tzinfo=UTC),
    ):
        tiny = make_synthetic_candles(start=start, bars=2, flat=True)
        for label in ("synthetic", "development", "validation"):
            with pytest.raises(ValueError):
                assert_candles_authorized(tiny, period_label=label)
        for label in ("quarantine", "test_untouched"):
            with pytest.raises(ValueError):
                assert_candles_authorized(tiny, period_label=label)

    # Synthetic candles inside the authorized development envelope are allowed
    # under the synthetic label, but rejected when mislabeled as validation.
    dev_tiny = make_synthetic_candles(
        start=datetime(2021, 1, 1, tzinfo=UTC), bars=2, flat=True
    )
    assert_candles_authorized(dev_tiny, period_label="synthetic")
    assert_candles_authorized(dev_tiny, period_label="development")
    with pytest.raises(ValueError):
        assert_candles_authorized(dev_tiny, period_label="validation")


def test_stage3bb_previous_authorized_entrypoint_rejects_contradictory_candles(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.services.backtest.stage3as import harness as stage3as_harness

    dev_candles, dev_artifact = synthetic_period("development")
    val_candles, val_artifact = synthetic_period("validation")
    requested: list[str] = []
    loaded = {"development": dev_candles, "validation": val_candles}

    def fake_loader(*, period: str, cfg: EvaluationConfig) -> list[CandleData]:
        requested.append(period)
        return list(loaded[period])

    def fake_evaluate(
        candles: list[CandleData], *, period_label: str, **kwargs: Any
    ) -> dict[str, Any]:
        _ = candles, kwargs
        return copy.deepcopy(
            dev_artifact if period_label == "development" else val_artifact
        )

    monkeypatch.setattr(
        stage3as_harness, "_load_authorized_period_candles", fake_loader
    )
    monkeypatch.setattr(stage3as_harness, "evaluate_candles", fake_evaluate)

    result = stage3as_harness.run_authorized_development_and_validation()
    assert requested == ["development", "validation"]
    assert set(result) == {"development", "validation", "combined"}
    assert result["combined"]["decision"] in {"PASS", "FAIL", "INCONCLUSIVE"}

    tampered = list(val_candles)
    tampered[100] = tampered[100].model_copy(
        update={"close": tampered[100].close + Decimal("1")}
    )
    loaded["validation"] = tampered
    with pytest.raises(ValueError):
        stage3as_harness.run_authorized_development_and_validation()


# ---------------------------------------------------------------------------
# Forbidden-data boundary - synthetic evaluation must not touch historical data
# ---------------------------------------------------------------------------


def test_stage3bb_forbidden_boundary_synthetic_paths_never_read_dataset(
    monkeypatch: pytest.MonkeyPatch,
    base_dev: tuple[list[CandleData], dict[str, Any]],
) -> None:
    from app.services.backtest.stage3as import data as stage3as_data
    from app.services.backtest.stage3as.harness import evaluate_candles

    def forbidden(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("historical dataset access attempted")

    monkeypatch.setattr(stage3as_data, "file_sha256", forbidden)
    monkeypatch.setattr(stage3as_data, "_iter_dataset_rows", forbidden)
    monkeypatch.setattr(stage3as_data, "dataset_metadata", forbidden)

    candles, artifact = base_dev
    validated = validate_source_artifact(
        artifact, expected_label="development", candles=candles
    )
    assert validated.decision == "INCONCLUSIVE"

    tiny = make_synthetic_candles(
        start=datetime(2021, 1, 1, tzinfo=UTC), bars=260, flat=True
    )
    tiny_result = evaluate_candles(tiny, period_label="synthetic")
    assert tiny_result["candidate"]["trade_count"] == 0
    assert tiny_result["decision"] == "INCONCLUSIVE"
