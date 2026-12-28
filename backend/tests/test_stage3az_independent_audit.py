"""Independent Stage 3AZ adversarial re-audit suite.

Fresh deterministic synthetic fixtures only.  No historical OHLCV data,
quarantine/untouched-test rows, or candidate performance data are loaded or
evaluated.  The fixture builder lives in ``_stage3az_independent_fixtures.py``
and is written directly from the frozen Stage 3AP/3AS formulas.
"""

from __future__ import annotations

import copy
import hashlib
import inspect
import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

import pytest
from _stage3az_independent_fixtures import (
    TradeSpec,
    make_artifact,
    make_pair,
    quarter_starts,
    specs_across_quarters,
)

from app.schemas.market_data import CandleData, Timeframe
from app.services.backtest.stage3as import (
    FROZEN_CONFIG,
    FROZEN_CONFIG_HASH,
    FROZEN_COST_SCENARIOS,
    FROZEN_INITIAL_EQUITY,
    FROZEN_PRIMARY_COST_SCENARIO,
    GateMetrics,
    SampleSize,
    build_gate_table,
    combine_period_results,
    evaluate_candles,
    fold_statistics,
    portfolio_bootstraps,
    reproducibility_manifest,
    run_authorized_development_and_validation,
    run_authorized_evaluation,
    trade_statistics,
)
from app.services.backtest.stage3as import data as stage3as_data
from app.services.backtest.stage3as import harness as stage3as_harness
from app.services.backtest.stage3as.config import (
    EvaluationConfig,
    FrozenConfigurationError,
    artifact_config_dict,
    canonical_dict_for_config,
    canonical_json_for_config,
    config_hash_for_config,
    validate_config,
)
from app.services.backtest.stage3as.integrity import (
    canonical_decimal_string,
    canonicalize_trade_record,
    canonicalize_trades,
    validate_source_artifact,
)
from app.services.backtest.stage3as.metrics import risk_limits_ok

H4 = timedelta(hours=4)
ZERO = Decimal("0")
ONE = Decimal("1")
Q = Decimal("0.000001")


def q6(value: Decimal) -> Decimal:
    return value.quantize(Q, rounding=ROUND_HALF_UP)


@pytest.fixture(scope="module")
def small_pair() -> tuple[dict[str, Any], dict[str, Any]]:
    return make_pair()


@pytest.fixture(scope="module")
def small_dev_val(
    small_pair: tuple[dict[str, Any], dict[str, Any]],
) -> tuple[dict[str, Any], dict[str, Any]]:
    return copy.deepcopy(small_pair)


@pytest.fixture(scope="module")
def big_pair() -> tuple[dict[str, Any], dict[str, Any]]:
    return make_pair(
        dev_specs=specs_across_quarters(
            label="development", count=40, quarters=quarter_starts(2021)
        ),
        val_specs=specs_across_quarters(
            label="validation", count=20, quarters=quarter_starts(2023)
        ),
    )


@pytest.fixture(scope="module")
def big_combined(big_pair: tuple[dict[str, Any], dict[str, Any]]) -> dict[str, Any]:
    dev, val = big_pair
    return combine_period_results(copy.deepcopy(dev), copy.deepcopy(val))


# ---------------------------------------------------------------------------
# Baseline identity and independent accounting/economic reference examples
# ---------------------------------------------------------------------------


