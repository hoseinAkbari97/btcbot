"""Stage 3AY dedicated trust-boundary, economic, and regression test suite.

All fixtures are deterministic synthetic 4h candles or synthetic serialized
artifacts.  No historical OHLCV row, quarantine row, or untouched-test row is
loaded, parsed, or evaluated.
"""

from __future__ import annotations

import copy
import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from _stage3ay_artifact_helpers import build_coherent_artifact

# Synthetic authoritative candles are supplied explicitly for legacy trust tests.
from _stage3ba_candle_helpers import (
    combine_with_artifact_candles as combine_period_results,
)
from _stage3ba_candle_helpers import (
    validate_with_artifact_candles as validate_source_artifact,
)

from app.schemas.market_data import CandleData, Timeframe
from app.services.backtest.stage3aq import COST_SCENARIOS
from app.services.backtest.stage3as import (
    FROZEN_CONFIG_HASH,
    SPLITS,
    EvaluationConfig,
    FrozenConfigurationError,
    evaluate_candles,
)
from app.services.backtest.stage3as.integrity import (
    _validate_sizing_and_cap,
)

H4 = timedelta(hours=4)
START = datetime(2021, 1, 1, tzinfo=UTC)
QA = datetime(2021, 1, 1, tzinfo=UTC)
QB = datetime(2021, 4, 1, tzinfo=UTC)
QC = datetime(2021, 7, 1, tzinfo=UTC)
QD = datetime(2021, 10, 1, tzinfo=UTC)
VA = datetime(2023, 1, 1, tzinfo=UTC)
VB = datetime(2023, 4, 1, tzinfo=UTC)
VC = datetime(2023, 7, 1, tzinfo=UTC)
VD = datetime(2023, 10, 1, tzinfo=UTC)
EXPECTED_BARS = {"development": 4380, "validation": 2190}


def _synthetic_candles() -> list[CandleData]:
    result: list[CandleData] = []

    def add(open_: object, high: object, low: object, close: object) -> None:
        index = len(result)
        open_time = START + H4 * index
        result.append(
            CandleData(
                symbol="BTCUSDT",
                timeframe=Timeframe.H4,
                open_time=open_time,
                close_time=open_time + H4,
                open=Decimal(str(open_)),
                high=Decimal(str(high)),
                low=Decimal(str(low)),
                close=Decimal(str(close)),
                volume=Decimal("10"),
                is_closed=True,
            )
        )

    for index in range(230):
        close = Decimal("100") + Decimal(index) * Decimal("0.15")
        add(close - Decimal("0.2"), close + Decimal("0.5"), close - Decimal("0.5"), close)
    for index in range(10):
        close = Decimal("135") + Decimal(index) * Decimal("0.2")
        add(close - Decimal("0.2"), close + Decimal("0.4"), close - Decimal("0.4"), close)
    previous = result[-1].close
    add(previous, previous, Decimal("130"), Decimal("130"))
    add(131, Decimal("131.5"), Decimal("130.5"), Decimal("131.2"))
    close = Decimal("131.2") + Decimal("0.8")
    add(close - Decimal("0.2"), close + Decimal("0.3"), close - Decimal("0.4"), close)
    for _ in range(10):
        close = close + Decimal("0.8")
        add(close - Decimal("0.2"), close + Decimal("0.3"), close - Decimal("0.4"), close)
    return result


@pytest.fixture(scope="module")
def template() -> dict[str, Any]:
    return evaluate_candles(_synthetic_candles(), period_label="synthetic")


