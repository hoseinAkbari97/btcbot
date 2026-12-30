"""Stage 3BA remediation regression suite for the four Stage 3AZ residuals.

Fresh deterministic synthetic fixtures only.  No historical OHLCV rows,
development/validation evaluations, quarantine rows, or untouched-test rows
are loaded or evaluated.
"""

from __future__ import annotations

import copy
import hashlib
from dataclasses import FrozenInstanceError
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

import pytest
from _stage3az_independent_fixtures import (
    TradeSpec,
    make_pair,
    market_digest,
)
from _stage3ba_candle_helpers import synthetic_candles

from app.schemas.market_data import CandleData, Timeframe
from app.services.backtest.stage3as import (
    FROZEN_CONFIG_HASH,
    run_authorized_development_and_validation,
)
from app.services.backtest.stage3as import combine_period_results as _real_combine_period_results
from app.services.backtest.stage3as import harness as stage3as_harness
from app.services.backtest.stage3as.config import EXPECTED_PERIOD_BARS, SPLITS
from app.services.backtest.stage3as.integrity import (
    canonical_decimal_string,
    market_data_closes_digest,
)
from app.services.backtest.stage3as.integrity import (
    validate_source_artifact as _real_validate_source_artifact,
)

H4 = timedelta(hours=4)
ZERO = Decimal("0")
Q = Decimal("0.000001")
PAIR_SPECS = [TradeSpec(entry_index=240, exit_index=245, close="251.500000")]


def q6(value: Decimal) -> Decimal:
    return value.quantize(Q, rounding=ROUND_HALF_UP)


@pytest.fixture(scope="module")
def pair() -> tuple[dict[str, Any], dict[str, Any]]:
    return make_pair(
        dev_specs=copy.deepcopy(PAIR_SPECS),
        val_specs=copy.deepcopy(PAIR_SPECS),
        bh_exit_ref="251.500000",
    )


@pytest.fixture(scope="module")
def pair_candles(
    pair: tuple[dict[str, Any], dict[str, Any]],
) -> tuple[list[CandleData], list[CandleData]]:
    dev, val = pair
    return (
        build_candles(dev, label="development"),
        build_candles(val, label="validation"),
    )


def _with_candle(candle: CandleData, **changes: Any) -> CandleData:
    return candle.model_copy(update=changes)


def build_candles(artifact: dict[str, Any], *, label: str) -> list[CandleData]:
    start, _end = SPLITS[label]
    bars = EXPECTED_PERIOD_BARS[label]
    closes = artifact["scenario_evidence"]["candle_closes"]
    assert len(closes) == bars
    return synthetic_candles(closes, start=start, first_open="245.000000")


def validate_source_artifact(
    output: object,
    *,
    expected_label: str,
    candles: list[CandleData] | None = None,
) -> Any:
    if candles is None and isinstance(output, dict):
        try:
            candles = build_candles(output, label=expected_label)
        except Exception:
            candles = None
    return _real_validate_source_artifact(
        output,
        expected_label=expected_label,
        candles=candles,
    )


def combine_period_results(
    development_output: Any,
    validation_output: Any,
    *,
    config: Any = None,
    development_candles: list[CandleData] | None = None,
    validation_candles: list[CandleData] | None = None,
) -> Any:
    if development_candles is None and isinstance(development_output, dict):
        try:
            development_candles = build_candles(development_output, label="development")
        except Exception:
            development_candles = None
    if validation_candles is None and isinstance(validation_output, dict):
        try:
            validation_candles = build_candles(validation_output, label="validation")
        except Exception:
            validation_candles = None
    return _real_combine_period_results(
        development_output,
        validation_output,
        config=config,
        development_candles=development_candles,
        validation_candles=validation_candles,
    )


def _clean(pair: tuple[dict[str, Any], dict[str, Any]]) -> tuple[dict[str, Any], dict[str, Any]]:
    dev, val = pair
    return copy.deepcopy(dev), copy.deepcopy(val)


# ---------------------------------------------------------------------------
# Frozen identity, positive controls, and v2 emission
# ---------------------------------------------------------------------------