def test_baseline_frozen_hashes_and_constants() -> None:
    runtime = Path(__file__).resolve().parents[2]
    prereg = runtime / "docs/research/stage3ap/preregistration.json"
    candidate = (
        runtime / "backend/app/services/backtest/stage3aq/btcusdt_4h_trend_pullback_continuation.py"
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
    assert config_hash_for_config() == FROZEN_CONFIG_HASH
    assert FROZEN_INITIAL_EQUITY == Decimal("1000")
    assert FROZEN_PRIMARY_COST_SCENARIO == "base"
    assert FROZEN_COST_SCENARIOS["optimistic"]["round_trip_bp"] == "34"
    assert FROZEN_COST_SCENARIOS["base"]["round_trip_bp"] == "50"
    assert FROZEN_COST_SCENARIOS["conservative"]["round_trip_bp"] == "96"


def test_independent_accounting_equations_and_exact_example(
    small_pair: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    """Recompute every accounting identity independently of implementation helpers."""
    dev, _val = small_pair
    titles = {
        "optimistic": ("0.0004", "0.0002", "0.0002", "0"),
        "base": ("0.0012", "0.0005", "0.0005", "0.0002"),
        "conservative": ("0.0035", "0.0015", "0.0015", "0.0005"),
    }
    for name, (adverse, spread_rate, slip_rate, impact_rate) in titles.items():
        scenario = dev["scenario_evidence"]["scenarios"][name]
        trade = scenario["trades"][0]
        ref_in = Decimal(trade["entry_reference_price"])
        ref_out = Decimal(trade["exit_reference_price"])
        entry_price = Decimal(trade["entry_price"])
        exit_price = Decimal(trade["exit_price"])
        quantity = Decimal(trade["quantity"])
        assert entry_price == q6(ref_in * (ONE + Decimal(adverse)))
        assert exit_price == q6(ref_out * (ONE - Decimal(adverse)))
        assert Decimal(trade["entry_notional"]) == q6(quantity * entry_price)
        entry_notional = Decimal(trade["entry_notional"])
        entry_fee = q6(entry_notional * Decimal("0.0013"))
        exit_notional = q6(quantity * exit_price)
        exit_fee = q6(exit_notional * Decimal("0.0013"))
        assert Decimal(trade["entry_fee"]) == entry_fee
        assert Decimal(trade["exit_fee"]) == exit_fee
        assert Decimal(trade["fees"]) == q6(entry_fee + exit_fee)
        reference_notional = quantity * (ref_in + ref_out)
        assert abs(
            Decimal(trade["spread_cost"]) - reference_notional * Decimal(spread_rate)
        ) <= Decimal("0.000005")
        assert abs(
            Decimal(trade["slippage_cost"]) - reference_notional * Decimal(slip_rate)
        ) <= Decimal("0.000005")
        assert abs(
            Decimal(trade["impact_cost"]) - reference_notional * Decimal(impact_rate)
        ) <= Decimal("0.000005")
        gross = q6((ref_out - ref_in) * quantity)
        net_cash = q6((exit_notional - exit_fee) - (entry_notional + entry_fee))
        total_cost = q6(
            Decimal(trade["fees"])
            + Decimal(trade["spread_cost"])
            + Decimal(trade["slippage_cost"])
            + Decimal(trade["impact_cost"])
        )
        assert Decimal(trade["gross_pnl"]) == gross
        assert Decimal(trade["net_pnl"]) == net_cash
        assert Decimal(trade["total_cost"]) == total_cost
        assert Decimal(trade["net_pnl"]) == q6(gross - total_cost)
        planned = Decimal(trade["planned_risk_amount"])
        assert planned == Decimal("10.000000")
        assert Decimal(trade["realized_r"]) == q6(net_cash / planned)
        risk_amount = q6(quantity * (entry_price - Decimal(trade["initial_stop_fill"])))
        assert Decimal(trade["initial_risk_amount"]) == risk_amount
        assert risk_amount <= planned
        assert Decimal(trade["effective_risk_at_entry_pct"]) == q6(risk_amount / Decimal("1000"))
        assert Decimal(trade["effective_risk_at_entry_pct"]) <= Decimal("0.01")
        # Equity and curve identities.
        assert Decimal(scenario["final_equity"]) == Decimal("1000") + Decimal(trade["net_pnl"])
        assert scenario["mark_to_market_curve"][-1]["equity"] == scenario["final_equity"]
        for row in scenario["mark_to_market_curve"]:
            assert Decimal(row["equity"]) == q6(
                Decimal(row["cash"]) + Decimal(row["position_value"])
            )

    base = dev["scenario_evidence"]["scenarios"]["base"]["trades"][0]
    assert base["entry_price"] == "250.300000"
    assert base["exit_price"] == "259.688000"
    assert base["quantity"] == "1.888802"
    assert base["entry_notional"] == "472.767141"
    assert base["gross_pnl"] == "18.888020"
    assert base["fees"] == "1.252246"
    assert base["total_cost"] == "2.408193"
    assert base["net_pnl"] == "16.479827"
    assert base["realized_r"] == "1.647983"


def test_independent_short_pair_is_inconclusive_not_pass(
    small_pair: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    dev, val = small_pair
    combined = combine_period_results(copy.deepcopy(dev), copy.deepcopy(val))
    gates = {g["gate_id"]: g["status"] for g in combined["gates"]}
    assert gates["G2"] == "INCONCLUSIVE"
    assert combined["decision"] == "INCONCLUSIVE"
    assert combined["candidate"]["trade_count"] == 2
    assert combined["candidate"]["validation_trade_count"] == 1
    assert combined["statistics"]["trade"]["entry_quarter_count"] == 2


def test_independent_losing_stop_and_gap_trade_equations() -> None:
    """Hand-check losing normal-stop and gap-through-stop trades in base costs."""
    entry_ref = Decimal("250.000000")
    atr = Decimal("2.500000")
    fee_rate = Decimal("0.0013")
    adverse_rate = Decimal("0.0012")
    planned = Decimal("10.000000")
    entry_price = q6(entry_ref * (ONE + adverse_rate))
    stop_trigger = q6(entry_price - Decimal("2") * atr)
    stop_fill = q6(stop_trigger * (ONE - adverse_rate))
    risk_unit = entry_price - stop_fill
    candidates = {
        "risk": planned / risk_unit,
        "exposure": Decimal("500") / entry_price,
        "cash": Decimal("1000") / (entry_price * (ONE + fee_rate)),
    }
    quantity = (min(candidates.values()) / Q).to_integral_value(rounding="ROUND_DOWN") * Q
    entry_notional = q6(quantity * entry_price)
    entry_fee = q6(entry_notional * fee_rate)
    initial_risk = q6(quantity * (entry_price - stop_fill))

    # A stop reference at or below every scenario's stop trigger is required by
    # the frozen cross-scenario validator; base-cost classification is therefore
    # gap-through for both a near-trigger gap and a severe adverse gap.
    cases = (
        ("near-gap-stop", Decimal("245.000000"), 1, 0),
        ("severe-gap-stop", Decimal("230.000000"), 1, 0),
    )
    for name, exit_ref, expected_gaps, expected_normal in cases:
        artifact = make_artifact(
            label="development",
            specs=[
                TradeSpec(
                    entry_index=2,
                    exit_index=3,
                    entry_ref=str(entry_ref),
                    exit_ref=str(exit_ref),
                    atr=str(atr),
                    exit_reason="stop_loss",
                )
            ],
        )
        trade = artifact["scenario_evidence"]["scenarios"]["base"]["trades"][0]
        exit_price = q6(exit_ref * (ONE - adverse_rate))
        exit_notional = q6(quantity * exit_price)
        exit_fee = q6(exit_notional * fee_rate)
        gross = q6((exit_ref - entry_ref) * quantity)
        fees = q6(entry_fee + exit_fee)
        net = q6((exit_notional - exit_fee) - (entry_notional + entry_fee))
        total_cost = q6(gross - net)
        assert trade["entry_price"] == str(entry_price), name
        assert trade["exit_price"] == str(exit_price), name
        assert trade["quantity"] == str(quantity), name
        assert trade["entry_notional"] == str(entry_notional), name
        assert trade["exit_price"] == str(exit_price), name
        assert trade["gross_pnl"] == str(gross), name
        assert trade["fees"] == str(fees), name
        assert trade["net_pnl"] == str(net), name
        assert Decimal(trade["total_cost"]) == total_cost, name
        assert Decimal(trade["net_pnl"]) == q6(gross - Decimal(trade["total_cost"])), name
        assert Decimal(trade["gross_pnl"]) < ZERO, name
        assert trade["initial_risk_amount"] == str(initial_risk), name
        assert Decimal(trade["realized_r"]) == q6(net / planned), name
        assert Decimal(trade["realized_r"]) < ZERO, name
        assert artifact["candidate"]["final_equity"] == str(q6(Decimal("1000") + net))
        assert artifact["scenario_evidence"]["scenarios"]["base"]["mark_to_market_curve"][-1][
            "equity"
        ] == str(q6(Decimal("1000") + net))
        assert artifact["gap_stop_report"]["gap_through_stop_count"] == expected_gaps
        assert artifact["gap_stop_report"]["normal_stop_loss_count"] == expected_normal
        if expected_gaps:
            assert Decimal(
                artifact["gap_stop_report"]["gap_through_stop_loss_beyond_initial_risk"]
            ) == q6(-net - initial_risk)
        validated = validate_source_artifact(artifact, expected_label="development")
        assert validated.final_equity == q6(Decimal("1000") + net)
        # The explicit frozen optimistic zero-impact assumption is permitted and
        # enforced, while base/conservative impact remains positive.
        optimistic = artifact["scenario_evidence"]["scenarios"]["optimistic"]["trades"][0]
        assert optimistic["impact_cost"] == "0.000000"
        base = artifact["scenario_evidence"]["scenarios"]["base"]["trades"][0]
        assert Decimal(base["impact_cost"]) > ZERO
        conservative = artifact["scenario_evidence"]["scenarios"]["conservative"]["trades"][0]
        assert Decimal(conservative["impact_cost"]) > ZERO


def test_sample_exposure_binding_fixture_is_economically_valid() -> None:
    """Independent tight-stop fixture exercises the 50% exposure sizing cap."""
    specs = [
        TradeSpec(
            entry_index=2,
            exit_index=3,
            entry_ref="250.000000",
            exit_ref="300.000000",
            atr="0.500000",
            close="248.000000",
            target="300.000000",
        )
    ]
    art = make_artifact(label="development", specs=specs)
    trade = art["scenario_evidence"]["scenarios"]["base"]["trades"][0]
    assert trade["cap_binding"] == "exposure"
    entry_price = Decimal(trade["entry_price"])
    planned = Decimal("10")
    risk_unit = entry_price - Decimal(trade["initial_stop_fill"])
    expected = min(
        planned / risk_unit,
        Decimal("1000") * Decimal("0.5") / entry_price,
        Decimal("1000") / (entry_price * Decimal("1.0013")),
    )
    expected_qty = (expected / Q).to_integral_value(rounding="ROUND_DOWN") * Q
    assert Decimal(trade["quantity"]) == expected_qty
    validated = validate_source_artifact(copy.deepcopy(art), expected_label="development")
    assert validated.trades[0]["cap_binding"] == "exposure"


# ---------------------------------------------------------------------------
# R1 and Stage 3AV-A1/A2 configuration provenance attacks
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "mutator",
    [
        lambda a: a.__setitem__("config_hash", None),
        lambda a: a.__setitem__("config_hash", ""),
        lambda a: a.__setitem__("config_hash", "   "),
        lambda a: a.__setitem__("config_hash", "0" * 64),
        lambda a: a.__setitem__("config_hash", FROZEN_CONFIG_HASH.upper()),
        lambda a: a.__setitem__("config_hash", FROZEN_CONFIG_HASH + " "),
        lambda a: a.__setitem__("config_hash", True),
        lambda a: a.__setitem__("config_hash", 123),
        lambda a: a.__setitem__("config_hash", [FROZEN_CONFIG_HASH]),
        lambda a: a.pop("config_hash"),
        lambda a: a.__setitem__("config_hash", type("S", (str,), {})(FROZEN_CONFIG_HASH)),
    ],
    ids=[
        "null",
        "empty",
        "spaces",
        "zero",
        "uppercase",
        "trailing-space",
        "bool",
        "int",
        "list",
        "missing",
        "str-subclass",
    ],
)
def test_stage3av_a2_config_hash_must_be_exact_nonempty_string(
    small_pair: tuple[dict[str, Any], dict[str, Any]], mutator: Any
) -> None:
    for side in (0, 1):
        artifact = copy.deepcopy(small_pair[side])
        mutator(artifact)
        label = "development" if side == 0 else "validation"
        with pytest.raises((ValueError, FrozenConfigurationError)):
            validate_source_artifact(artifact, expected_label=label)


@pytest.mark.parametrize(
    "id,mutator",
    [
        ("initial-equity-short", lambda c: c.__setitem__("initial_equity", "1000")),
        ("initial-equity-decimal", lambda c: c.__setitem__("initial_equity", "1000.0")),
        ("initial-equity-leading-zero", lambda c: c.__setitem__("initial_equity", "01000.000000")),
        (
            "cost-fee-short",
            lambda c: c["cost_scenarios_bp_per_side"]["base"].__setitem__("fee_bp", "13.0"),
        ),
        ("max-dd-alt", lambda c: c.__setitem__("max_drawdown", "0.400")),
        (
            "split-z",
            lambda c: c["splits"]["development"].__setitem__("start", "2021-01-01T00:00:00Z"),
        ),
        ("block-days-tuple", lambda c: c.__setitem__("block_sensitivity_days", (14, 28, 56))),
        (
            "authorized-reordered",
            lambda c: c.__setitem__("authorized_periods", ["validation", "development"]),
        ),
        ("forbidden-missing", lambda c: c.__setitem__("forbidden_periods", ["quarantine"])),
        (
            "split-unauthorized",
            lambda c: c["splits"]["development"].__setitem__("authorized", False),
        ),
        ("threshold-changed", lambda c: c.__setitem__("max_drawdown", "0.5")),
        ("extra-field", lambda c: c.__setitem__("unexpected", 1)),
        ("missing-field", lambda c: c.pop("bootstrap_seed")),
        ("workers-changed", lambda c: c.__setitem__("workers", 2)),
    ],
)
def test_stage3av_a2_embedded_config_exact_identity_mutations_rejected(
    small_pair: tuple[dict[str, Any], dict[str, Any]], id: str, mutator: Any
) -> None:
    for side in (0, 1):
        artifact = copy.deepcopy(small_pair[side])
        mutator(artifact["config"])
        label = "development" if side == 0 else "validation"
        with pytest.raises((ValueError, FrozenConfigurationError)):
            validate_source_artifact(artifact, expected_label=label)


def test_stage3av_a2_top_level_cost_table_alternate_serialization_rejected(
    small_pair: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    for mutator in (
        lambda a: a["cost_scenarios_bp_per_side"]["base"].__setitem__("fee_bp", "13.0"),
        lambda a: a["cost_scenarios_bp_per_side"]["base"].__setitem__("round_trip_bp", "51"),
        lambda a: a["cost_scenarios_bp_per_side"].__setitem__("extra", {}),
    ):
        dev = copy.deepcopy(small_pair[0])
        mutator(dev)
        with pytest.raises((ValueError, FrozenConfigurationError)):
            validate_source_artifact(dev, expected_label="development")


def test_stage3av_a1_forged_config_subclass_rejected_without_override_calls() -> None:
    calls: list[str] = []

    class ForgedConfig(EvaluationConfig):
        def validate(self) -> None:
            calls.append("validate")

        def canonical_dict(self) -> dict[str, Any]:
            calls.append("canonical_dict")
            return {}

        def canonical_json(self) -> str:
            calls.append("canonical_json")
            return "{}"

        def config_hash(self) -> str:
            calls.append("config_hash")
            return FROZEN_CONFIG_HASH

    forged = ForgedConfig(
        initial_equity=Decimal("1000000"),
        sample_pass_min_total=1,
        sample_pass_min_validation=1,
        sample_pass_min_entry_quarters=1,
    )
    calls_expected = [
        lambda: validate_config(forged),
        lambda: canonical_dict_for_config(forged),
        lambda: canonical_json_for_config(forged),
        lambda: config_hash_for_config(forged),
        lambda: artifact_config_dict(forged),
        lambda: evaluate_candles([], period_label="synthetic", config=forged),
        lambda: combine_period_results({}, {}, config=forged),
        lambda: trade_statistics([], forged),
        lambda: risk_limits_ok([], forged),
        lambda: fold_statistics([], total_bars=0, config=forged),
        lambda: portfolio_bootstraps([], forged),
        lambda: run_authorized_evaluation(period="development", config=forged),
        lambda: run_authorized_development_and_validation(config=forged),
        lambda: reproducibility_manifest(forged),
        lambda: build_gate_table(
            GateMetrics(
                trade_count=60,
                validation_trade_count=20,
                entry_quarter_count=8,
                gross_expectancy_bp=100.0,
                gross_expectancy_ci_low_bp=60.0,
                net_expectancy_r=1.0,
                net_expectancy_ci_low_r=0.2,
                net_expectancy_ci_high_r=2.0,
                portfolio_block_mean=0.1,
                portfolio_block_ci_low=0.01,
                portfolio_block_ci_high=0.2,
                net_return_optimistic=0.1,
                net_return_base=0.08,
                net_return_conservative=0.03,
                max_drawdown=0.1,
                candidate_return=0.08,
                cash_return=0.0,
                exposure_matched_return=0.02,
                top1_gross_win_share=0.2,
                top3_gross_win_share=0.5,
                ex_top3_gross_win_share=0.5,
                ex_top3_net_pnl="1.000000",
                stability_pass=True,
                non_negative_fold_count=4,
                max_fold_net_pnl_share=0.3,
                cost_monotonic=True,
                risk_limits_ok=True,
                accounting_and_timing_integrity_ok=True,
            ),
            forged,
        ),
    ]
    for call in calls_expected:
        with pytest.raises(FrozenConfigurationError):
            call()
    assert calls == []


@pytest.mark.parametrize(
    "field_name,new_value",
    [
        ("initial_equity", Decimal("1001")),
        ("default_cost_scenario", "optimistic"),
        ("bootstrap_resamples", 9999),
        ("bootstrap_seed", 1),
        ("confidence_level", Decimal("0.90")),
        ("block_days", 14),
        ("block_sensitivity_days", (14, 28, 57)),
        ("sample_admissibility_min_total", 39),
        ("sample_admissibility_min_validation", 14),
        ("sample_pass_min_total", 59),
        ("sample_pass_min_validation", 19),
        ("sample_pass_min_entry_quarters", 7),
        ("gross_edge_floor_bp", Decimal("95")),
        ("gross_ci_floor_bp", Decimal("49")),
        ("max_drawdown", Decimal("0.50")),
        ("max_top1_gross_win_share", Decimal("0.60")),
        ("stability_folds", 3),
        ("min_non_negative_folds", 1),
        ("max_fold_net_pnl_share", Decimal("0.80")),
        ("workers", 2),
        ("ram_target_gb", 5),
        ("ram_hard_limit_gb", 7),
        ("historical_evaluation_enabled", True),
        ("test_period_authorization_enabled", True),
    ],
)
def test_stage3av_a1_every_frozen_config_field_mutation_rejected(
    field_name: str, new_value: Any
) -> None:
    mutated = replace(FROZEN_CONFIG, **{field_name: new_value})
    with pytest.raises(FrozenConfigurationError):
        validate_config(mutated)
    with pytest.raises(FrozenConfigurationError):
        config_hash_for_config(mutated)


def test_r1_key_order_and_duplicate_identity_json_effective_value(
    small_pair: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    """Canonical reconstruction is independent of mapping insertion order."""
    dev = copy.deepcopy(small_pair[0])
    dev["config"] = dict(reversed(list(dev["config"].items())))
    validated = validate_source_artifact(dev, expected_label="development")
    assert validated.label == "development"
    # JSON duplicate keys collapse to the last occurrence at parse time; the
    # effective mapping must still pass exact validation. A last invalid
    # duplicate cannot be hidden behind an earlier valid occurrence.
    duplicate_valid = '{"config_hash": "bad", "config_hash": "' + FROZEN_CONFIG_HASH + '"}'
    parsed_valid = json.loads(duplicate_valid)
    dev_valid = copy.deepcopy(small_pair[0])
    dev_valid["config_hash"] = parsed_valid["config_hash"]
    validate_source_artifact(dev_valid, expected_label="development")
    duplicate_bad = '{"config_hash": "' + FROZEN_CONFIG_HASH + '", "config_hash": "bad"}'
    parsed_bad = json.loads(duplicate_bad)
    dev_bad = copy.deepcopy(small_pair[0])
    dev_bad["config_hash"] = parsed_bad["config_hash"]
    with pytest.raises(FrozenConfigurationError):
        validate_source_artifact(dev_bad, expected_label="development")
    # Canonical JSON is invariant under dict insertion order for exact config.
    canonical = canonical_dict_for_config(FROZEN_CONFIG)
    reordered = dict(reversed(list(canonical.items())))
    canonical_text = json.dumps(canonical, sort_keys=True, separators=(",", ":"), default=str)
    reordered_text = json.dumps(reordered, sort_keys=True, separators=(",", ":"), default=str)
    assert canonical_text == reordered_text
    assert canonical_text == canonical_json_for_config(FROZEN_CONFIG)
    assert hashlib.sha256(canonical_text.encode()).hexdigest() == FROZEN_CONFIG_HASH


@pytest.mark.parametrize("side", [0, 1])
def test_r1_combined_rejects_config_identity_tamper_on_either_side(
    small_pair: tuple[dict[str, Any], dict[str, Any]], side: int
) -> None:
    dev, val = copy.deepcopy(small_pair)
    artifact = dev if side == 0 else val
    artifact["config"]["max_drawdown"] = "0.50"
    with pytest.raises((ValueError, FrozenConfigurationError)):
        combine_period_results(dev, val)
    dev2, val2 = copy.deepcopy(small_pair)
    artifact2 = dev2 if side == 0 else val2
    artifact2["config_hash"] = "0" * 64
    with pytest.raises((ValueError, FrozenConfigurationError)):
        combine_period_results(dev2, val2)


# ---------------------------------------------------------------------------
# R2 source report validation and residual bypass probes
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "id,mutator",
    [
        (
            "summary-net-return",
            lambda a: a["statistics"]["scenario_summaries"]["base"].__setitem__(
                "net_return", 999.0
            ),
        ),
        (
            "summary-final-equity",
            lambda a: a["statistics"]["scenario_summaries"]["base"].__setitem__(
                "final_equity", "9999.000000"
            ),
        ),
        (
            "summary-missing-key",
            lambda a: a["statistics"]["scenario_summaries"]["base"].pop("trade_count"),
        ),
        (
            "summary-extra-key",
            lambda a: a["statistics"]["scenario_summaries"]["base"].__setitem__("extra", 1),
        ),
        (
            "cost-sensitivity-flag",
            lambda a: a["statistics"]["cost_sensitivity"].__setitem__("optimistic_ge_base", False),
        ),
        ("risk-flag", lambda a: a["statistics"].__setitem__("risk_limits_ok", False)),
        ("ledger-ok", lambda a: a["ledger_audit"]["base"].__setitem__("ok", False)),
        (
            "ledger-cash",
            lambda a: a["ledger_audit"]["base"].__setitem__("cash_final_replayed", "1.000000"),
        ),
        ("ledger-errors", lambda a: a["ledger_audit"]["base"].__setitem__("errors", ["x"])),
        (
            "ledger-scenario-count",
            lambda a: a["ledger_audit"]["by_scenario"]["base"].__setitem__("trade_count", 99),
        ),
        ("candidate-net-return", lambda a: a["candidate"].__setitem__("net_return", 999.0)),
        (
            "candidate-final-equity",
            lambda a: a["candidate"].__setitem__("final_equity", "1.000000"),
        ),
        ("candidate-trade-count", lambda a: a["candidate"].__setitem__("trade_count", 99)),
        ("candidate-decision-pass", lambda a: a.__setitem__("decision", "PASS")),
        ("decision-fail", lambda a: a.__setitem__("decision", "FAIL")),
        (
            "benchmark-full-return",
            lambda a: a["benchmarks"]["buy_and_hold_full"].__setitem__("total_return", -999.0),
        ),
        (
            "benchmark-feature-price",
            lambda a: a["benchmarks"]["buy_and_hold_full"].__setitem__(
                "entry_reference_price", "-1.000000"
            ),
        ),
        (
            "benchmark-alias",
            lambda a: a["benchmarks"]["buy_and_hold_exposure_matched"].__setitem__(
                "total_return", 5.0
            ),
        ),
        (
            "benchmark-exposure",
            lambda a: a["benchmarks"].__setitem__("candidate_mean_exposure_fraction", 0.99),
        ),
        ("gap-count", lambda a: a["gap_stop_report"].__setitem__("gap_through_stop_count", 1)),
        (
            "regime-half-net",
            lambda a: a["regime_analysis"]["by_calendar_half_year"][
                next(iter(a["regime_analysis"]["by_calendar_half_year"]))
            ].__setitem__("net_pnl", "1.000000"),
        ),
        (
            "scenario-curve-cash",
            lambda a: a["scenario_evidence"]["scenarios"]["base"]["mark_to_market_curve"][
                0
            ].__setitem__("cash", "999.000000"),
        ),
        (
            "candidate-trade-mismatch",
            lambda a: a["candidate"]["trades"][0].__setitem__("net_pnl", "1.000000"),
        ),
        (
            "candidate-event-mismatch",
            lambda a: a["candidate"]["events"][0].__setitem__("close", "999.000000"),
        ),
        (
            "candidate-curve-mismatch",
            lambda a: a["candidate"]["mark_to_market_curve"][-1].__setitem__("cash", "1.000000"),
        ),
    ],
)
def test_r2_tampered_source_report_claims_rejected(
    small_pair: tuple[dict[str, Any], dict[str, Any]], id: str, mutator: Any
) -> None:
    for side in (0, 1):
        artifact = copy.deepcopy(small_pair[side])
        mutator(artifact)
        label = "development" if side == 0 else "validation"
        with pytest.raises((ValueError, FrozenConfigurationError)):
            validate_source_artifact(artifact, expected_label=label)


def test_r2_source_gates_and_gate_metrics_are_ignored_not_consumed(
    small_pair: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    dev, val = copy.deepcopy(small_pair)
    baseline = combine_period_results(copy.deepcopy(dev), copy.deepcopy(val))
    dev["gates"] = [{"gate_id": f"G{i}", "status": "PASS"} for i in range(1, 15)]
    dev["gate_metrics"] = {"forged": True}
    val["gates"] = [{"gate_id": "G1", "status": "FAIL"}]
    val["gate_metrics"] = {"forged": True}
    validate_source_artifact(dev, expected_label="development")
    validate_source_artifact(val, expected_label="validation")
    combined = combine_period_results(dev, val)
    assert combined["gates"] == baseline["gates"]
    assert combined["decision"] == baseline["decision"]
    assert combined["gate_metrics"] == baseline["gate_metrics"]


@pytest.mark.xfail(strict=True, reason="STAGE3AZ-F1: _close_float accepts NaN report floats")
@pytest.mark.parametrize(
    "mutator",
    [
        lambda a: a["statistics"]["scenario_summaries"]["base"].__setitem__(
            "net_return", float("nan")
        ),
        lambda a: a["candidate"].__setitem__("net_return", float("nan")),
        lambda a: a["benchmarks"]["buy_and_hold_full"].__setitem__("total_return", float("nan")),
        lambda a: a["benchmarks"]["cash"].__setitem__("max_drawdown", float("nan")),
        lambda a: a["regime_analysis"]["by_calendar_half_year"][
            next(iter(a["regime_analysis"]["by_calendar_half_year"]))
        ].__setitem__("gross_expectancy_bp", float("nan")),
        lambda a: a["statistics"]["trade"].__setitem__("gross_expectancy_bp", float("nan")),
    ],
    ids=["summary", "candidate", "benchmark", "cash", "regime-half", "trade-stat"],
)
def test_r2_nan_in_source_report_fields_must_be_rejected(
    small_pair: tuple[dict[str, Any], dict[str, Any]], mutator: Any
) -> None:
    dev = copy.deepcopy(small_pair[0])
    mutator(dev)
    with pytest.raises((ValueError, FrozenConfigurationError)):
        validate_source_artifact(dev, expected_label="development")


def test_r2_regime_context_forgery_is_accepted_and_published(
    small_pair: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    dev, val = copy.deepcopy(small_pair)
    forged = dev["regime_analysis"]["by_trend_context"]["mild_uptrend"]
    forged["gross_expectancy_bp"] = 999999.0
    forged["net_expectancy_r"] = "not-a-number"
    forged["win_rate"] = 0.999
    dev["regime_analysis"]["unexpected_top_level"] = {"forged": [1, 2, 3]}
    validate_source_artifact(dev, expected_label="development")
    combined = combine_period_results(dev, val)
    published = combined["regime_analysis"]["period_context_reports"]["development"]
    row = published["by_trend_context"]["mild_uptrend"]
    assert row["gross_expectancy_bp"] == 999999.0
    assert row["net_expectancy_r"] == "not-a-number"
    assert row["win_rate"] == 0.999
    assert published["unexpected_top_level"] == {"forged": [1, 2, 3]}
    # Even a NaN context expectation is accepted by validation and would be
    # emitted in the combined context report.
    dev2 = copy.deepcopy(small_pair[0])
    dev2["regime_analysis"]["by_trend_context"]["mild_uptrend"]["gross_expectancy_bp"] = float(
        "nan"
    )
    validate_source_artifact(dev2, expected_label="development")


@pytest.mark.xfail(
    strict=True, reason="STAGE3AZ-F3: regime context expectation fields are not validated"
)
def test_r2_regime_context_metrics_must_be_rejected_when_forged(
    small_pair: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    dev = copy.deepcopy(small_pair[0])
    dev["regime_analysis"]["by_trend_context"]["mild_uptrend"]["gross_expectancy_bp"] = 999999.0
    with pytest.raises(ValueError):
        validate_source_artifact(dev, expected_label="development")


def test_r2_extra_top_level_key_and_decision_str_subclass_accepted_schema_gap(
    small_pair: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    dev = copy.deepcopy(small_pair[0])

    class DecisionStr(str):
        pass

    dev["decision"] = DecisionStr("INCONCLUSIVE")
    dev["unexpected_extra"] = {"arbitrary": True}
    validated = validate_source_artifact(dev, expected_label="development")
    assert validated.decision == "INCONCLUSIVE"


def test_toctou_aliasing_of_regime_analysis_and_output_isolation(
    small_pair: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    dev, val = copy.deepcopy(small_pair)
    validated = validate_source_artifact(dev, expected_label="development")
    assert validated.regime_analysis is dev["regime_analysis"]
    dev["regime_analysis"]["by_trend_context"]["mild_uptrend"]["gross_expectancy_bp"] = -12345.0
    assert (
        validated.regime_analysis["by_trend_context"]["mild_uptrend"]["gross_expectancy_bp"]
        == -12345.0
    )
    # combine_period_results returns a deep copy, so later source mutation does
    # not alter an already returned combined output.
    combined = combine_period_results(copy.deepcopy(small_pair[0]), copy.deepcopy(small_pair[1]))
    before = combined["regime_analysis"]["period_context_reports"]["development"][
        "by_trend_context"
    ]["mild_uptrend"]["gross_expectancy_bp"]
    dev_again = copy.deepcopy(small_pair[0])
    combined2 = combine_period_results(dev_again, copy.deepcopy(small_pair[1]))
    dev_again["regime_analysis"]["by_trend_context"]["mild_uptrend"]["gross_expectancy_bp"] = (
        424242.0
    )
    assert (
        combined2["regime_analysis"]["period_context_reports"]["development"]["by_trend_context"][
            "mild_uptrend"
        ]["gross_expectancy_bp"]
        == before
    )


# ---------------------------------------------------------------------------
# R3 economic, accounting, risk, curve and lifecycle invariants
# ---------------------------------------------------------------------------


def _trade_and_events(
    art: dict[str, Any], scenario: str = "base"
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    base = art["scenario_evidence"]["scenarios"][scenario]
    return base["trades"][0], base["events"]


@pytest.mark.parametrize(
    "id,mutator",
    [
        ("negative-quantity", lambda t, ev: t.__setitem__("quantity", "-1.000000")),
        ("zero-quantity", lambda t, ev: t.__setitem__("quantity", "0.000000")),
        ("off-step-quantity", lambda t, ev: t.__setitem__("quantity", "1.8888029")),
        ("negative-entry-ref", lambda t, ev: t.__setitem__("entry_reference_price", "-250.000000")),
        ("zero-exit-ref", lambda t, ev: t.__setitem__("exit_reference_price", "0.000000")),
        ("entry-fill-mismatch", lambda t, ev: t.__setitem__("entry_price", "250.300001")),
        ("exit-fill-mismatch", lambda t, ev: t.__setitem__("exit_price", "259.688001")),
        ("entry-notional-mismatch", lambda t, ev: t.__setitem__("entry_notional", "472.767142")),
        ("gross-mismatch", lambda t, ev: t.__setitem__("gross_pnl", "18.888021")),
        ("fees-mismatch", lambda t, ev: t.__setitem__("fees", "1.252247")),
        ("entry-fee-mismatch", lambda t, ev: t.__setitem__("entry_fee", "0.614569")),
        ("spread-mismatch", lambda t, ev: t.__setitem__("spread_cost", "0.481655")),
        ("total-cost-mismatch", lambda t, ev: t.__setitem__("total_cost", "2.408194")),
        ("net-mismatch", lambda t, ev: t.__setitem__("net_pnl", "16.479828")),
        ("realized-r-mismatch", lambda t, ev: t.__setitem__("realized_r", "1.647984")),
        ("planned-risk-inflated", lambda t, ev: t.__setitem__("planned_risk_amount", "20.000000")),
        ("initial-risk-mismatch", lambda t, ev: t.__setitem__("initial_risk_amount", "10.500000")),
        (
            "effective-risk-over-limit",
            lambda t, ev: t.__setitem__("effective_risk_at_entry_pct", "0.010002"),
        ),
        ("cap-binding-wrong", lambda t, ev: t.__setitem__("cap_binding", "exposure")),
        ("target-below-2pct", lambda t, ev: t.__setitem__("target_price", "255.000000")),
        (
            "stop-trigger-mismatch",
            lambda t, ev: t.__setitem__("initial_stop_trigger", "245.300001"),
        ),
        ("stop-fill-mismatch", lambda t, ev: t.__setitem__("initial_stop_fill", "245.005641")),
        ("stop-exit-above-trigger", lambda t, ev: t.__setitem__("exit_reason", "stop_loss")),
        (
            "non-stop-below-trigger",
            lambda t, ev: t.__setitem__("exit_reference_price", "240.000000"),
        ),
        ("binary-float-net", lambda t, ev: t.__setitem__("net_pnl", 16.479827)),
        ("nan-string", lambda t, ev: t.__setitem__("net_pnl", "NaN")),
        ("holding-bars-wrong", lambda t, ev: t.__setitem__("holding_bars", 5)),
        ("startup-latency-violation", lambda t, ev: t.__setitem__("signal_bar_index", 0)),
    ],
)
def test_r3_economic_and_accounting_tampering_rejected(
    small_pair: tuple[dict[str, Any], dict[str, Any]], id: str, mutator: Any
) -> None:
    for side in (0, 1):
        pair = (copy.deepcopy(small_pair[0]), copy.deepcopy(small_pair[1]))
        trade, events = _trade_and_events(pair[side])
        mutator(trade, events)
        label = "development" if side == 0 else "validation"
        with pytest.raises((ValueError, FrozenConfigurationError)):
            validate_source_artifact(pair[side], expected_label=label)


def test_r3_all_cost_scenarios_each_revalidated(
    small_pair: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    for scenario in ("optimistic", "base", "conservative"):
        dev = copy.deepcopy(small_pair[0])
        trade = dev["scenario_evidence"]["scenarios"][scenario]["trades"][0]
        trade["net_pnl"] = "999.000000"
        with pytest.raises(ValueError):
            validate_source_artifact(dev, expected_label="development")


def test_r3_events_economic_and_lifecycle_mutations_rejected(
    small_pair: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    mutations = [
        lambda ev: ev[0].__setitem__("atr", "-2.500000"),
        lambda ev: ev[1].__setitem__("quantity", "9.999999"),
        lambda ev: ev[1].__setitem__("entry_price", "250.300001"),
        lambda ev: ev[1].__setitem__("stop", "245.000000"),
        lambda ev: ev[1].__setitem__("cap_binding", "cash"),
        lambda ev: ev[1].__setitem__("target", "999.000000"),
        lambda ev: ev[-1].__setitem__("fill", "260.000000"),
        lambda ev: ev[-1].__setitem__("net_pnl", "999.000000"),
        lambda ev: ev[-1].__setitem__("reason", "stop_loss"),
    ]
    for mutator in mutations:
        dev = copy.deepcopy(small_pair[0])
        _trade, events = _trade_and_events(dev)
        mutator(events)
        with pytest.raises(ValueError):
            validate_source_artifact(dev, expected_label="development")


def test_r3_curve_rows_cash_equity_and_negative_balances_rejected(
    small_pair: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    mutations = [
        lambda a: a["scenario_evidence"]["scenarios"]["base"]["mark_to_market_curve"][
            0
        ].__setitem__("cash", "999.000000"),
        lambda a: a["scenario_evidence"]["scenarios"]["base"]["mark_to_market_curve"][
            0
        ].__setitem__("position_value", "-1.000000"),
        lambda a: a["scenario_evidence"]["scenarios"]["base"]["mark_to_market_curve"][
            0
        ].__setitem__("equity", "1001.000000"),
        lambda a: a["scenario_evidence"]["scenarios"]["base"]["mark_to_market_curve"][
            0
        ].__setitem__("timestamp", "2021-01-01T00:00:00+00:00"),
        lambda a: a["scenario_evidence"]["scenarios"]["base"]["mark_to_market_curve"].pop(),
        lambda a: a["scenario_evidence"]["scenarios"]["base"]["mark_to_market_curve"][
            0
        ].__setitem__("extra", "x"),
    ]
    for mutator in mutations:
        dev = copy.deepcopy(small_pair[0])
        mutator(dev)
        with pytest.raises(ValueError):
            validate_source_artifact(dev, expected_label="development")


# ---------------------------------------------------------------------------
# Stage 3AZ-F2: arbitrary mark-to-market marks can flip G7 / combined decision
# ---------------------------------------------------------------------------


def _rewrite_open_curve(artifact: dict[str, Any], new_position: Decimal) -> dict[str, Any]:
    art = copy.deepcopy(artifact)
    for row in art["scenario_evidence"]["scenarios"]["base"]["mark_to_market_curve"]:
        if Decimal(row["position_value"]) > ZERO:
            row["position_value"] = str(q6(new_position))
            row["equity"] = str(q6(Decimal(row["cash"]) + new_position))
    art["candidate"]["mark_to_market_curve"] = copy.deepcopy(
        art["scenario_evidence"]["scenarios"]["base"]["mark_to_market_curve"]
    )
    curve = art["candidate"]["mark_to_market_curve"]
    fractions = [
        Decimal(row["position_value"]) / Decimal(row["equity"])
        if Decimal(row["equity"]) > ZERO
        else ZERO
        for row in curve
    ]
    average = sum(fractions, ZERO) / Decimal(len(curve))
    maximum = max(fractions)
    art["benchmarks"]["candidate_mean_exposure_fraction"] = float(average)
    art["benchmarks"]["candidate_exposure"]["average_exposure_fraction"] = float(average)
    art["benchmarks"]["candidate_exposure"]["max_equity_exposure_fraction"] = float(maximum)
    return art


def test_stage3az_f2_curve_mark_rewrite_flips_g7_and_combined_decision(
    big_pair: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    dev, val = copy.deepcopy(big_pair)
    low_mark = _rewrite_open_curve(dev, Decimal("0.000001"))
    validate_source_artifact(dev, expected_label="development")
    validate_source_artifact(low_mark, expected_label="development")
    original = combine_period_results(dev, copy.deepcopy(val))
    tampered = combine_period_results(low_mark, copy.deepcopy(val))
    original_g7 = {g["gate_id"]: g for g in original["gates"]}["G7"]
    tampered_g7 = {g["gate_id"]: g for g in tampered["gates"]}["G7"]
    assert original_g7["status"] == "PASS"
    assert tampered_g7["status"] == "FAIL"
    assert original["decision"] == "PASS"
    assert tampered["decision"] == "FAIL"
    # Reversing the tamper restores PASS without changing any trade/event/cash.
    restored = _rewrite_open_curve(low_mark, Decimal("472.000000"))
    combined_restored = combine_period_results(restored, copy.deepcopy(val))
    assert {g["gate_id"]: g for g in combined_restored["gates"]}["G7"]["status"] == "PASS"
    assert combined_restored["decision"] == "PASS"
    assert low_mark["candidate"]["trades"] == dev["candidate"]["trades"]
    assert low_mark["candidate"]["events"] == dev["candidate"]["events"]


@pytest.mark.xfail(strict=True, reason="STAGE3AZ-F2: curve marks are not bound to market data")
def test_stage3az_f2_gate_decision_must_not_depend_on_unbound_curve_marks(
    big_pair: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    dev, val = copy.deepcopy(big_pair)
    low_mark = _rewrite_open_curve(dev, Decimal("0.000001"))
    original = combine_period_results(dev, copy.deepcopy(val))
    tampered = combine_period_results(low_mark, copy.deepcopy(val))
    assert tampered["decision"] == original["decision"]


# ---------------------------------------------------------------------------
# Stage 3AV-B1/B2/B3: duplicate, split/sample, and lifecycle attacks
# ---------------------------------------------------------------------------


def test_stage3av_b1_formatting_duplicates_conflicts_and_exact_decimals_rejected(
    small_pair: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    dev = copy.deepcopy(small_pair[0])
    row = copy.deepcopy(dev["candidate"]["trades"][0])
    assert canonical_decimal_string("250.000000", field_name="x") == canonical_decimal_string(
        "250", field_name="x"
    )
    assert canonical_decimal_string("1.888802000", field_name="x") == canonical_decimal_string(
        "1.888802", field_name="x"
    )
    assert canonical_decimal_string("1.8888029", field_name="x") != canonical_decimal_string(
        "1.888803", field_name="x"
    )
    for bad_value in (1.25, True, "NaN", "Infinity", "", "1e9999"):
        if bad_value == "1e9999":
            # exponent is syntactically exact but unsupported by the cap
            with pytest.raises(ValueError):
                canonical_decimal_string(bad_value, field_name="x")
        else:
            with pytest.raises(ValueError):
                canonical_decimal_string(bad_value, field_name="x")

    # Formatting-variant duplicate with a new id and alternate timestamp form.
    duplicate = copy.deepcopy(row)
    duplicate["trade_id"] = 999
    duplicate["entry_reference_price"] = "250"
    duplicate["entry_price"] = "250.300000000"
    duplicate["signal_timestamp"] = duplicate["signal_timestamp"].replace("+00:00", "Z")
    with pytest.raises(ValueError):
        canonicalize_trades([row, duplicate], label="audit")
    # Same execution identity with a changed economic payload conflicts.
    conflict = copy.deepcopy(row)
    conflict["trade_id"] = 999
    conflict["net_pnl"] = "1.000000"
    with pytest.raises(ValueError):
        canonicalize_trades([row, conflict], label="audit")
    # Duplicate ids rejected.
    same_id = copy.deepcopy(row)
    same_id["net_pnl"] = "1.000000"
    with pytest.raises(ValueError):
        canonicalize_trades([row, same_id], label="audit")
    # Exact schema and scalar typing.
    extra = copy.deepcopy(row)
    extra["extra"] = 1
    with pytest.raises(ValueError):
        canonicalize_trade_record(extra, label="audit", index=0)
    float_field = copy.deepcopy(row)
    float_field["quantity"] = float(row["quantity"])
    with pytest.raises(ValueError):
        canonicalize_trade_record(float_field, label="audit", index=0)
    bool_field = copy.deepcopy(row)
    bool_field["trade_id"] = True
    with pytest.raises(ValueError):
        canonicalize_trade_record(bool_field, label="audit", index=0)


@pytest.mark.parametrize(
    "mutator",
    [
        lambda a: a["period"].__setitem__(
            "label", "validation" if a["period"]["label"] == "development" else "development"
        ),
        lambda a: a["period"].__setitem__("start", "2021-01-02T00:00:00+00:00"),
        lambda a: a["period"].__setitem__("end_exclusive", "2023-01-02T00:00:00+00:00"),
        lambda a: a["period"].__setitem__("bars_processed", 4379),
        lambda a: a["period"].__setitem__("authorized_historical_period", False),
        lambda a: a["period"].__setitem__("test_period_touched", True),
        lambda a: a["period"].__setitem__("quarantine_touched", True),
        lambda a: a["candidate"]["trades"][0].__setitem__(
            "entry_execution_timestamp", "2023-01-01T00:00:00+00:00"
        ),
        lambda a: a["candidate"]["trades"][0].__setitem__("signal_bar_index", 0),
        lambda a: a["statistics"]["trade"].__setitem__("trade_count", 60),
        lambda a: a["candidate"].__setitem__("bars_processed", 1),
    ],
)
def test_stage3av_b2_fabricated_period_labels_boundaries_and_counts_rejected(
    small_pair: tuple[dict[str, Any], dict[str, Any]], mutator: Any
) -> None:
    for side in (0, 1):
        artifact = copy.deepcopy(small_pair[side])
        mutator(artifact)
        label = "development" if side == 0 else "validation"
        with pytest.raises((ValueError, FrozenConfigurationError)):
            validate_source_artifact(artifact, expected_label=label)


def test_stage3av_b2_fabricated_splits_and_swapped_periods_rejected(
    small_pair: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    dev, val = copy.deepcopy(small_pair)
    with pytest.raises(ValueError):
        combine_period_results(val, dev)
    with pytest.raises(ValueError):
        combine_period_results(dev, dev)
    dev2 = copy.deepcopy(dev)
    dev2["period"]["start"] = "2021-01-02T00:00:00+00:00"
    with pytest.raises(ValueError):
        combine_period_results(dev2, val)


def test_stage3av_b3_lifecycle_reconciliation_attacks_rejected(
    small_pair: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    def mutate_events(fn: Any) -> dict[str, Any]:
        art = copy.deepcopy(small_pair[0])
        events = art["scenario_evidence"]["scenarios"]["base"]["events"]
        fn(events)
        return art

    attacks = [
        # Skipped event contradicting a completed trade.
        lambda ev: ev.insert(1, {"event": "entry_skipped", "bar": 2, "reason": "cash"}),
        # Entry fill without a pending signal.
        lambda ev: ev.pop(0),
        # Entry fill wrong latency.
        lambda ev: ev[1].__setitem__("bar", 3),
        # Missing exit fill (open position at end).
        lambda ev: ev.pop(-1),
        # Reused/duplicate entry fill.
        lambda ev: ev.insert(2, copy.deepcopy(ev[1])),
        # Exit fill before entry fill / chronological violation.
        lambda ev: ev.reverse(),
        # Unknown event reason.
        lambda ev: ev[-1].__setitem__("reason", "made_up"),
        # Contradictory minimum-target skip.
        lambda ev: ev.extend(
            [
                {
                    "event": "entry_signal",
                    "bar": 10,
                    "close": "250.000000",
                    "atr": "2.500000",
                    "target": "257.000000",
                },
                {
                    "event": "entry_skipped",
                    "bar": 11,
                    "reason": "minimum_target_gross_move",
                    "target": "260.000000",
                    "entry": "250.000000",
                },
            ]
        ),
        # Contradictory minimum-notional skip.
        lambda ev: ev.extend(
            [
                {
                    "event": "entry_signal",
                    "bar": 10,
                    "close": "250.000000",
                    "atr": "2.500000",
                    "target": "257.000000",
                },
                {
                    "event": "entry_skipped",
                    "bar": 11,
                    "reason": "minimum_notional",
                    "quantity": "1.000000",
                    "notional": "100.000000",
                },
            ]
        ),
        # Exit scheduled without an open position.
        lambda ev: ev.extend([{"event": "exit_scheduled", "bar": 12, "reason": "target"}]),
        # Duplicate entry signal for same bar.
        lambda ev: ev.insert(1, copy.deepcopy(ev[0])),
    ]
    for attack in attacks:
        art = mutate_events(attack)
        with pytest.raises(ValueError):
            validate_source_artifact(art, expected_label="development")


def test_stage3av_b3_valid_end_of_data_liquidation_only_on_final_bar(
    small_pair: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    bars = 4380
    final_trade = [
        TradeSpec(
            entry_index=bars - 2,
            exit_index=bars - 1,
            exit_reason="end_of_data_liquidation",
        )
    ]
    valid = make_artifact(label="development", specs=final_trade)
    validated = validate_source_artifact(valid, expected_label="development")
    assert validated.trades[0]["exit_reason"] == "end_of_data_liquidation"
    assert validated.trades[0]["exit_bar_index"] == bars - 1

    invalid_spec = [
        TradeSpec(
            entry_index=10,
            exit_index=11,
            exit_reason="end_of_data_liquidation",
        )
    ]
    # Building the fixture with a non-final liquidation is possible because the
    # fixture is intentionally not the validator; validation must reject it.
    invalid = make_artifact(label="development", specs=invalid_spec)
    with pytest.raises(ValueError):
        validate_source_artifact(invalid, expected_label="development")


# ---------------------------------------------------------------------------
# Combined processing, sample floors, alternate APIs and forbidden boundary
# ---------------------------------------------------------------------------


def test_combined_processing_reconciles_scaled_validation_and_pools(
    big_pair: tuple[dict[str, Any], dict[str, Any]],
    big_combined: dict[str, Any],
) -> None:
    dev, val = big_pair
    factor = Decimal(dev["candidate"]["final_equity"]) / Decimal("1000")
    dev_final = Decimal(dev["candidate"]["final_equity"])
    val_final = Decimal(val["candidate"]["final_equity"])
    chained = q6(dev_final * val_final / Decimal("1000"))
    pooled = sum((Decimal(row["net_pnl"]) for row in big_combined["candidate"]["trades"]), ZERO)
    assert big_combined["candidate"]["trade_count"] == 60
    assert big_combined["candidate"]["development_trade_count"] == 40
    assert big_combined["candidate"]["validation_trade_count"] == 20
    assert big_combined["candidate"]["final_equity"] == str(chained)
    assert big_combined["candidate"]["net_pnl_sum"] == str(q6(pooled))
    assert q6(Decimal("1000") + pooled) == chained
    assert big_combined["ledger_audit"]["pooled_monetary_reconciles"] is True
    assert big_combined["ledger_audit"]["ok"] is True
    assert big_combined["ledger_audit"]["validation_trade_money_scale_factor"] == str(factor)
    assert big_combined["candidate"]["mark_to_market_curve"][-1]["equity"] == str(chained)
    for dev_row, comb_row in zip(
        dev["scenario_evidence"]["scenarios"]["base"]["trades"],
        big_combined["candidate"]["trades"][:40],
        strict=True,
    ):
        assert Decimal(comb_row["net_pnl"]) == Decimal(dev_row["net_pnl"])
    val_trades = val["scenario_evidence"]["scenarios"]["base"]["trades"]
    for val_row, comb_row in zip(val_trades, big_combined["candidate"]["trades"][40:], strict=True):
        assert Decimal(comb_row["net_pnl"]) == Decimal(val_row["net_pnl"]) * factor
        assert Decimal(comb_row["quantity"]) == Decimal(val_row["quantity"])
        assert Decimal(comb_row["entry_price"]) == Decimal(val_row["entry_price"])
        assert Decimal(comb_row["realized_r"]) == Decimal(val_row["realized_r"])
    assert big_combined["decision"] == "PASS"
    assert all(g["status"] == "PASS" for g in big_combined["gates"])
    # Scenario returns and benchmarks chain independently.
    for name in ("optimistic", "base", "conservative"):
        expected = (
            ONE + Decimal(str(dev["statistics"]["scenario_summaries"][name]["net_return"]))
        ) * (ONE + Decimal(str(val["statistics"]["scenario_summaries"][name]["net_return"]))) - ONE
        observed = Decimal(
            str(big_combined["statistics"]["scenario_summaries"][name]["net_return"])
        )
        assert abs(observed - expected) <= Decimal("1e-14")
    expected_full = (ONE + Decimal(str(dev["benchmarks"]["buy_and_hold_full"]["total_return"]))) * (
        ONE + Decimal(str(val["benchmarks"]["buy_and_hold_full"]["total_return"]))
    ) - ONE
    assert abs(
        Decimal(str(big_combined["benchmarks"]["buy_and_hold_full"]["total_return"]))
        - expected_full
    ) <= Decimal("1e-14")
    assert json.dumps(big_combined, allow_nan=False)


def test_combined_output_is_deterministic_and_isolated(
    small_pair: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    dev, val = copy.deepcopy(small_pair)
    first = combine_period_results(dev, val)
    expected = copy.deepcopy(first)
    first["candidate"]["trades"][0]["net_pnl"] = "0.000000"
    dev["regime_analysis"]["by_trend_context"]["mild_uptrend"]["gross_expectancy_bp"] = 777.0
    again = combine_period_results(copy.deepcopy(small_pair[0]), copy.deepcopy(small_pair[1]))
    assert again == expected


def test_stage3av_b2_sample_floor_boundaries_derived_from_trades(
    big_pair: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    dev, val = big_pair
    cases = [
        (
            "39-dev-20-val",
            specs_across_quarters(label="development", count=39, quarters=quarter_starts(2021)),
            specs_across_quarters(label="validation", count=20, quarters=quarter_starts(2023)),
            "INCONCLUSIVE",
        ),
        (
            "40-dev-19-val",
            specs_across_quarters(label="development", count=40, quarters=quarter_starts(2021)),
            specs_across_quarters(label="validation", count=19, quarters=quarter_starts(2023)),
            "INCONCLUSIVE",
        ),
        (
            "40-dev-20-val-7-quarters",
            specs_across_quarters(label="development", count=40, quarters=quarter_starts(2021)),
            specs_across_quarters(
                label="validation", count=20, quarters=quarter_starts(2023, (1, 2, 3))
            ),
            "INCONCLUSIVE",
        ),
        (
            "39-dev-14-val-below-admissibility",
            specs_across_quarters(label="development", count=39, quarters=quarter_starts(2021)),
            specs_across_quarters(label="validation", count=14, quarters=quarter_starts(2023)),
            "INCONCLUSIVE",
        ),
    ]
    for name, dev_specs, val_specs, expected in cases:
        d = make_artifact(label="development", specs=dev_specs)
        v = make_artifact(label="validation", specs=val_specs)
        combined = combine_period_results(d, v)
        assert combined["decision"] == expected, name
        assert {g["gate_id"]: g for g in combined["gates"]}["G2"]["status"] == expected
    # Positive control uses the module pair.
    combined = combine_period_results(copy.deepcopy(dev), copy.deepcopy(val))
    assert combined["decision"] == "PASS"
    assert {g["gate_id"]: g for g in combined["gates"]}["G2"]["status"] == "PASS"


def _passing_gate_metrics() -> GateMetrics:
    return GateMetrics(
        trade_count=60,
        validation_trade_count=20,
        entry_quarter_count=8,
        gross_expectancy_bp=100.0,
        gross_expectancy_ci_low_bp=60.0,
        net_expectancy_r=1.0,
        net_expectancy_ci_low_r=0.2,
        net_expectancy_ci_high_r=2.0,
        portfolio_block_mean=0.1,
        portfolio_block_ci_low=0.01,
        portfolio_block_ci_high=0.2,
        net_return_optimistic=0.1,
        net_return_base=0.08,
        net_return_conservative=0.03,
        max_drawdown=0.1,
        candidate_return=0.08,
        cash_return=0.0,
        exposure_matched_return=0.02,
        top1_gross_win_share=0.2,
        top3_gross_win_share=0.5,
        ex_top3_gross_win_share=0.5,
        ex_top3_net_pnl="1.000000",
        stability_pass=True,
        non_negative_fold_count=4,
        max_fold_net_pnl_share=0.3,
        cost_monotonic=True,
        risk_limits_ok=True,
        accounting_and_timing_integrity_ok=True,
    )


def test_gate_thresholds_and_decision_precedence_independent() -> None:
    base = _passing_gate_metrics()
    gates, decision, _reason = build_gate_table(base, FROZEN_CONFIG)
    assert decision == "PASS"
    assert all(g.status == "PASS" for g in gates)

    cases = [
        ({"gross_expectancy_bp": 95.999}, "G3", "FAIL", "FAIL"),
        ({"gross_expectancy_ci_low_bp": 50.0}, "G4", "FAIL", "FAIL"),
        ({"net_expectancy_r": 0.0}, "G5", "FAIL", "FAIL"),
        ({"net_return_conservative": 0.0}, "G6", "FAIL", "FAIL"),
        ({"max_drawdown": 0.400001}, "G7", "FAIL", "FAIL"),
        ({"risk_limits_ok": False}, "G8", "FAIL", "FAIL"),
        ({"candidate_return": 0.02}, "G9", "FAIL", "FAIL"),
        ({"top1_gross_win_share": 0.500001}, "G11", "FAIL", "FAIL"),
        ({"stability_pass": False}, "G12", "FAIL", "FAIL"),
        ({"cost_monotonic": False}, "G13", "FAIL", "FAIL"),
        ({"trade_count": 59}, "G2", "INCONCLUSIVE", "INCONCLUSIVE"),
        ({"validation_trade_count": 19}, "G2", "INCONCLUSIVE", "INCONCLUSIVE"),
        ({"entry_quarter_count": 7}, "G2", "INCONCLUSIVE", "INCONCLUSIVE"),
        ({"accounting_and_timing_integrity_ok": False}, "G1", "FAIL", "FAIL"),
        (
            {
                "portfolio_block_mean": -0.01,
                "portfolio_block_ci_low": -0.1,
                "portfolio_block_ci_high": 0.1,
            },
            "G10",
            "INCONCLUSIVE",
            "INCONCLUSIVE",
        ),
    ]
    for changes, gate_id, gate_status, decision_status in cases:
        mutated = replace(base, **changes)
        gates, decision, _reason = build_gate_table(mutated, FROZEN_CONFIG)
        by_id = {g.gate_id: g for g in gates}
        assert by_id[gate_id].status == gate_status, (changes, gate_id)
        assert decision == decision_status, (changes, gate_id)


def test_stage3au_sample_size_override_absent_and_derived_only(
    small_pair: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    assert "sample_size" not in inspect.signature(evaluate_candles).parameters
    assert "sample_size" not in inspect.signature(combine_period_results).parameters
    assert "sample_size" not in inspect.signature(run_authorized_evaluation).parameters
    with pytest.raises(TypeError):
        evaluate_candles([], period_label="synthetic", sample_size=SampleSize(60, 20, 8))  # type: ignore[call-arg]
    dev = copy.deepcopy(small_pair[0])
    dev["statistics"]["trade"]["trade_count"] = 60
    with pytest.raises(ValueError):
        validate_source_artifact(dev, expected_label="development")


def test_forbidden_periods_ranges_and_loader_boundary_rejected_before_data(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for forbidden in ("quarantine", "test_untouched", "unknown"):
        with pytest.raises(ValueError):
            stage3as_data.assert_period_authorized(forbidden)
    with pytest.raises(ValueError):
        stage3as_data.assert_range_authorized(
            datetime(2023, 12, 31, tzinfo=UTC), datetime(2024, 1, 2, tzinfo=UTC)
        )
    with pytest.raises(ValueError):
        stage3as_data.assert_range_authorized(
            datetime(2023, 12, 31, tzinfo=UTC),
            datetime(2024, 7, 2, tzinfo=UTC),
        )
    with pytest.raises(ValueError):
        stage3as_data.assert_range_authorized(datetime(2023, 12, 31), datetime(2024, 1, 1))
    stage3as_data.assert_range_authorized(
        datetime(2021, 1, 1, tzinfo=UTC), datetime(2024, 1, 1, tzinfo=UTC)
    )
    calls: list[str] = []
    monkeypatch.setattr(
        stage3as_data,
        "file_sha256",
        lambda _path: calls.append("hash"),
    )
    with pytest.raises(ValueError, match="forbidden"):
        stage3as_data.load_authorized_candles(
            period="quarantine", dataset_path="/nonexistent/should-not-open.json"
        )
    assert calls == []
    monkeypatch.setattr(
        stage3as_harness,
        "load_authorized_candles",
        lambda **kwargs: calls.append("loader"),
    )
    with pytest.raises(ValueError, match="forbidden"):
        stage3as_harness.run_authorized_evaluation(period="test_untouched")
    assert calls == []


def test_forbidden_ohlcv_payload_never_decoded_by_incremental_scanner(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    start = datetime(2021, 1, 1, tzinfo=UTC)
    end_exclusive = start + 2 * H4

    def row(
        ts: datetime, open_: str, high: str, low: str, close: str, volume: str
    ) -> dict[str, Any]:
        return {
            "open_time": ts.isoformat(),
            "open": open_,
            "high": high,
            "low": low,
            "close": close,
            "volume": volume,
        }

    rows = [
        row(
            start - H4,
            "FORBIDDEN_OPEN_SENTINEL",
            '{"nested": ["SECRET"]}',
            "SECRET_LOW",
            "SECRET_CLOSE",
            "10",
        ),
        row(start, "200", "201", "199", "200.5", "10"),
        row(start + H4, "202", "203", "201", "202.5", "10"),
        row(end_exclusive, "SECRET_AFTER", "SECRET_AFTER", "SECRET_AFTER", "SECRET_AFTER", "10"),
    ]
    path = tmp_path / "synthetic_scan.json"
    path.write_text(json.dumps(rows))
    seen: list[str] = []
    original = json.loads

    def spy(text: str, *args: Any, **kwargs: Any) -> Any:
        seen.append(text)
        return original(text, *args, **kwargs)

    monkeypatch.setattr(stage3as_data.json, "loads", spy)
    observed = list(stage3as_data._iter_dataset_rows(path, start, end_exclusive))
    assert [item[0] for item in observed] == [0, 1, 2, 3]
    assert [item[2] is None for item in observed] == [True, False, False, True]
    assert observed[1][2]["open"] == "200"
    assert observed[2][2]["close"] == "202.5"
    assert all("SECRET" not in text for text in seen)
    assert all("FORBIDDEN" not in text for text in seen)

    # A syntactically malformed forbidden OHLCV token is skipped without parsing.
    malformed_rows = [
        row(start - H4, "1.2.3", "201", "199", "200.5", "10"),
        row(start, "200", "201", "199", "200.5", "10"),
    ]
    malformed_raw = json.dumps(malformed_rows).replace('"1.2.3"', "1.2.3")
    bad_path = tmp_path / "synthetic_bad_token.json"
    bad_path.write_text(malformed_raw)
    seen.clear()
    observed = list(stage3as_data._iter_dataset_rows(bad_path, start, start + H4))
    assert observed[0][2] is None
    assert observed[1][2] is not None
    assert all("1.2.3" not in text for text in seen)


def test_evaluate_candles_rejects_forbidden_synthetic_overlap() -> None:
    candle = CandleData(
        symbol="BTCUSDT",
        timeframe=Timeframe.H4,
        open_time=datetime(2024, 1, 1, tzinfo=UTC),
        close_time=datetime(2024, 1, 1, 4, tzinfo=UTC),
        open=Decimal("100"),
        high=Decimal("101"),
        low=Decimal("99"),
        close=Decimal("100.5"),
        volume=Decimal("1"),
        is_closed=True,
    )
    with pytest.raises(ValueError, match="overlap forbidden period"):
        evaluate_candles([candle], period_label="synthetic")
    with pytest.raises(ValueError):
        evaluate_candles([candle], period_label="quarantine")


def test_r2_ignored_statistics_and_extra_nested_keys_do_not_influence_combined_output(
    small_pair: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    dev, val = copy.deepcopy(small_pair)
    dev["statistics"]["trade"]["gross_expectancy_bp"] = 999999.0
    dev["statistics"]["trade"]["net_expectancy_r"] = -999.0
    dev["statistics"]["exposure"] = {"forged": True}
    dev["ledger_audit"]["unexpected"] = True
    dev["statistics"]["cost_sensitivity"]["unexpected"] = True
    validated = validate_source_artifact(dev, expected_label="development")
    assert validated.trades[0]["net_pnl"] == "16.479827"
    combined = combine_period_results(dev, val)
    assert combined["statistics"]["trade"]["gross_expectancy_bp"] != 999999.0
    assert "exposure" not in combined["statistics"]
    assert "unexpected" not in combined["ledger_audit"]
    assert "unexpected" not in combined["statistics"]["cost_sensitivity"]