def _make_artifact(
    template: dict[str, Any],
    *,
    label: str,
    trade_count: int,
    quarters: list[datetime] | None = None,
    trade_id_start: int = 1,
) -> dict[str, Any]:
    start, end_exclusive = SPLITS[label]
    bars = EXPECTED_BARS[label]
    quarters = quarters or [start]
    specs: list[dict[str, Any]] = []
    for index in range(trade_count):
        quarter = quarters[index % len(quarters)]
        occurrence = index // len(quarters)
        entry_time = quarter + H4 * (1 + 6 * occurrence)
        entry_index = int((entry_time - start).total_seconds() // (4 * 3600))
        specs.append(
            {
                "trade_id": trade_id_start + index,
                "entry_index": entry_index,
                "exit_index": entry_index + 2,
            }
        )
    specs.sort(key=lambda item: item["entry_index"])
    artifact = build_coherent_artifact(
        template,
        label=label,
        start=start,
        end_exclusive=end_exclusive,
        bars_processed=bars,
        trade_specs=specs,
    )
    artifact["decision"] = "INCONCLUSIVE"
    return artifact


def _pair(
    template: dict[str, Any],
    *,
    dev_trades: int = 1,
    val_trades: int = 1,
    dev_quarters: list[datetime] | None = None,
    val_quarters: list[datetime] | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    dev = _make_artifact(
        template,
        label="development",
        trade_count=dev_trades,
        quarters=dev_quarters or [QA],
        trade_id_start=1,
    )
    val = _make_artifact(
        template,
        label="validation",
        trade_count=val_trades,
        quarters=val_quarters or [VA],
        trade_id_start=1000,
    )
    return dev, val


def _unique_trade_rows(artifact: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    seen: set[int] = set()
    for row in artifact["candidate"]["trades"]:
        if id(row) not in seen:
            seen.add(id(row))
            rows.append(row)
    for scenario in artifact["scenario_evidence"]["scenarios"].values():
        for row in scenario["trades"]:
            if id(row) not in seen:
                seen.add(id(row))
                rows.append(row)
    return rows


def _mutate_all_trades(artifact: dict[str, Any], mutator: Any) -> None:
    for row in _unique_trade_rows(artifact):
        mutator(row)


def _gate(artifact: dict[str, Any], gate_id: str) -> dict[str, Any]:
    return next(gate for gate in artifact["gates"] if gate["gate_id"] == gate_id)


# ---------------------------------------------------------------------------
# R1 — configuration provenance and exact frozen identity
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "mutation",
    [
        lambda a: a.__setitem__("config_hash", None),
        lambda a: a.pop("config_hash"),
        lambda a: a.__setitem__("config_hash", ""),
        lambda a: a.__setitem__("config_hash", "   "),
        lambda a: a.__setitem__("config_hash", "0" * 64),
        lambda a: a.__setitem__("config_hash", FROZEN_CONFIG_HASH.upper()),
        lambda a: a.__setitem__("config_hash", FROZEN_CONFIG_HASH + "0"),
        lambda a: a.__setitem__("config_hash", True),
        lambda a: a.__setitem__("config_hash", 1),
        lambda a: a.__setitem__("config_hash", [FROZEN_CONFIG_HASH]),
        lambda a: a.__setitem__(
            "config_hash",
            type("HashString", (str,), {})(FROZEN_CONFIG_HASH),
        ),
    ],
)
def test_r1_missing_null_malformed_or_spoofed_config_hash_rejected(
    template: dict[str, Any], mutation: Any
) -> None:
    dev, val = _pair(template)
    mutation(dev)
    with pytest.raises((ValueError, FrozenConfigurationError)):
        validate_source_artifact(dev, expected_label="development")
    with pytest.raises((ValueError, FrozenConfigurationError)):
        combine_period_results(dev, val)


@pytest.mark.parametrize(
    "mutation",
    [
        lambda c: c.__setitem__("initial_equity", 1000),
        lambda c: c.__setitem__("initial_equity", 1000.0),
        lambda c: c.__setitem__("initial_equity", "999.999999"),
        lambda c: c.__setitem__("initial_equity", "1000"),
        lambda c: c.__setitem__("initial_equity", "1000.0"),
        lambda c: c.__setitem__("initial_equity", "01000.000000"),
        lambda c: c.__setitem__("max_drawdown", "0.39"),
        lambda c: c.__setitem__("max_drawdown", "0.4"),
        lambda c: c.__setitem__("workers", True),
        lambda c: c.__setitem__("historical_evaluation_enabled", 0),
        lambda c: c.__setitem__("block_sensitivity_days", tuple(c["block_sensitivity_days"])),
        lambda c: c.__setitem__("cost_scenarios_bp_per_side", {"base": {}}),
        lambda c: c["cost_scenarios_bp_per_side"]["base"].__setitem__("round_trip_bp", "49"),
        lambda c: c["cost_scenarios_bp_per_side"]["base"].__setitem__("round_trip_bp", "50.0"),
        lambda c: c["splits"]["quarantine"].__setitem__("authorized", True),
        lambda c: c["splits"]["validation"].__setitem__(
            "end_exclusive", "2024-07-01T00:00:00+00:00"
        ),
        lambda c: c["splits"]["development"].__setitem__("start", "2021-01-01T00:00:00Z"),
        lambda c: c["authorized_periods"].reverse(),
        lambda c: c["authorized_periods"].append("quarantine"),
        lambda c: c["forbidden_periods"].remove("test_untouched"),
        lambda c: c.__setitem__("preregistration_sha256", "0" * 64),
        lambda c: c.pop("stability_folds"),
        lambda c: c.__setitem__("unexpected_field", "x"),
    ],
)
def test_r1_embedded_config_must_be_exact_frozen_identity(
    template: dict[str, Any], mutation: Any
) -> None:
    for tampered_side in ("development", "validation"):
        dev, val = _pair(template)
        target = dev if tampered_side == "development" else val
        mutation(target["config"])
        with pytest.raises((ValueError, FrozenConfigurationError)):
            combine_period_results(dev, val)


def test_r1_config_subclass_and_alternate_serialization_rejected(
    template: dict[str, Any],
) -> None:
    calls: list[str] = []

    class ForgedConfig(EvaluationConfig):
        def config_hash(self) -> str:
            calls.append("config_hash")
            return FROZEN_CONFIG_HASH

        def validate(self) -> None:
            calls.append("validate")

    with pytest.raises(FrozenConfigurationError):
        combine_period_results({}, {}, config=ForgedConfig())
    assert calls == []

    dev, val = _pair(template)
    roundtripped = json.loads(json.dumps(dev["config"]))
    assert roundtripped == dev["config"]
    assert FROZEN_CONFIG_HASH == "7da3ab21ddb0454fd601d7af19b987db640fc0746cf33c8e38f7ac732b465510"
    validated = validate_source_artifact(dev, expected_label="development")
    assert validated.canonical_config["initial_equity"] == Decimal("1000")


def test_r1_top_level_cost_table_alternate_serialization_rejected(
    template: dict[str, Any],
) -> None:
    for mutation in (
        lambda a: a["cost_scenarios_bp_per_side"]["base"].__setitem__("round_trip_bp", "50.0"),
        lambda a: a["cost_scenarios_bp_per_side"]["base"].__setitem__("fee_bp", "13.0"),
        lambda a: a.__setitem__(
            "cost_scenarios_bp_per_side",
            copy.deepcopy(a["cost_scenarios_bp_per_side"]) | {"extra": {}},
        ),
    ):
        dev, val = _pair(template)
        mutation(dev)
        with pytest.raises((ValueError, FrozenConfigurationError)):
            combine_period_results(dev, val)


# ---------------------------------------------------------------------------
# R2 — source-report claims independently validated or recomputed
# ---------------------------------------------------------------------------

R2_TAMPERS: list[tuple[str, Any]] = [
    (
        "scenario_summary_net_return",
        lambda a: a["statistics"]["scenario_summaries"]["base"].__setitem__("net_return", 999.0),
    ),
    (
        "scenario_summary_final_equity",
        lambda a: a["statistics"]["scenario_summaries"]["optimistic"].__setitem__(
            "final_equity", "1.000000"
        ),
    ),
    (
        "scenario_summary_trade_count",
        lambda a: a["statistics"]["scenario_summaries"]["base"].__setitem__("trade_count", 99),
    ),
    (
        "scenario_summary_residual",
        lambda a: a["statistics"]["scenario_summaries"]["conservative"].__setitem__(
            "reconciliation_residual", "0.000001"
        ),
    ),
    (
        "scenario_summary_reconciliation",
        lambda a: a["statistics"]["scenario_summaries"]["base"].__setitem__(
            "reconciliation_ok", False
        ),
    ),
    (
        "cost_sensitivity_net_return",
        lambda a: a["statistics"]["cost_sensitivity"]["net_returns"].__setitem__("base", 999.0),
    ),
    (
        "cost_sensitivity_returns_alias",
        lambda a: a["statistics"]["cost_sensitivity"]["returns"].__setitem__("base", 999.0),
    ),
    (
        "cost_sensitivity_flag",
        lambda a: a["statistics"]["cost_sensitivity"].__setitem__("optimistic_ge_base", False),
    ),
    lambda_risk := (
        "statistics_risk_limits_ok",
        lambda a: a["statistics"].__setitem__("risk_limits_ok", False),
    ),
    (
        "ledger_audit_bool",
        lambda a: a["ledger_audit"]["base"].__setitem__("ok", False),
    ),
    (
        "ledger_audit_count",
        lambda a: a["ledger_audit"]["base"].__setitem__("trade_count", 99),
    ),
    (
        "ledger_audit_cash",
        lambda a: a["ledger_audit"]["base"].__setitem__("cash_final_replayed", "1.000000"),
    ),
    (
        "ledger_audit_by_scenario",
        lambda a: a["ledger_audit"]["by_scenario"]["optimistic"].__setitem__("ok", False),
    ),
    (
        "benchmark_full_return",
        lambda a: a["benchmarks"]["buy_and_hold_full"].__setitem__("total_return", -999.0),
    ),
    (
        "benchmark_matched_return",
        lambda a: a["benchmarks"]["buy_and_hold_risk_matched"].__setitem__("total_return", -999.0),
    ),
    (
        "benchmark_alias_mismatch",
        lambda a: a["benchmarks"]["buy_and_hold_exposure_matched"].__setitem__(
            "total_return", -999.0
        ),
    ),
    (
        "benchmark_cash_return",
        lambda a: a["benchmarks"]["cash"].__setitem__("total_return", 0.1),
    ),
    (
        "benchmark_entry_reference",
        lambda a: a["benchmarks"]["buy_and_hold_full"].__setitem__(
            "entry_reference_price", "1.000000"
        ),
    ),
    (
        "benchmark_exposure_fraction",
        lambda a: a["benchmarks"].__setitem__("candidate_bar_weighted_capital_utilization", 0.99),
    ),
    (
        "benchmark_definition",
        lambda a: a["benchmarks"].__setitem__("definition", ""),
    ),
    (
        "candidate_curve_final_equity",
        lambda a: a["candidate"]["mark_to_market_curve"][-1].__setitem__("equity", "1.000000"),
    ),
    (
        "candidate_curve_cash",
        lambda a: a["candidate"]["mark_to_market_curve"][0].__setitem__("cash", "0.000000"),
    ),
    (
        "candidate_curve_timestamp",
        lambda a: a["candidate"]["mark_to_market_curve"][0].__setitem__(
            "timestamp", START.isoformat()
        ),
    ),
    (
        "scenario_optimistic_curve",
        lambda a: a["scenario_evidence"]["scenarios"]["optimistic"]["mark_to_market_curve"][
            -1
        ].__setitem__("equity", "1.000000"),
    ),
    (
        "candidate_net_return",
        lambda a: a["candidate"].__setitem__("net_return", 999.0),
    ),
    (
        "candidate_final_equity",
        lambda a: a["candidate"].__setitem__("final_equity", "1000.000000"),
    ),
    (
        "candidate_initial_equity",
        lambda a: a["candidate"].__setitem__("initial_equity", "999.000000"),
    ),
    (
        "candidate_trade_count",
        lambda a: a["candidate"].__setitem__("trade_count", 99),
    ),
    (
        "candidate_reconciliation_ok",
        lambda a: a["candidate"].__setitem__("reconciliation_ok", False),
    ),
    (
        "candidate_reconciliation_residual",
        lambda a: a["candidate"].__setitem__("reconciliation_residual", "0.000001"),
    ),
    (
        "statistics_trade_count",
        lambda a: a["statistics"]["trade"].__setitem__("trade_count", 99),
    ),
    (
        "gap_stop_count",
        lambda a: a["gap_stop_report"].__setitem__("all_stop_loss_count", 1),
    ),
    (
        "gap_stop_extra_field",
        lambda a: a["gap_stop_report"].__setitem__("forged", "value"),
    ),
    (
        "regime_half_year_net",
        lambda a: a["regime_analysis"]["by_calendar_half_year"][
            next(iter(a["regime_analysis"]["by_calendar_half_year"]))
        ].__setitem__("net_pnl", "999.000000"),
    ),
    (
        "regime_context_net",
        lambda a: next(iter(a["regime_analysis"]["by_trend_context"].values())).__setitem__(
            "net_pnl", "999.000000"
        ),
    ),
    (
        "source_decision_pass",
        lambda a: a.__setitem__("decision", "PASS"),
    ),
    (
        "source_decision_fail",
        lambda a: a.__setitem__("decision", "FAIL"),
    ),
]


@pytest.mark.parametrize(
    ("name", "mutation"),
    R2_TAMPERS,
    ids=[name for name, _ in R2_TAMPERS],
)
def test_r2_tampered_source_report_claims_rejected(
    template: dict[str, Any], name: str, mutation: Any
) -> None:
    del name
    dev, val = _pair(template)
    mutation(dev)
    with pytest.raises((ValueError, FrozenConfigurationError)):
        validate_source_artifact(dev, expected_label="development")
    with pytest.raises((ValueError, FrozenConfigurationError)):
        combine_period_results(dev, val)

    dev, val = _pair(template)
    mutation(val)
    with pytest.raises((ValueError, FrozenConfigurationError)):
        combine_period_results(dev, val)


def test_r2_candidate_evidence_must_match_scenario_evidence(
    template: dict[str, Any],
) -> None:
    dev, _val = _pair(template)
    candidate = json.loads(json.dumps(dev))
    candidate["candidate"]["trades"][0]["fees"] = "0.000000"
    with pytest.raises(ValueError):
        validate_source_artifact(candidate, expected_label="development")

    dev, _val = _pair(template)
    event_copy = json.loads(json.dumps(dev))
    event_copy["candidate"]["events"][0]["close"] = "999.000000"
    with pytest.raises(ValueError):
        validate_source_artifact(event_copy, expected_label="development")

    dev, _val = _pair(template)
    curve_copy = json.loads(json.dumps(dev))
    curve_copy["candidate"]["mark_to_market_curve"][-1]["cash"] = "999.000000"
    with pytest.raises(ValueError):
        validate_source_artifact(curve_copy, expected_label="development")


def test_r2_tampered_source_claim_cannot_forge_combined_pass(
    template: dict[str, Any],
) -> None:
    dev, val = _pair(
        template,
        dev_trades=40,
        val_trades=20,
        dev_quarters=[QA, QB, QC, QD],
        val_quarters=[VA, VB, VC, VD],
    )
    # Both source claims are coerced toward a favorable result while the
    # canonical evidence remains unchanged.  The combined call must reject.
    for artifact in (dev, val):
        artifact["statistics"]["risk_limits_ok"] = True
        for name, summary in artifact["statistics"]["scenario_summaries"].items():
            summary["net_return"] = {
                "optimistic": 0.5,
                "base": 0.4,
                "conservative": 0.3,
            }[name]
        for row in artifact["benchmarks"].values():
            if isinstance(row, dict) and "total_return" in row:
                row["total_return"] = -0.5
        artifact["decision"] = "PASS"
    with pytest.raises((ValueError, FrozenConfigurationError)):
        combine_period_results(dev, val)


# ---------------------------------------------------------------------------
# R3 — economic, accounting, ledger, and risk invariants
# ---------------------------------------------------------------------------

R3_TAMPERS: list[tuple[str, Any]] = [
    ("quantity_zero", lambda t: t.__setitem__("quantity", "0.000000")),
    ("quantity_negative", lambda t: t.__setitem__("quantity", "-1.000000")),
    (
        "entry_reference_price_zero",
        lambda t: t.__setitem__("entry_reference_price", "0.000000"),
    ),
    ("entry_price_zero", lambda t: t.__setitem__("entry_price", "0.000000")),
    (
        "exit_reference_price_negative",
        lambda t: t.__setitem__("exit_reference_price", "-1.000000"),
    ),
    ("exit_price_zero", lambda t: t.__setitem__("exit_price", "0.000000")),
    ("stop_trigger_zero", lambda t: t.__setitem__("initial_stop_trigger", "0.000000")),
    ("stop_trigger_negative", lambda t: t.__setitem__("initial_stop_trigger", "-1")),
    ("stop_fill_zero", lambda t: t.__setitem__("initial_stop_fill", "0.000000")),
    ("target_price_zero", lambda t: t.__setitem__("target_price", "0.000000")),
    (
        "target_below_minimum_move",
        lambda t: t.__setitem__("target_price", "1.000000"),
    ),
    (
        "planned_risk_zero",
        lambda t: t.__setitem__("planned_risk_amount", "0.000000"),
    ),
    (
        "initial_risk_zero",
        lambda t: t.__setitem__("initial_risk_amount", "0.000000"),
    ),
    (
        "effective_risk_zero",
        lambda t: t.__setitem__("effective_risk_at_entry_pct", "0.000000"),
    ),
    ("entry_price_wrong_adverse", lambda t: t.__setitem__("entry_price", "131.800000")),
    ("exit_price_wrong_adverse", lambda t: t.__setitem__("exit_price", "138.200000")),
    ("stop_fill_wrong_adverse", lambda t: t.__setitem__("initial_stop_fill", "129.503160")),
    ("quantity_wrong_step", lambda t: t.__setitem__("quantity", "3.7890785")),
    ("entry_notional_mismatch", lambda t: t.__setitem__("entry_notional", "499.000000")),
    ("entry_fee_mismatch", lambda t: t.__setitem__("entry_fee", "0.000000")),
    ("exit_fee_mismatch", lambda t: t.__setitem__("exit_fee", "0.000000")),
    ("fees_mismatch", lambda t: t.__setitem__("fees", "0.000000")),
    ("fees_negative", lambda t: t.__setitem__("fees", "-1.000000")),
    ("spread_negative", lambda t: t.__setitem__("spread_cost", "-1.000000")),
    ("slippage_wrong_rate", lambda t: t.__setitem__("slippage_cost", "9.000000")),
    ("impact_negative", lambda t: t.__setitem__("impact_cost", "-1.000000")),
    ("total_cost_mismatch", lambda t: t.__setitem__("total_cost", "0.000000")),
    ("gross_pnl_mismatch", lambda t: t.__setitem__("gross_pnl", "0.000000")),
    ("net_pnl_mismatch", lambda t: t.__setitem__("net_pnl", "20.000000")),
    ("realized_r_mismatch", lambda t: t.__setitem__("realized_r", "9.000000")),
    (
        "initial_risk_mismatch",
        lambda t: t.__setitem__("initial_risk_amount", "1.000000"),
    ),
    (
        "effective_risk_mismatch",
        lambda t: t.__setitem__("effective_risk_at_entry_pct", "0.000001"),
    ),
    ("cap_binding_mismatch", lambda t: t.__setitem__("cap_binding", "risk")),
    (
        "stop_trigger_wrong_relation",
        lambda t: t.__setitem__("initial_stop_trigger", "129.000000"),
    ),
    (
        "gross_pnl_non_finite",
        lambda t: t.__setitem__("gross_pnl", "NaN"),
    ),
]


@pytest.mark.parametrize(
    ("name", "mutation"),
    R3_TAMPERS,
    ids=[name for name, _ in R3_TAMPERS],
)
def test_r3_economic_and_risk_identity_violations_rejected(
    template: dict[str, Any], name: str, mutation: Any
) -> None:
    del name
    dev, _val = _pair(template)
    _mutate_all_trades(dev, mutation)
    with pytest.raises((ValueError, FrozenConfigurationError)):
        validate_source_artifact(dev, expected_label="development")


def test_r3_planned_risk_must_equal_one_percent_of_signal_equity(
    template: dict[str, Any],
) -> None:
    dev, _val = _pair(template)
    record = copy.deepcopy(dev["candidate"]["trades"][0])
    _validate_sizing_and_cap(
        record,
        costs=COST_SCENARIOS["base"],
        label="positive-control",
        index=0,
        cash_before_entry=Decimal("1000"),
    )
    inflated = copy.deepcopy(record)
    inflated["planned_risk_amount"] = str(Decimal("100"))
    with pytest.raises(ValueError, match="planned risk"):
        _validate_sizing_and_cap(
            inflated,
            costs=COST_SCENARIOS["base"],
            label="inflated-risk",
            index=0,
            cash_before_entry=Decimal("100000"),
        )
    with pytest.raises(ValueError, match="planned risk"):
        _validate_sizing_and_cap(
            inflated,
            costs=COST_SCENARIOS["base"],
            label="inflated-risk-same-cash",
            index=0,
            cash_before_entry=Decimal("1000"),
        )


def test_r3_zero_cost_impossible_artifacts_cannot_yield_pass(
    template: dict[str, Any],
) -> None:
    dev, val = _pair(
        template,
        dev_trades=40,
        val_trades=20,
        dev_quarters=[QA, QB, QC, QD],
        val_quarters=[VA, VB, VC, VD],
    )
    for artifact in (dev, val):
        for trade in artifact["candidate"]["trades"]:
            trade["gross_pnl"] = "20.000000"
            trade["net_pnl"] = "20.000000"
            trade["fees"] = "0.000000"
            trade["total_cost"] = "0.000000"
        for event in artifact["candidate"]["events"]:
            if event["event"] == "exit_filled":
                event["net_pnl"] = "20.000000"
        artifact["candidate"]["final_equity"] = str(
            Decimal("1000") + Decimal("20") * len(artifact["candidate"]["trades"])
        )
        artifact["statistics"]["risk_limits_ok"] = True
        artifact["ledger_audit"]["base"]["ok"] = True
        for row in artifact["ledger_audit"]["by_scenario"].values():
            row["ok"] = True
        for name, ret in {"optimistic": 0.5, "base": 0.4, "conservative": 0.3}.items():
            artifact["statistics"]["scenario_summaries"][name]["net_return"] = ret
        for key in ("buy_and_hold_risk_matched", "buy_and_hold_full"):
            artifact["benchmarks"][key]["total_return"] = -0.5
        curve = artifact["candidate"]["mark_to_market_curve"]
        final = 1000.0 + 20.0 * len(artifact["candidate"]["trades"])
        for index, row in enumerate(curve):
            equity = 1000.0 + (final - 1000.0) * (index + 1) / len(curve)
            row["cash"] = f"{equity:.6f}"
            row["position_value"] = "0.000000"
            row["equity"] = f"{equity:.6f}"
    with pytest.raises((ValueError, FrozenConfigurationError)):
        combined = combine_period_results(dev, val)
        assert combined["decision"] != "PASS"


def test_r3_ledger_curve_and_exposure_identities_rejected(
    template: dict[str, Any],
) -> None:
    dev, _val = _pair(template)
    curve_tamper = json.loads(json.dumps(dev))
    row = curve_tamper["candidate"]["mark_to_market_curve"][243]
    row["cash"] = str(Decimal(row["cash"]) - Decimal("1"))
    with pytest.raises(ValueError):
        validate_source_artifact(curve_tamper, expected_label="development")

    dev, _val = _pair(template)
    negative_balance = json.loads(json.dumps(dev))
    peak_index = max(
        range(len(negative_balance["candidate"]["mark_to_market_curve"])),
        key=lambda index: Decimal(
            negative_balance["candidate"]["mark_to_market_curve"][index]["cash"]
        ),
    )
    basic = json.loads(json.dumps(dev))
    _ = (negative_balance, peak_index, basic)
    # Reconcile an open position valuation with an impossible equity identity.
    engine = json.loads(json.dumps(dev))
    active_rows = [
        index
        for index, item in enumerate(engine["candidate"]["mark_to_market_curve"])
        if Decimal(item["position_value"]) > 0
    ]
    assert active_rows
    engine["candidate"]["mark_to_market_curve"][active_rows[0]]["position_value"] = "999999.000000"
    with pytest.raises(ValueError):
        validate_source_artifact(engine, expected_label="development")


# ---------------------------------------------------------------------------
# Adversarial combinations and prior-stage regression preservation
# ---------------------------------------------------------------------------


def test_combined_adversarial_tampering_on_either_side_rejected(
    template: dict[str, Any],
) -> None:
    dev, val = _pair(template)
    dev["statistics"]["scenario_summaries"]["base"]["net_return"] = 999.0
    val["candidate"]["trades"][0]["fees"] = "0.000000"
    with pytest.raises((ValueError, FrozenConfigurationError)):
        combine_period_results(dev, val)

    dev, val = _pair(template)
    dev["statistics"]["scenario_summaries"]["base"]["net_return"] = 999.0
    with pytest.raises((ValueError, FrozenConfigurationError)):
        combine_period_results(dev, val)

    dev, val = _pair(template)
    val["candidate"]["mark_to_market_curve"][-1]["equity"] = "1.000000"
    with pytest.raises((ValueError, FrozenConfigurationError)):
        combine_period_results(dev, val)


def test_stage3av_five_exploit_regressions_remain_closed(
    template: dict[str, Any],
) -> None:
    # A1: forged configuration object with copied hash.
    calls: list[str] = []

    class Forged(EvaluationConfig):
        def config_hash(self) -> str:
            calls.append("config_hash")
            return FROZEN_CONFIG_HASH

    with pytest.raises(FrozenConfigurationError):
        evaluate_candles(_synthetic_candles(), period_label="synthetic", config=Forged())
    assert calls == []

    # A2: serialized artifact config mutation.
    dev, val = _pair(template)
    dev["config"]["initial_equity"] = "1000000.000000"
    with pytest.raises((ValueError, FrozenConfigurationError)):
        combine_period_results(dev, val)

    # B1: formatting-variant duplicate inflates count.
    dev, val = _pair(template)
    duplicate = copy.deepcopy(dev["candidate"]["trades"][0])
    duplicate["trade_id"] = 999
    duplicate["quantity"] = duplicate["quantity"] + "00"
    dev["candidate"]["trades"].append(duplicate)
    dev["candidate"]["trade_count"] = 2
    dev["statistics"]["trade"]["trade_count"] = 2
    with pytest.raises(ValueError):
        combine_period_results(dev, val)

    # B2: fabricated split and validation label.
    dev, val = _pair(template)
    dev["period"]["label"] = "validation"
    with pytest.raises(ValueError):
        combine_period_results(dev, val)

    # B3: injected trade contradicting skipped event.
    dev, val = _pair(template)
    trade = dev["candidate"]["trades"][0]
    dev["candidate"]["events"] = [
        {
            "event": "entry_signal",
            "bar": trade["signal_bar_index"],
            "close": "131.200000",
            "atr": "1.000000",
            "target": trade["target_price"],
        },
        {
            "event": "entry_skipped",
            "bar": trade["entry_bar_index"],
            "reason": "non_positive_stop",
        },
    ]
    with pytest.raises(ValueError):
        combine_period_results(dev, val)


def test_positive_control_valid_artifacts_validate_and_combine(
    template: dict[str, Any],
) -> None:
    dev, val = _pair(template)
    dev_validated = validate_source_artifact(dev, expected_label="development")
    val_validated = validate_source_artifact(val, expected_label="validation")
    assert dev_validated.risk_limits_ok is True
    assert val_validated.ledger_ok is True
    combined = combine_period_results(dev, val)
    assert combined["decision"] == "INCONCLUSIVE"
    assert combined["ledger_audit"]["ok"] is True
    assert combined["source_period_decisions"] == {
        "development": "INCONCLUSIVE",
        "validation": "INCONCLUSIVE",
    }
    assert combined["gate_metrics"]["trade_count"] == 2
    assert _gate(combined, "G2")["status"] == "INCONCLUSIVE"

    again = combine_period_results(dev, val)
    assert again == combined

    dev_full, val_full = _pair(
        template,
        dev_trades=40,
        val_trades=20,
        dev_quarters=[QA, QB, QC, QD],
        val_quarters=[VA, VB, VC, VD],
    )
    full = combine_period_results(dev_full, val_full)
    assert full["gate_metrics"]["trade_count"] == 60
    assert full["gate_metrics"]["validation_trade_count"] == 20
    assert full["gate_metrics"]["entry_quarter_count"] == 8
    assert _gate(full, "G2")["status"] == "PASS"
    assert full["decision"] == "PASS"
    returns = full["statistics"]["cost_sensitivity"]["net_returns"]
    assert returns["optimistic"] >= returns["base"] >= returns["conservative"]