def test_stage3ba_frozen_identity_unchanged() -> None:
    root = Path(__file__).resolve().parents[2]
    prereg = root / "docs/research/stage3ap/preregistration.json"
    candidate = (
        root / "backend/app/services/backtest/stage3aq/btcusdt_4h_trend_pullback_continuation.py"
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


def test_stage3ba_positive_control_validates_and_combines(
    pair: tuple[dict[str, Any], dict[str, Any]],
    pair_candles: tuple[list[CandleData], list[CandleData]],
) -> None:
    dev, val = _clean(pair)
    dev_candles, val_candles = pair_candles
    validated = validate_source_artifact(
        dev,
        expected_label="development",
        candles=dev_candles,
    )
    assert validated.label == "development"
    assert validated.decision == "INCONCLUSIVE"
    combined = combine_period_results(
        dev,
        val,
        development_candles=dev_candles,
        validation_candles=val_candles,
    )
    assert combined["decision"] in {"PASS", "FAIL", "INCONCLUSIVE"}
    published = combined["regime_analysis"]["period_context_reports"]["development"]
    assert published == validated.regime_analysis


def test_stage3ba_scenario_evidence_v2_fixture_shape(
    pair: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    dev, _val = pair
    evidence = dev["scenario_evidence"]
    assert set(evidence) == {
        "schema_version",
        "candle_closes",
        "market_data_sha256",
        "scenarios",
    }
    assert evidence["schema_version"] == "stage3ba-scenario-evidence-v2"
    closes = evidence["candle_closes"]
    assert len(closes) == EXPECTED_PERIOD_BARS["development"]
    assert all(type(value) is str and Decimal(value) > ZERO for value in closes)
    assert evidence["market_data_sha256"] == market_data_closes_digest(closes)
    assert evidence["market_data_sha256"] == market_digest(closes)


def test_stage3ba_digest_uses_canonical_domain_prefix() -> None:
    closes = ["251.5", "248"]
    digest = hashlib.sha256()
    digest.update(b"stage3ba-candle-closes-v1\n")
    for close in closes:
        digest.update(close.encode("ascii") + b"\n")
    assert market_data_closes_digest(closes) == digest.hexdigest()
    with pytest.raises(ValueError):
        canonical_decimal_string(float("nan"), field_name="test")
    with pytest.raises(ValueError):
        canonical_decimal_string(float("inf"), field_name="test")
    assert canonical_decimal_string("251.500", field_name="test") == "251.5"


# ---------------------------------------------------------------------------
# F1 - non-finite / malformed float validation
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("bad_value", [float("nan"), float("inf"), float("-inf")])
def test_stage3ba_f1_nonfinite_report_floats_rejected_everywhere(
    pair: tuple[dict[str, Any], dict[str, Any]],
    bad_value: float,
) -> None:
    mutations = [
        lambda a: a["candidate"].__setitem__("net_return", bad_value),
        lambda a: a["statistics"]["scenario_summaries"]["base"].__setitem__(
            "net_return", bad_value
        ),
        lambda a: a["benchmarks"]["cash"].__setitem__("max_drawdown", bad_value),
        lambda a: a["benchmarks"]["buy_and_hold_full"].__setitem__("total_return", bad_value),
        lambda a: a["benchmarks"]["buy_and_hold_risk_matched"].__setitem__(
            "exposure_fraction", bad_value
        ),
        lambda a: a["statistics"].__setitem__("max_drawdown", bad_value),
        lambda a: a["statistics"]["trade"].__setitem__("gross_expectancy_bp", bad_value),
        lambda a: a["statistics"]["exposure"].__setitem__("average_exposure_fraction", bad_value),
        lambda a: a["statistics"]["cost_sensitivity"]["net_returns"].__setitem__("base", bad_value),
        lambda a: a["statistics"]["portfolio_bootstraps"]["primary"].__setitem__("mean", bad_value),
        lambda a: next(iter(a["regime_analysis"]["by_calendar_half_year"].values())).__setitem__(
            "gross_expectancy_bp", bad_value
        ),
        lambda a: next(iter(a["regime_analysis"]["by_trend_context"].values())).__setitem__(
            "net_expectancy_r", bad_value
        ),
    ]
    for mutate in mutations:
        dev, _ = _clean(pair)
        mutate(dev)
        with pytest.raises(ValueError):
            validate_source_artifact(dev, expected_label="development")


@pytest.mark.parametrize(
    "path,value",
    [
        (("statistics", "trade", "gross_expectancy_bp"), "251.5"),
        (("statistics", "max_drawdown"), True),
        (("candidate", "net_return"), "0.1"),
        (("statistics", "exposure", "average_exposure_fraction"), Decimal("0.1")),
        (("scenario_evidence", "candle_closes", 0), 251.5),
        (("regime_analysis", "by_trend_context"), []),
    ],
)
def test_stage3ba_f1_and_f4_exact_json_types_enforced(
    pair: tuple[dict[str, Any], dict[str, Any]],
    path: tuple[Any, ...],
    value: object,
) -> None:
    dev, _ = _clean(pair)
    target: Any = dev
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    with pytest.raises((ValueError, TypeError)):
        validate_source_artifact(dev, expected_label="development")


# ---------------------------------------------------------------------------
# F2 - mark-to-market and market-data provenance
# ---------------------------------------------------------------------------


def _rewrite_open_marks(artifact: dict[str, Any], new_position: Decimal) -> None:
    for row in artifact["scenario_evidence"]["scenarios"]["base"]["mark_to_market_curve"]:
        if Decimal(row["position_value"]) > ZERO:
            row["position_value"] = str(q6(new_position))
            row["equity"] = str(q6(Decimal(row["cash"]) + new_position))
    artifact["candidate"]["mark_to_market_curve"] = copy.deepcopy(
        artifact["scenario_evidence"]["scenarios"]["base"]["mark_to_market_curve"]
    )
    curve = artifact["candidate"]["mark_to_market_curve"]
    fractions = [
        Decimal(row["position_value"]) / Decimal(row["equity"])
        if Decimal(row["equity"]) > ZERO
        else ZERO
        for row in curve
    ]
    average = sum(fractions, ZERO) / Decimal(len(curve))
    maximum = max(fractions)
    artifact["benchmarks"]["candidate_mean_exposure_fraction"] = float(average)
    artifact["benchmarks"]["candidate_exposure"]["average_exposure_fraction"] = float(average)
    artifact["benchmarks"]["candidate_exposure"]["max_equity_exposure_fraction"] = float(maximum)


def test_stage3ba_f2_curve_open_marks_bound_to_candle_closes(
    pair: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    for bad_mark in (Decimal("0.000001"), Decimal("1000000"), Decimal("251.500001")):
        dev, _ = _clean(pair)
        _rewrite_open_marks(dev, bad_mark)
        with pytest.raises(ValueError):
            validate_source_artifact(dev, expected_label="development")


def test_stage3ba_f2_event_signal_close_bound_to_candle_closes(
    pair: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    dev, _ = _clean(pair)
    for event in dev["candidate"]["events"]:
        if event["event"] == "entry_signal":
            event["close"] = "1"
    for scenario in dev["scenario_evidence"]["scenarios"].values():
        for event in scenario["events"]:
            if event["event"] == "entry_signal":
                event["close"] = "1"
    with pytest.raises(ValueError):
        validate_source_artifact(dev, expected_label="development")


def test_stage3ba_f2_candle_evidence_integrity_rejections(
    pair: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    mutations = [
        lambda e: e.__setitem__("market_data_sha256", "0" * 64),
        lambda e: e["candle_closes"].__setitem__(0, "0"),
        lambda e: e["candle_closes"].__setitem__(0, "-1"),
        lambda e: e["candle_closes"].__setitem__(0, "251.500000"),
        lambda e: e["candle_closes"].__setitem__(0, "NaN"),
        lambda e: e["candle_closes"].pop(),
        lambda e: e["candle_closes"].append("251.5"),
        lambda e: e.__setitem__("schema_version", "stage3ay-scenario-evidence-v1"),
    ]
    for mutate in mutations:
        dev, _ = _clean(pair)
        mutate(dev["scenario_evidence"])
        with pytest.raises(ValueError):
            validate_source_artifact(dev, expected_label="development")


def test_stage3ba_f2_authoritative_candles_bound_to_evidence(
    pair: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    dev, _ = _clean(pair)
    candles = build_candles(dev, label="development")
    validate_source_artifact(dev, expected_label="development", candles=candles)

    # Tampered authoritative close (same timestamp/length) must reject.
    wrong_close = list(candles)
    original = wrong_close[10]
    wrong_close[10] = _with_candle(original, close=original.close + Decimal("0.000001"))
    with pytest.raises(ValueError):
        validate_source_artifact(dev, expected_label="development", candles=wrong_close)

    # Reordered timestamp must reject.
    reordered = list(candles)
    reordered[10], reordered[11] = reordered[11], reordered[10]
    with pytest.raises(ValueError):
        validate_source_artifact(dev, expected_label="development", candles=reordered)

    # Missing/extra candle must reject.
    with pytest.raises(ValueError):
        validate_source_artifact(dev, expected_label="development", candles=candles[:-1])
    with pytest.raises(ValueError):
        validate_source_artifact(dev, expected_label="development", candles=[*candles, candles[-1]])

    # Non-finite/non-positive authoritative values must reject.
    for replacement in (
        _with_candle(original, close=Decimal("0")),
        _with_candle(original, close=Decimal("-1")),
        _with_candle(original, close=Decimal("NaN")),
        _with_candle(original, open=Decimal("0")),
    ):
        bad = list(candles)
        bad[10] = replacement
        with pytest.raises(ValueError):
            validate_source_artifact(dev, expected_label="development", candles=bad)

    # Benchmark reference prices must bind to first open/last close.
    bad_first = list(candles)
    bad_first[0] = _with_candle(bad_first[0], open=bad_first[0].open + Decimal("1"))
    with pytest.raises(ValueError):
        validate_source_artifact(dev, expected_label="development", candles=bad_first)


def test_stage3ba_f2_combine_binds_supplied_authoritative_candles(
    pair: tuple[dict[str, Any], dict[str, Any]],
    pair_candles: tuple[list[CandleData], list[CandleData]],
) -> None:
    dev, val = _clean(pair)
    dev_candles, val_candles = pair_candles
    combine_period_results(
        dev,
        val,
        development_candles=dev_candles,
        validation_candles=val_candles,
    )
    bad_val = list(val_candles)
    bad_val[100] = _with_candle(bad_val[100], close=bad_val[100].close + Decimal("1"))
    with pytest.raises(ValueError):
        combine_period_results(
            dev,
            val,
            development_candles=dev_candles,
            validation_candles=bad_val,
        )


def test_stage3ba_f2_authorized_two_period_entrypoint_threads_candles(
    monkeypatch: pytest.MonkeyPatch,
    pair: tuple[dict[str, Any], dict[str, Any]],
    pair_candles: tuple[list[CandleData], list[CandleData]],
) -> None:
    dev, val = _clean(pair)
    dev_candles, val_candles = pair_candles
    loaded = {"development": dev_candles, "validation": val_candles}

    monkeypatch.setattr(
        stage3as_harness,
        "_load_authorized_period_candles",
        lambda *, period, cfg: list(loaded[period]),
    )

    def fake_evaluate(
        candles: list[CandleData], *, period_label: str, **kwargs: Any
    ) -> dict[str, Any]:
        return copy.deepcopy(dev if period_label == "development" else val)

    monkeypatch.setattr(stage3as_harness, "evaluate_candles", fake_evaluate)
    combined = run_authorized_development_and_validation()
    assert combined["combined"]["decision"] in {"PASS", "FAIL", "INCONCLUSIVE"}

    # If the externally loaded candle stream contradicts the artifact evidence,
    # the authorized two-period path must reject before publishing.
    tampered = list(val_candles)
    tampered[100] = _with_candle(tampered[100], close=tampered[100].close + Decimal("1"))
    loaded["validation"] = tampered
    with pytest.raises(ValueError):
        run_authorized_development_and_validation()


# ---------------------------------------------------------------------------
# F3 - regime context validation and detachment
# ---------------------------------------------------------------------------


def test_stage3ba_f3_regime_context_forgery_rejected(
    pair: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    mutations = [
        lambda r: next(iter(r["by_trend_context"].values())).__setitem__(
            "gross_expectancy_bp", 999999.0
        ),
        lambda r: next(iter(r["by_trend_context"].values())).__setitem__(
            "net_expectancy_r", "not-a-number"
        ),
        lambda r: next(iter(r["by_trend_context"].values())).__setitem__("win_rate", 0.999),
        lambda r: next(iter(r["by_trend_context"].values())).__setitem__("trade_count", 2),
        lambda r: r["by_trend_context"].__setitem__(
            "arbitrary_context", copy.deepcopy(next(iter(r["by_trend_context"].values())))
        ),
        lambda r: r["by_combined_context"].__setitem__(
            "mild_uptrend|high_volatility",
            copy.deepcopy(next(iter(r["by_combined_context"].values()))),
        ),
        lambda r: r.__setitem__("unexpected_top_level", {"forged": [1, 2, 3]}),
        lambda r: r.pop("note"),
        lambda r: next(iter(r["by_calendar_half_year"].values())).__setitem__(
            "net_pnl", "0.000000"
        ),
        lambda r: r["by_calendar_half_year"].__setitem__(
            "2099-H1", copy.deepcopy(next(iter(r["by_calendar_half_year"].values())))
        ),
    ]
    for mutate in mutations:
        dev, _ = _clean(pair)
        mutate(dev["regime_analysis"])
        with pytest.raises(ValueError):
            validate_source_artifact(dev, expected_label="development")


def test_stage3ba_f3_regime_validation_subclass_and_alias_rejected(
    pair: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    dev, _ = _clean(pair)

    class ForgedStr(str):
        pass

    dev["regime_analysis"]["note"] = ForgedStr("synthetic")
    with pytest.raises((ValueError, TypeError)):
        validate_source_artifact(dev, expected_label="development")


def test_stage3ba_f3_validated_regime_is_detached_from_input(
    pair: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    dev, _ = _clean(pair)
    validated = validate_source_artifact(dev, expected_label="development")
    assert validated.regime_analysis is not dev["regime_analysis"]
    assert validated.trades is not dev["candidate"]["trades"]
    assert validated.events is not dev["candidate"]["events"]
    assert validated.base_curve is not dev["candidate"]["mark_to_market_curve"]

    row = next(iter(validated.regime_analysis["by_trend_context"].values()))
    before_gross = row["gross_expectancy_bp"]
    before_net = row["net_pnl"]
    source_row = next(iter(dev["regime_analysis"]["by_trend_context"].values()))
    source_row["gross_expectancy_bp"] = -12345.0
    source_row["net_pnl"] = "-999999.000000"
    assert row["gross_expectancy_bp"] == before_gross
    assert row["net_pnl"] == before_net

    dev["candidate"]["trades"][0]["net_pnl"] = "-1"
    dev["candidate"]["mark_to_market_curve"][-1]["equity"] = "0.000000"
    assert validated.trades[0]["net_pnl"] != "-1"
    assert validated.base_curve[-1]["equity"] != Decimal("0.000000")


def test_stage3ba_f4_validated_artifact_is_frozen(
    pair: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    dev, _ = _clean(pair)
    validated = validate_source_artifact(dev, expected_label="development")
    with pytest.raises(FrozenInstanceError):
        validated.regime_analysis = {}  # type: ignore[misc]


# ---------------------------------------------------------------------------
# F4 - exact schemas and exact types
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "mutation",
    [
        lambda a: a.__setitem__("unexpected_top_level", {"forged": True}),
        lambda a: a.pop("decision_reason"),
        lambda a: a["statistics"]["trade"].__setitem__("unexpected", 1),
        lambda a: a["statistics"]["cost_sensitivity"].__setitem__("unexpected", 1),
        lambda a: a["statistics"]["cost_sensitivity"]["net_returns"].__setitem__("extra", 0.0),
        lambda a: a["ledger_audit"].__setitem__("unexpected", 1),
        lambda a: a["candidate"].__setitem__("unexpected", 1),
        lambda a: a["scenario_evidence"].__setitem__("unexpected", 1),
        lambda a: a["scenario_evidence"]["scenarios"]["base"].__setitem__("unexpected", 1),
        lambda a: a["benchmarks"]["cash"].__setitem__("unexpected", 1),
        lambda a: a["statistics"]["portfolio_bootstraps"].__setitem__("unexpected", 1),
        lambda a: a["statistics"]["folds"].__setitem__("unexpected", 1),
        lambda a: a["statistics"]["exposure"].__setitem__("unexpected", 1),
        lambda a: a["gap_stop_report"].__setitem__("unexpected", 1),
    ],
)
def test_stage3ba_f4_exact_nested_schemas_enforced(
    pair: tuple[dict[str, Any], dict[str, Any]],
    mutation: Any,
) -> None:
    dev, _ = _clean(pair)
    mutation(dev)
    with pytest.raises((ValueError, TypeError)):
        validate_source_artifact(dev, expected_label="development")


def test_stage3ba_f4_decision_str_subclass_rejected(
    pair: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    class DecisionStr(str):
        pass

    dev, _ = _clean(pair)
    dev["decision"] = DecisionStr("INCONCLUSIVE")
    with pytest.raises((ValueError, TypeError)):
        validate_source_artifact(dev, expected_label="development")


def test_stage3ba_f4_source_artifact_decision_only_inconclusive(
    pair: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    dev, _ = _clean(pair)
    dev["decision"] = "PASS"
    with pytest.raises(ValueError):
        validate_source_artifact(dev, expected_label="development")


# ---------------------------------------------------------------------------
# Stage 3BA mandatory external candle binding adversarial matrix
# ---------------------------------------------------------------------------


def test_stage3ba_f2_mandatory_authoritative_candles_enforced(
    pair: tuple[dict[str, Any], dict[str, Any]],
    pair_candles: tuple[list[CandleData], list[CandleData]],
) -> None:
    dev, val = _clean(pair)
    dev_candles, val_candles = pair_candles

    for bad_candles in (None, "not-candles", {"candles": []}):
        with pytest.raises(ValueError):
            _real_validate_source_artifact(
                dev,
                expected_label="development",
                candles=bad_candles,  # type: ignore[arg-type]
            )
    with pytest.raises(ValueError):
        _real_combine_period_results(dev, val)
    with pytest.raises(ValueError):
        _real_combine_period_results(
            dev,
            val,
            development_candles=dev_candles,
        )
    with pytest.raises(ValueError):
        _real_combine_period_results(
            dev,
            val,
            validation_candles=val_candles,
        )
    positive = _real_combine_period_results(
        dev,
        val,
        development_candles=dev_candles,
        validation_candles=val_candles,
    )
    assert positive["decision"] in {"PASS", "FAIL", "INCONCLUSIVE"}


def test_stage3ba_f2_self_consistent_embedded_closes_rejected_by_external_candles(
    pair: tuple[dict[str, Any], dict[str, Any]],
    pair_candles: tuple[list[CandleData], list[CandleData]],
) -> None:
    dev, _ = _clean(pair)
    dev_candles, _ = pair_candles
    evidence = dev["scenario_evidence"]
    evidence["candle_closes"][0] = "245.000001"
    evidence["market_data_sha256"] = market_digest(evidence["candle_closes"])
    assert evidence["market_data_sha256"] == market_data_closes_digest(evidence["candle_closes"])
    with pytest.raises(ValueError, match="contradicts evidence"):
        _real_validate_source_artifact(
            dev,
            expected_label="development",
            candles=dev_candles,
        )


def _forged_mark_artifact(
    source: dict[str, Any],
    *,
    forged_close: Decimal,
    bar: int = 241,
) -> dict[str, Any]:
    artifact = copy.deepcopy(source)
    closes = artifact["scenario_evidence"]["candle_closes"]
    closes[bar] = canonical_decimal_string(forged_close, field_name="forged close")
    artifact["scenario_evidence"]["market_data_sha256"] = market_digest(closes)
    for scenario in artifact["scenario_evidence"]["scenarios"].values():
        active = [
            trade
            for trade in scenario["trades"]
            if int(trade["entry_bar_index"]) <= bar < int(trade["exit_bar_index"])
        ]
        assert len(active) == 1
        quantity = Decimal(active[0]["quantity"])
        row = scenario["mark_to_market_curve"][bar]
        position = q6(quantity * forged_close)
        row["position_value"] = str(position)
        row["equity"] = str(q6(Decimal(row["cash"]) + position))
    artifact["candidate"]["mark_to_market_curve"] = copy.deepcopy(
        artifact["scenario_evidence"]["scenarios"]["base"]["mark_to_market_curve"]
    )
    return artifact


def test_stage3ba_f2_self_consistent_mark_forgery_rejected_by_external_candles(
    pair: tuple[dict[str, Any], dict[str, Any]],
    pair_candles: tuple[list[CandleData], list[CandleData]],
) -> None:
    dev, _ = _clean(pair)
    dev_candles, _ = pair_candles
    original_close = Decimal(dev["scenario_evidence"]["candle_closes"][241])
    forged = _forged_mark_artifact(dev, forged_close=original_close + Decimal("0.000001"))
    with pytest.raises(ValueError):
        _real_validate_source_artifact(
            forged,
            expected_label="development",
            candles=dev_candles,
        )

    # Forged mark plus a forged statistics max_drawdown cannot establish G7 validity.
    forged["statistics"]["max_drawdown"] = 0.0
    with pytest.raises(ValueError):
        _real_validate_source_artifact(
            forged,
            expected_label="development",
            candles=dev_candles,
        )


def test_stage3ba_f2_authoritative_candle_schema_and_identity_rejections(
    pair: tuple[dict[str, Any], dict[str, Any]],
    pair_candles: tuple[list[CandleData], list[CandleData]],
) -> None:
    dev, _ = _clean(pair)
    dev_candles, _ = pair_candles
    original = dev_candles[241]

    class ForgedDecimal(Decimal):
        pass

    class ForgedCandle(CandleData):
        pass

    replacements: list[object] = [
        _with_candle(original, symbol="ETHUSDT"),
        _with_candle(original, timeframe=Timeframe.H1),
        _with_candle(original, is_closed=False),
        _with_candle(original, open_time=original.open_time + H4),
        _with_candle(original, close_time=original.close_time + H4),
        _with_candle(original, open=Decimal("0")),
        _with_candle(original, open=Decimal("-1")),
        _with_candle(original, open=Decimal("NaN")),
        _with_candle(original, high=original.close - Decimal("1")),
        _with_candle(original, low=original.close + Decimal("1")),
        _with_candle(original, high=Decimal("0.5"), low=Decimal("1")),
        _with_candle(original, low=Decimal("0")),
        _with_candle(original, volume=Decimal("-1")),
        _with_candle(original, volume=Decimal("NaN")),
        _with_candle(original, close=ForgedDecimal(original.close)),
        _with_candle(original, volume=ForgedDecimal(Decimal("1"))),
        ForgedCandle(**original.model_dump()),
        original.model_dump(),
        object(),
    ]
    for replacement in replacements:
        bad = list(dev_candles)
        bad[241] = replacement  # type: ignore[assignment]
        with pytest.raises(ValueError):
            _real_validate_source_artifact(
                dev,
                expected_label="development",
                candles=bad,
            )

    # Zero volume is explicitly allowed when every other field is valid.
    zero_volume = list(dev_candles)
    zero_volume[241] = _with_candle(original, volume=Decimal("0"))
    _real_validate_source_artifact(
        dev,
        expected_label="development",
        candles=zero_volume,
    )


@pytest.mark.parametrize(
    "name",
    [
        "quantity",
        "cash",
        "equity",
        "position",
        "missing_mark",
        "reordered_mark",
        "duplicate_timestamp",
    ],
)
def test_stage3ba_f2_quantity_cash_equity_and_mark_mutations_rejected(
    pair: tuple[dict[str, Any], dict[str, Any]],
    pair_candles: tuple[list[CandleData], list[CandleData]],
    name: str,
) -> None:
    dev, _ = _clean(pair)
    dev_candles, _ = pair_candles
    base = dev["scenario_evidence"]["scenarios"]["base"]
    candidate = dev["candidate"]
    if name == "quantity":
        base["trades"][0]["quantity"] = "0.000001"
        candidate["trades"][0]["quantity"] = "0.000001"
        for scenario in dev["scenario_evidence"]["scenarios"].values():
            scenario["trades"][0]["quantity"] = "0.000001"
        for event in candidate["events"]:
            if event["event"] in {"entry_filled", "exit_filled"}:
                event["quantity"] = "0.000001"
        for scenario in dev["scenario_evidence"]["scenarios"].values():
            for event in scenario["events"]:
                if event["event"] in {"entry_filled", "exit_filled"}:
                    event["quantity"] = "0.000001"
    elif name == "cash":
        for curve in (base["mark_to_market_curve"], candidate["mark_to_market_curve"]):
            curve[241]["cash"] = "100.000000"
    elif name == "equity":
        for curve in (base["mark_to_market_curve"], candidate["mark_to_market_curve"]):
            curve[241]["equity"] = "999999.000000"
    elif name == "position":
        for curve in (base["mark_to_market_curve"], candidate["mark_to_market_curve"]):
            curve[241]["position_value"] = "1.000000"
    elif name == "missing_mark":
        for curve in (base["mark_to_market_curve"], candidate["mark_to_market_curve"]):
            curve.pop()
    elif name == "reordered_mark":
        for curve in (base["mark_to_market_curve"], candidate["mark_to_market_curve"]):
            curve[240], curve[241] = curve[241], curve[240]
    elif name == "duplicate_timestamp":
        for curve in (base["mark_to_market_curve"], candidate["mark_to_market_curve"]):
            curve[241]["timestamp"] = curve[240]["timestamp"]
    with pytest.raises(ValueError):
        _real_validate_source_artifact(
            dev,
            expected_label="development",
            candles=dev_candles,
        )


def test_stage3ba_f2_combined_period_tampering_and_wrong_period_candles_rejected(
    pair: tuple[dict[str, Any], dict[str, Any]],
    pair_candles: tuple[list[CandleData], list[CandleData]],
) -> None:
    dev, val = _clean(pair)
    dev_candles, val_candles = pair_candles
    with pytest.raises(ValueError):
        _real_validate_source_artifact(
            dev,
            expected_label="validation",
            candles=val_candles,
        )
    for kwargs in (
        {"development_candles": val_candles, "validation_candles": val_candles},
        {"development_candles": dev_candles, "validation_candles": dev_candles},
    ):
        with pytest.raises(ValueError):
            _real_combine_period_results(dev, val, **kwargs)

    for side in ("development", "validation"):
        forged_dev, forged_val = _clean(pair)
        target = forged_dev if side == "development" else forged_val
        label = side
        closes = target["scenario_evidence"]["candle_closes"]
        closes[0] = "245.000001"
        target["scenario_evidence"]["market_data_sha256"] = market_digest(closes)
        with pytest.raises(ValueError):
            _real_combine_period_results(
                forged_dev,
                forged_val,
                development_candles=dev_candles,
                validation_candles=val_candles,
            )
        with pytest.raises(ValueError):
            _real_validate_source_artifact(
                target,
                expected_label=label,
                candles=dev_candles if side == "development" else val_candles,
            )


def test_stage3ba_f3_regime_note_definition_wrong_period_and_metric_forgery_rejected(
    pair: tuple[dict[str, Any], dict[str, Any]],
    pair_candles: tuple[list[CandleData], list[CandleData]],
) -> None:
    dev, val = _clean(pair)
    dev_candles, _ = pair_candles
    regime_mutations = [
        lambda r: r.__setitem__("note", "forged note"),
        lambda r: r.__setitem__("trend_context_definition", "forged trend definition"),
        lambda r: r.__setitem__("volatility_context_definition", "forged vol definition"),
        lambda r: r.__setitem__(
            "by_calendar_half_year", copy.deepcopy(val["regime_analysis"]["by_calendar_half_year"])
        ),
        lambda r: r.__setitem__(
            "by_trend_context",
            {"strong_uptrend": copy.deepcopy(next(iter(r["by_trend_context"].values())))},
        ),
    ]
    for mutate in regime_mutations:
        current, _ = _clean(pair)
        mutate(current["regime_analysis"])
        with pytest.raises(ValueError):
            _real_validate_source_artifact(
                current,
                expected_label="development",
                candles=dev_candles,
            )

    metric_mutations = [
        lambda a: a["statistics"].__setitem__("max_drawdown", 0.5),
        lambda a: a["statistics"]["trade"].__setitem__("gross_expectancy_bp", 123456.0),
        lambda a: a["statistics"]["exposure"].__setitem__("average_exposure_fraction", 0.99),
        lambda a: a["statistics"]["folds"]["fold_net_pnl"].__setitem__(0, "999.000000"),
        lambda a: a["statistics"]["scenario_summaries"]["base"].__setitem__("net_return", 0.99),
        lambda a: a["candidate"].__setitem__("net_return", 0.99),
        lambda a: a["benchmarks"]["buy_and_hold_full"].__setitem__("total_return", 0.99),
        lambda a: a["gap_stop_report"].__setitem__("gap_through_stop_count", 1),
    ]
    for mutate in metric_mutations:
        current, _ = _clean(pair)
        mutate(current)
        with pytest.raises(ValueError):
            _real_validate_source_artifact(
                current,
                expected_label="development",
                candles=dev_candles,
            )


def test_stage3ba_f4_conflicting_duplicates_and_subclasses_rejected(
    pair: tuple[dict[str, Any], dict[str, Any]],
    pair_candles: tuple[list[CandleData], list[CandleData]],
) -> None:
    dev, _ = _clean(pair)
    dev_candles, _ = pair_candles

    duplicate_trade, _ = _clean(pair)
    duplicate = copy.deepcopy(duplicate_trade["candidate"]["trades"][0])
    duplicate["net_pnl"] = "1.000000"
    duplicate_trade["candidate"]["trades"].append(duplicate)
    with pytest.raises(ValueError):
        _real_validate_source_artifact(
            duplicate_trade,
            expected_label="development",
            candles=dev_candles,
        )

    duplicate_event, _ = _clean(pair)
    duplicate_event["candidate"]["events"].append(
        copy.deepcopy(duplicate_event["candidate"]["events"][0])
    )
    with pytest.raises(ValueError):
        _real_validate_source_artifact(
            duplicate_event,
            expected_label="development",
            candles=dev_candles,
        )

    class BadInt(int):
        pass

    class BadFloat(float):
        pass

    class BadList(list):
        pass

    class BadDict(dict):
        pass

    class BadStr(str):
        pass

    class BadDecimal(Decimal):
        pass

    subclass_cases: list[tuple[tuple[str, ...], Any]] = [
        (("candidate", "trade_count"), BadInt(1)),
        (("candidate", "net_return"), BadFloat(0.0)),
        (("candidate", "trades"), BadList(dev["candidate"]["trades"])),
        (("decision_reason",), BadStr("forged")),
    ]
    for path, value in subclass_cases:
        current, _ = _clean(pair)
        target: Any = current
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value
        with pytest.raises((ValueError, TypeError)):
            _real_validate_source_artifact(
                current,
                expected_label="development",
                candles=dev_candles,
            )
    bad_decimal, _ = _clean(pair)
    bad_decimal["statistics"]["trade"]["gross_expectancy_bp"] = BadDecimal(Decimal("1"))
    with pytest.raises((ValueError, TypeError)):
        _real_validate_source_artifact(
            bad_decimal,
            expected_label="development",
            candles=dev_candles,
        )
    bad_dict = BadDict(_clean(pair)[0])
    with pytest.raises((ValueError, TypeError)):
        _real_validate_source_artifact(
            bad_dict,
            expected_label="development",
            candles=dev_candles,
        )


def test_stage3ba_f4_post_validation_source_mark_mutation_is_isolated(
    pair: tuple[dict[str, Any], dict[str, Any]],
    pair_candles: tuple[list[CandleData], list[CandleData]],
) -> None:
    dev, _ = _clean(pair)
    dev_candles, _ = pair_candles
    validated = _real_validate_source_artifact(
        dev,
        expected_label="development",
        candles=dev_candles,
    )
    before_row = copy.deepcopy(validated.base_curve[241])
    before_trade = copy.deepcopy(validated.trades[0])
    dev["candidate"]["mark_to_market_curve"][241]["equity"] = "0.000000"
    dev["scenario_evidence"]["scenarios"]["base"]["mark_to_market_curve"][241]["equity"] = (
        "0.000000"
    )
    dev["candidate"]["trades"][0]["net_pnl"] = "-1.000000"
    assert validated.base_curve[241] == before_row
    assert validated.trades[0] == before_trade
    with pytest.raises(FrozenInstanceError):
        validated.base_curve = []  # type: ignore[misc]
