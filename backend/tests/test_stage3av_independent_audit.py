"""Stage 3AV independent adversarial re-audit of the Stage 3AU remediation.

All fixtures are deterministic synthetic 4h candles or temporary synthetic JSON
files.  No historical OHLCV row, quarantine row, untouched-test row, or
historical candidate evaluation is accessed.  Expected values below are
calculated independently from the frozen Stage 3AP/3AS contract and raw
synthetic inputs rather than copied from harness-produced expectations.

The five ``test_residual_*`` regressions originally recorded as strict xfail
expectations for defects found during the Stage 3AV re-audit were promoted to
passing direct assertions by the Stage 3AW trust-boundary remediation.  Their
assertions remain unchanged in intent: each verifies the safe behavior of the
remediated harness.
"""

from __future__ import annotations

import copy
import hashlib
import inspect
import json
import random
from dataclasses import FrozenInstanceError, fields, replace
from datetime import UTC, datetime, timedelta
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

import pytest

from app.schemas.market_data import CandleData, Timeframe
from app.services.backtest.stage3aq import (
    COST_SCENARIOS,
    RunResult,
    Trade,
    entry_signal,
    run_backtest,
)
from app.services.backtest.stage3as import (
    AUTHORIZED_PERIODS,
    FORBIDDEN_PERIODS,
    FROZEN_CONFIG,
    FROZEN_CONFIG_HASH,
    FROZEN_COST_SCENARIOS,
    FROZEN_INITIAL_EQUITY,
    FROZEN_PRIMARY_COST_SCENARIO,
    SPLITS,
    EvaluationConfig,
    FrozenConfigurationError,
    GateMetrics,
    SampleSize,
    assert_candles_authorized,
    assert_period_authorized,
    assert_range_authorized,
    build_gate_table,
    combine_period_results,
    evaluate_candles,
    fold_statistics,
    load_authorized_candles,
    portfolio_bootstraps,
    reproducibility_manifest,
    run_authorized_development_and_validation,
    run_authorized_evaluation,
    trade_statistics,
    validate_evaluation_candles,
)
from app.services.backtest.stage3as import config as stage3as_config
from app.services.backtest.stage3as import data as stage3as_data
from app.services.backtest.stage3as import harness as stage3as_harness
from app.services.backtest.stage3as.metrics import (
    benchmark_buy_and_hold,
    cluster_bootstrap_ci,
    ledger_integrity,
    risk_limits_ok,
    stationary_block_bootstrap_ci,
)

H4 = timedelta(hours=4)
Q = Decimal("0.000001")
START = datetime(2021, 1, 1, tzinfo=UTC)
QA = datetime(2021, 1, 1, tzinfo=UTC)
QB = datetime(2021, 4, 1, tzinfo=UTC)
QC = datetime(2021, 7, 1, tzinfo=UTC)
QD = datetime(2021, 10, 1, tzinfo=UTC)
VA = datetime(2023, 1, 1, tzinfo=UTC)
VB = datetime(2023, 4, 1, tzinfo=UTC)
VC = datetime(2023, 7, 1, tzinfo=UTC)
VD = datetime(2023, 10, 1, tzinfo=UTC)


def _q(value: Decimal) -> Decimal:
    return value.quantize(Q, rounding=ROUND_HALF_UP)


def _floor(value: Decimal) -> Decimal:
    return value.quantize(Q, rounding=ROUND_DOWN)


def _synthetic_candles() -> list[CandleData]:
    """Synthetic pullback/stabilization fixture with one signal at bar 241."""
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


def _candles_with_bar(index: int, **changes: object) -> list[CandleData]:
    candles = _synthetic_candles()
    candles[index] = candles[index].model_copy(update=changes)
    return candles


def _time_exit_candles() -> list[CandleData]:
    candles = _synthetic_candles()[:242]
    for _ in range(70):
        open_time = candles[-1].open_time + H4
        candles.append(
            CandleData(
                symbol="BTCUSDT",
                timeframe=Timeframe.H4,
                open_time=open_time,
                close_time=open_time + H4,
                open=Decimal("131.9"),
                high=Decimal("132.5"),
                low=Decimal("131.5"),
                close=Decimal("132.0"),
                volume=Decimal("10"),
                is_closed=True,
            )
        )
    return candles


@pytest.fixture(scope="module")
def target_candles() -> list[CandleData]:
    return _synthetic_candles()


@pytest.fixture(scope="module")
def target_output(target_candles: list[CandleData]) -> dict[str, Any]:
    return evaluate_candles(target_candles, period_label="synthetic")


def _gate_map(artifact: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {gate["gate_id"]: gate for gate in artifact["gates"]}


def _source_trade_template(template: dict[str, Any]) -> dict[str, Any]:
    return copy.deepcopy(template["candidate"]["trades"][0])


def _make_source_artifact(
    template: dict[str, Any],
    *,
    label: str,
    start: datetime,
    end_exclusive: datetime,
    bars_processed: int,
    trade_id_start: int,
    quarters: list[datetime],
    trade_count: int,
    net_pnl: str = "0.000000",
) -> dict[str, Any]:
    artifact = copy.deepcopy(template)
    artifact["period"].update(
        {
            "label": label,
            "start": start.isoformat(),
            "end_exclusive": end_exclusive.isoformat(),
            "bars_processed": bars_processed,
            "authorized_historical_period": label in AUTHORIZED_PERIODS,
        }
    )
    base_row = _source_trade_template(template)
    rows: list[dict[str, Any]] = []
    events: list[tuple[int, int, dict[str, Any]]] = []
    for index in range(trade_count):
        quarter = quarters[index % len(quarters)]
        occurrence = index // len(quarters)
        entry_time = quarter + H4 * (4 * occurrence + 1)
        entry_index = int((entry_time - start).total_seconds() // (4 * 3600))
        signal_index = entry_index - 1
        exit_index = entry_index + 2
        exit_time = start + H4 * exit_index
        row = copy.deepcopy(base_row)
        row.update(
            {
                "trade_id": trade_id_start + index,
                "signal_bar_index": signal_index,
                "entry_bar_index": entry_index,
                "exit_bar_index": exit_index,
                "holding_bars": exit_index - entry_index,
                "signal_timestamp": entry_time.isoformat(),
                "entry_execution_timestamp": entry_time.isoformat(),
                "exit_signal_timestamp": exit_time.isoformat(),
                "exit_execution_timestamp": exit_time.isoformat(),
                "gross_pnl": net_pnl,
                "net_pnl": net_pnl,
            }
        )
        rows.append(row)
        events.extend(
            [
                (
                    signal_index,
                    0,
                    {
                        "event": "entry_signal",
                        "bar": signal_index,
                        "close": "131.200000",
                        "atr": "1.227500",
                        "target": row["target_price"],
                    },
                ),
                (
                    entry_index,
                    1,
                    {
                        "event": "entry_filled",
                        "bar": entry_index,
                        "entry_price": row["entry_price"],
                        "quantity": row["quantity"],
                        "stop": row["initial_stop_trigger"],
                        "target": row["target_price"],
                        "cap_binding": row["cap_binding"],
                    },
                ),
                (
                    exit_index - 1,
                    2,
                    {
                        "event": "exit_scheduled",
                        "bar": exit_index - 1,
                        "reason": row["exit_reason"],
                    },
                ),
                (
                    exit_index,
                    3,
                    {
                        "event": "exit_filled",
                        "bar": exit_index,
                        "reason": row["exit_reason"],
                        "fill": row["exit_price"],
                        "net_pnl": row["net_pnl"],
                    },
                ),
            ]
        )
    events.sort(key=lambda item: (item[0], item[1]))
    total_net = Decimal(net_pnl) * trade_count
    artifact["candidate"].update(
        {
            "trades": rows,
            "events": [event for _, _, event in events],
            "trade_count": len(rows),
            "initial_equity": "1000.000000",
            "final_equity": str(_q(Decimal("1000") + total_net)),
        }
    )
    artifact["statistics"]["trade"]["trade_count"] = len(rows)
    artifact["decision"] = "INCONCLUSIVE"
    return artifact


def _make_pair(
    template: dict[str, Any],
    *,
    dev_trades: int,
    val_trades: int,
    dev_quarters: list[datetime],
    val_quarters: list[datetime],
    dev_start: datetime = datetime(2021, 1, 1, tzinfo=UTC),
    dev_end: datetime = datetime(2023, 1, 1, tzinfo=UTC),
    val_start: datetime = datetime(2023, 1, 1, tzinfo=UTC),
    val_end: datetime = datetime(2024, 1, 1, tzinfo=UTC),
    dev_bars: int = 4380,
    val_bars: int = 2190,
) -> tuple[dict[str, Any], dict[str, Any]]:
    dev = _make_source_artifact(
        template,
        label="development",
        start=dev_start,
        end_exclusive=dev_end,
        bars_processed=dev_bars,
        trade_id_start=1,
        quarters=dev_quarters,
        trade_count=dev_trades,
    )
    val = _make_source_artifact(
        template,
        label="validation",
        start=val_start,
        end_exclusive=val_end,
        bars_processed=val_bars,
        trade_id_start=dev_trades + 1,
        quarters=val_quarters,
        trade_count=val_trades,
    )
    return dev, val


# ---------------------------------------------------------------------------
# Finding A — frozen configuration enforcement (independent verification).
# ---------------------------------------------------------------------------


def test_finding_a_frozen_configuration_canonical_identity_independent() -> None:
    expected_fields: dict[str, Any] = {
        "initial_equity": Decimal("1000"),
        "default_cost_scenario": "base",
        "bootstrap_resamples": 10000,
        "bootstrap_seed": 20240101,
        "confidence_level": Decimal("0.95"),
        "block_days": 28,
        "block_sensitivity_days": (14, 28, 56),
        "sample_admissibility_min_total": 40,
        "sample_admissibility_min_validation": 15,
        "sample_pass_min_total": 60,
        "sample_pass_min_validation": 20,
        "sample_pass_min_entry_quarters": 8,
        "gross_edge_floor_bp": Decimal("96"),
        "gross_ci_floor_bp": Decimal("50"),
        "max_drawdown": Decimal("0.40"),
        "max_top1_gross_win_share": Decimal("0.50"),
        "stability_folds": 4,
        "min_non_negative_folds": 2,
        "max_fold_net_pnl_share": Decimal("0.75"),
        "workers": 1,
        "ram_target_gb": 4,
        "ram_hard_limit_gb": 6,
        "historical_evaluation_enabled": False,
        "test_period_authorization_enabled": False,
    }
    assert {field.name for field in fields(EvaluationConfig)} == set(expected_fields)
    for name, expected in expected_fields.items():
        assert getattr(FROZEN_CONFIG, name) == expected
    assert FROZEN_CONFIG.initial_equity == FROZEN_INITIAL_EQUITY == Decimal("1000")
    assert FROZEN_CONFIG.default_cost_scenario == FROZEN_PRIMARY_COST_SCENARIO == "base"
    assert FROZEN_CONFIG.validate() is None
    assert FROZEN_CONFIG_HASH == (
        "7da3ab21ddb0454fd601d7af19b987db640fc0746cf33c8e38f7ac732b465510"
    )
    expected_cost = {
        "optimistic": {
            "fee_bp": "13",
            "half_spread_bp": "2",
            "slippage_bp": "2",
            "impact_bp": "0",
            "adverse_bp": "4",
            "round_trip_bp": "34",
        },
        "base": {
            "fee_bp": "13",
            "half_spread_bp": "5",
            "slippage_bp": "5",
            "impact_bp": "2",
            "adverse_bp": "12",
            "round_trip_bp": "50",
        },
        "conservative": {
            "fee_bp": "13",
            "half_spread_bp": "15",
            "slippage_bp": "15",
            "impact_bp": "5",
            "adverse_bp": "35",
            "round_trip_bp": "96",
        },
    }
    assert FROZEN_COST_SCENARIOS == expected_cost
    expected_canonical: dict[str, Any] = dict(expected_fields)
    expected_canonical["cost_scenarios_bp_per_side"] = expected_cost
    expected_canonical["splits"] = {
        "development": {
            "start": "2021-01-01T00:00:00+00:00",
            "end_exclusive": "2023-01-01T00:00:00+00:00",
        },
        "validation": {
            "start": "2023-01-01T00:00:00+00:00",
            "end_exclusive": "2024-01-01T00:00:00+00:00",
        },
        "quarantine": {
            "start": "2024-01-01T00:00:00+00:00",
            "end_exclusive": "2024-07-01T00:00:00+00:00",
        },
        "test_untouched": {
            "start": "2024-07-01T00:00:00+00:00",
            "end_exclusive": "2026-09-01T00:00:00+00:00",
        },
    }
    expected_canonical["authorized_periods"] = ["development", "validation"]
    expected_canonical["forbidden_periods"] = ["quarantine", "test_untouched"]
    expected_canonical["preregistration_sha256"] = (
        "a63a17f51c5ddd3c10c4380ba1fd61d13a2e03ba3a3358b5fdfc3922d995c484"
    )
    expected_json = json.dumps(
        expected_canonical, sort_keys=True, separators=(",", ":"), default=str
    )
    assert FROZEN_CONFIG.canonical_dict() == expected_canonical
    assert FROZEN_CONFIG.canonical_json() == expected_json
    assert FROZEN_CONFIG.config_hash() == FROZEN_CONFIG_HASH
    assert hashlib.sha256(expected_json.encode()).hexdigest() == FROZEN_CONFIG_HASH
    with pytest.raises(FrozenInstanceError):
        FROZEN_CONFIG.initial_equity = Decimal("1000000")  # type: ignore[misc]


@pytest.mark.parametrize(
    "changes",
    [
        {"initial_equity": Decimal("1000000")},
        {"initial_equity": Decimal("1")},
        {"initial_equity": Decimal("1000.000001")},
        {"default_cost_scenario": "optimistic"},
        {"default_cost_scenario": "conservative"},
        {"default_cost_scenario": "unknown"},
        {"bootstrap_resamples": 9999},
        {"bootstrap_seed": 1},
        {"confidence_level": Decimal("0.90")},
        {"block_days": 14},
        {"block_sensitivity_days": (14, 28)},
        {"sample_admissibility_min_total": 39},
        {"sample_admissibility_min_validation": 14},
        {"sample_pass_min_total": 59},
        {"sample_pass_min_validation": 19},
        {"sample_pass_min_entry_quarters": 7},
        {"gross_edge_floor_bp": Decimal("95")},
        {"gross_ci_floor_bp": Decimal("49")},
        {"max_drawdown": Decimal("0.41")},
        {"max_top1_gross_win_share": Decimal("0.51")},
        {"stability_folds": 3},
        {"min_non_negative_folds": 1},
        {"max_fold_net_pnl_share": Decimal("0.80")},
        {"workers": 2},
        {"ram_target_gb": 5},
        {"ram_hard_limit_gb": 7},
        {"historical_evaluation_enabled": True},
        {"test_period_authorization_enabled": True},
    ],
)
def test_finding_a_every_frozen_field_mutation_is_rejected(
    changes: dict[str, Any], target_candles: list[CandleData]
) -> None:
    config = replace(FROZEN_CONFIG, **changes)
    assert config.config_hash() != FROZEN_CONFIG_HASH
    with pytest.raises(FrozenConfigurationError):
        config.validate()
    with pytest.raises(FrozenConfigurationError):
        evaluate_candles(target_candles, period_label="synthetic", config=config)
    with pytest.raises(FrozenConfigurationError):
        run_authorized_evaluation(period="development", config=config)
    with pytest.raises(FrozenConfigurationError):
        run_authorized_development_and_validation(config=config)
    with pytest.raises(FrozenConfigurationError):
        combine_period_results({}, {}, config=config)
    with pytest.raises(FrozenConfigurationError):
        reproducibility_manifest(config=config)
    with pytest.raises(FrozenConfigurationError):
        load_authorized_candles(period="development", config=config)
    empty_metrics = GateMetrics(**{field.name: None for field in fields(GateMetrics)})
    with pytest.raises(FrozenConfigurationError):
        build_gate_table(empty_metrics, config)
    with pytest.raises(FrozenConfigurationError):
        trade_statistics([], config)
    with pytest.raises(FrozenConfigurationError):
        portfolio_bootstraps([], config)
    with pytest.raises(FrozenConfigurationError):
        fold_statistics([], total_bars=10, config=config)
    with pytest.raises(FrozenConfigurationError):
        risk_limits_ok([], config)


def test_finding_a_nested_shared_objects_cannot_be_mutated(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(stage3as_config.FROZEN_COST_SCENARIOS["base"], "round_trip_bp", "10")
    with pytest.raises(FrozenConfigurationError):
        FROZEN_CONFIG.validate()
    monkeypatch.undo()

    monkeypatch.setitem(
        stage3as_config.SPLITS,
        "development",
        (datetime(2021, 1, 1, 4, tzinfo=UTC), datetime(2023, 1, 1, tzinfo=UTC)),
    )
    with pytest.raises(FrozenConfigurationError):
        FROZEN_CONFIG.validate()
    monkeypatch.undo()

    monkeypatch.setattr(
        stage3as_config,
        "AUTHORIZED_PERIODS",
        frozenset({"development", "validation", "quarantine"}),
    )
    with pytest.raises(FrozenConfigurationError):
        FROZEN_CONFIG.validate()
    monkeypatch.undo()
    assert FROZEN_CONFIG.validate() is None


def test_finding_a_validation_precedes_any_data_or_loader_access(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    modified = replace(FROZEN_CONFIG, initial_equity=Decimal("1000000"))

    def fail_access(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("invalid configuration must be rejected before data access")

    monkeypatch.setattr(stage3as_data, "resolve_repo_path", fail_access)
    monkeypatch.setattr(stage3as_data, "file_sha256", fail_access)
    monkeypatch.setattr(stage3as_data, "_iter_dataset_rows", fail_access)
    monkeypatch.setattr(stage3as_harness, "load_authorized_candles", fail_access)
    monkeypatch.setattr(stage3as_harness, "validate_evaluation_candles", fail_access)
    monkeypatch.setattr(stage3as_harness, "verify_candidate_contract", fail_access)
    with pytest.raises(FrozenConfigurationError):
        load_authorized_candles(period="development", dataset_path="x.json", config=modified)
    with pytest.raises(FrozenConfigurationError):
        run_authorized_evaluation(period="development", config=modified)
    with pytest.raises(FrozenConfigurationError):
        run_authorized_development_and_validation(config=modified)
    with pytest.raises(FrozenConfigurationError):
        combine_period_results({}, {}, config=modified)
    with pytest.raises(FrozenConfigurationError):
        reproducibility_manifest(config=modified)
    with pytest.raises(FrozenConfigurationError):
        evaluate_candles([], period_label="synthetic", config=modified)


def test_finding_a_primary_and_reporting_cost_scenarios_are_preserved(
    target_output: dict[str, Any],
) -> None:
    assert target_output["cost_scenario"] == "base"
    assert target_output["config_hash"] == FROZEN_CONFIG_HASH
    assert target_output["config"]["initial_equity"] == "1000.000000"
    assert target_output["config"]["workers"] == 1
    assert target_output["config"]["ram_target_gb"] <= 4
    assert target_output["config"]["ram_hard_limit_gb"] <= 6
    assert set(target_output["statistics"]["scenario_summaries"]) == set(FROZEN_COST_SCENARIOS)
    assert target_output["statistics"]["cost_sensitivity"]["net_returns"] == {
        name: target_output["statistics"]["scenario_summaries"][name]["net_return"]
        for name in ("optimistic", "base", "conservative")
    }
    for name in ("optimistic", "conservative", "unknown"):
        with pytest.raises(ValueError):
            evaluate_candles(
                _synthetic_candles(),
                period_label="synthetic",
                cost_scenario_name=name,
            )


def test_residual_finding_a_forged_configuration_object_with_copied_hash(
    target_candles: list[CandleData],
) -> None:
    class ForgedConfig(EvaluationConfig):
        def validate(self) -> None:
            return None

        def canonical_dict(self) -> dict[str, Any]:
            return FROZEN_CONFIG.canonical_dict()

        def canonical_json(self) -> str:
            return FROZEN_CONFIG.canonical_json()

        def config_hash(self) -> str:
            return FROZEN_CONFIG_HASH

    forged = ForgedConfig(
        initial_equity=Decimal("1000000"),
        default_cost_scenario="base",
        sample_pass_min_total=1,
        sample_pass_min_validation=1,
        sample_pass_min_entry_quarters=1,
    )
    with pytest.raises(FrozenConfigurationError):
        evaluate_candles(target_candles, period_label="synthetic", config=forged)


def test_residual_finding_a_serialized_artifact_config_mutation_rejected(
    target_output: dict[str, Any],
) -> None:
    dev, val = _make_pair(
        target_output,
        dev_trades=40,
        val_trades=20,
        dev_quarters=[QA, QB, QC, QD],
        val_quarters=[VA, VB, VC, VD],
    )
    dev["config"]["initial_equity"] = "1000000.000000"
    dev["config"]["workers"] = 99
    with pytest.raises(ValueError):
        combine_period_results(dev, val)


# ---------------------------------------------------------------------------
# Finding B — sample-size integrity (independent verification).
# ---------------------------------------------------------------------------


def test_finding_b_original_sample_size_override_exploit_is_removed(
    target_output: dict[str, Any],
) -> None:
    for function in (
        evaluate_candles,
        combine_period_results,
        run_authorized_evaluation,
        run_authorized_development_and_validation,
    ):
        assert "sample_size" not in inspect.signature(function).parameters
    with pytest.raises(TypeError):
        evaluate_candles(
            _synthetic_candles(),
            period_label="synthetic",
            sample_size=SampleSize(total_trades=60, validation_trades=20, entry_quarters=8),
        )  # type: ignore[call-arg]
    assert target_output["candidate"]["trade_count"] == 1
    assert _gate_map(target_output)["G2"]["status"] == "INCONCLUSIVE"
    assert _gate_map(target_output)["G2"]["observed_value"] == {
        "total_dev_val_trades": 1,
        "validation_trades": 1,
        "entry_quarters": 1,
    }
    assert target_output["decision"] == "INCONCLUSIVE"


@pytest.mark.parametrize(
    ("dev_trades", "val_trades", "dev_quarters", "val_quarters", "expected_g2"),
    [
        (40, 20, [QA, QB, QC, QD], [VA, VB, VC, VD], "PASS"),
        (39, 20, [QA, QB, QC, QD], [VA, VB, VC, VD], "INCONCLUSIVE"),
        (40, 19, [QA, QB, QC, QD], [VA, VB, VC, VD], "INCONCLUSIVE"),
        (40, 20, [QA, QB, QC], [VA, VB, VC, VD], "INCONCLUSIVE"),
        (20, 10, [QA, QB], [VA], "INCONCLUSIVE"),
        (0, 0, [QA], [VA], "INCONCLUSIVE"),
    ],
)
def test_finding_b_derived_counts_and_floor_boundaries(
    target_output: dict[str, Any],
    dev_trades: int,
    val_trades: int,
    dev_quarters: list[datetime],
    val_quarters: list[datetime],
    expected_g2: str,
) -> None:
    dev, val = _make_pair(
        target_output,
        dev_trades=dev_trades,
        val_trades=val_trades,
        dev_quarters=dev_quarters,
        val_quarters=val_quarters,
    )
    combined = combine_period_results(dev, val)
    metrics = combined["gate_metrics"]
    assert metrics["trade_count"] == dev_trades + val_trades
    assert metrics["validation_trade_count"] == val_trades
    expected_quarters = {
        quarter
        for quarter in (
            [dev_quarters[index % len(dev_quarters)] for index in range(dev_trades)]
            + [val_quarters[index % len(val_quarters)] for index in range(val_trades)]
        )
    }
    assert metrics["entry_quarter_count"] == len(expected_quarters)
    assert _gate_map(combined)["G2"]["status"] == expected_g2
    if expected_g2 != "PASS":
        assert combined["decision"] == "INCONCLUSIVE"


def test_finding_b_quarter_metadata_and_gate_metrics_are_ignored(
    target_output: dict[str, Any],
) -> None:
    dev, val = _make_pair(
        target_output,
        dev_trades=20,
        val_trades=10,
        dev_quarters=[QA, QB],
        val_quarters=[VA, VB, VC, VD],
    )
    dev["statistics"]["trade"]["entry_quarter_count"] = 99
    dev["statistics"]["trade"]["entry_quarters"] = ["FAKE-Q"] * 99
    dev["gate_metrics"].update(
        {"trade_count": 60, "validation_trade_count": 20, "entry_quarter_count": 8}
    )
    dev["gates"][1]["status"] = "PASS"
    combined = combine_period_results(dev, val)
    assert combined["gate_metrics"]["trade_count"] == 30
    assert combined["gate_metrics"]["validation_trade_count"] == 10
    assert combined["gate_metrics"]["entry_quarter_count"] == 6
    assert _gate_map(combined)["G2"]["status"] == "INCONCLUSIVE"

    dev2, val2 = _make_pair(
        target_output,
        dev_trades=40,
        val_trades=20,
        dev_quarters=[QA, QB, QC, QD],
        val_quarters=[VA, VB, VC, VD],
    )
    assert _gate_map(combine_period_results(dev2, val2))["G2"]["status"] == "PASS"
    val2["statistics"]["trade"]["entry_quarter_count"] = 1
    val2["statistics"]["trade"]["entry_quarters"] = ["ONE"]
    assert combine_period_results(dev2, val2)["gate_metrics"]["entry_quarter_count"] == 8

    # Moving all valid validation entries into one quarter reduces the
    # derived count even if metadata claims otherwise.
    dev_shift, val_shift = _make_pair(
        target_output,
        dev_trades=20,
        val_trades=10,
        dev_quarters=[QA, QB],
        val_quarters=[VA],
    )
    assert combine_period_results(dev_shift, val_shift)["gate_metrics"]["entry_quarter_count"] == 3


def test_finding_b_inconsistent_fabricated_and_duplicate_artifacts_rejected(
    target_output: dict[str, Any],
) -> None:
    dev, val = _make_pair(
        target_output,
        dev_trades=20,
        val_trades=10,
        dev_quarters=[QA, QB],
        val_quarters=[VA],
    )
    broken = copy.deepcopy(dev)
    broken["candidate"]["trade_count"] = 60
    with pytest.raises(ValueError, match="trade_count"):
        combine_period_results(broken, val)

    broken_stats = copy.deepcopy(dev)
    broken_stats["statistics"]["trade"]["trade_count"] = 60
    with pytest.raises(ValueError, match="statistics trade_count"):
        combine_period_results(broken_stats, val)

    incomplete = copy.deepcopy(dev)
    del incomplete["candidate"]["trades"][0]["net_pnl"]
    with pytest.raises(ValueError, match="fields do not match Trade schema"):
        combine_period_results(incomplete, val)

    unreconciled = copy.deepcopy(dev)
    unreconciled["candidate"]["final_equity"] = "1001.000000"
    with pytest.raises(ValueError, match="does not reconcile"):
        combine_period_results(unreconciled, val)

    wrong_initial = copy.deepcopy(dev)
    wrong_initial["candidate"]["initial_equity"] = "1000000.000000"
    with pytest.raises(ValueError, match="initial equity"):
        combine_period_results(wrong_initial, val)

    out_of_period = copy.deepcopy(dev)
    out_of_period["candidate"]["trades"][0]["entry_execution_timestamp"] = datetime(
        2030, 1, 1, tzinfo=UTC
    ).isoformat()
    out_of_period["candidate"]["trades"][0]["exit_execution_timestamp"] = datetime(
        2030, 1, 1, 4, tzinfo=UTC
    ).isoformat()
    with pytest.raises(ValueError, match="outside its source period"):
        combine_period_results(out_of_period, val)

    duplicate = copy.deepcopy(dev)
    duplicate["candidate"]["trades"].append(copy.deepcopy(duplicate["candidate"]["trades"][0]))
    duplicate["candidate"]["trade_count"] = 21
    duplicate["statistics"]["trade"]["trade_count"] = 21
    with pytest.raises(ValueError, match="duplicate"):
        combine_period_results(duplicate, val)

    duplicate_id = copy.deepcopy(duplicate)
    duplicate_id["candidate"]["trades"][-1]["trade_id"] = 999
    with pytest.raises(ValueError, match="duplicates"):
        combine_period_results(duplicate_id, val)


def test_finding_b_skipped_orders_and_empty_artifacts_never_count(
    target_output: dict[str, Any],
) -> None:
    # A 4h bar whose entry gaps above the minimum target threshold is skipped.
    skipped_candles = _synthetic_candles()
    skipped_candles[242] = skipped_candles[242].model_copy(
        update={
            "open": Decimal("137"),
            "high": Decimal("137.5"),
            "low": Decimal("136.5"),
            "close": Decimal("137"),
        }
    )
    for index in range(243, len(skipped_candles)):
        close = Decimal("137") - Decimal(index - 241) * Decimal("0.8")
        skipped_candles[index] = skipped_candles[index].model_copy(
            update={
                "open": close - Decimal("0.2"),
                "high": close + Decimal("0.3"),
                "low": close - Decimal("0.4"),
                "close": close,
            }
        )
    skipped = evaluate_candles(skipped_candles, period_label="synthetic")
    assert skipped["candidate"]["trade_count"] == 0
    assert any(event.get("event") == "entry_skipped" for event in skipped["candidate"]["events"])
    assert _gate_map(skipped)["G2"]["status"] == "INCONCLUSIVE"
    assert skipped["decision"] == "INCONCLUSIVE"
    assert all(
        reason != "entry_skipped"
        for reason in [t["exit_reason"] for t in skipped["candidate"]["trades"]]
    )

    empty_dev, empty_val = _make_pair(
        target_output,
        dev_trades=0,
        val_trades=0,
        dev_quarters=[QA],
        val_quarters=[VA],
    )
    combined = combine_period_results(empty_dev, empty_val)
    assert combined["candidate"]["trade_count"] == 0
    assert combined["gate_metrics"]["trade_count"] == 0
    assert _gate_map(combined)["G2"]["status"] == "INCONCLUSIVE"
    assert combined["decision"] == "INCONCLUSIVE"
    assert target_output


def test_residual_finding_b_formatting_variant_duplicate_inflates_count(
    target_output: dict[str, Any],
) -> None:
    dev, val = _make_pair(
        target_output,
        dev_trades=20,
        val_trades=10,
        dev_quarters=[QA, QB],
        val_quarters=[VA],
    )
    duplicate = copy.deepcopy(dev["candidate"]["trades"][0])
    duplicate["trade_id"] = 999
    duplicate["quantity"] = f"{duplicate['quantity']}0"
    dev["candidate"]["trades"].append(duplicate)
    dev["candidate"]["trade_count"] = 21
    dev["statistics"]["trade"]["trade_count"] = 21
    with pytest.raises(ValueError):
        combine_period_results(dev, val)


def test_residual_finding_b_fabricated_split_and_validation_label_rejected(
    target_output: dict[str, Any],
) -> None:
    dev, val = _make_pair(
        target_output,
        dev_trades=40,
        val_trades=20,
        dev_quarters=[QA, QB, QC, QD],
        val_quarters=[
            datetime(2022, 1, 1, tzinfo=UTC),
            datetime(2022, 4, 1, tzinfo=UTC),
            datetime(2022, 7, 1, tzinfo=UTC),
            datetime(2022, 10, 1, tzinfo=UTC),
        ],
        dev_start=datetime(2021, 1, 1, tzinfo=UTC),
        dev_end=datetime(2022, 1, 1, tzinfo=UTC),
        val_start=datetime(2022, 1, 1, tzinfo=UTC),
        val_end=datetime(2023, 1, 1, tzinfo=UTC),
        dev_bars=4380,
        val_bars=4380,
    )
    with pytest.raises(ValueError):
        combine_period_results(dev, val)


def test_residual_finding_b_injected_trade_contradicting_skipped_event_rejected(
    target_output: dict[str, Any],
) -> None:
    skipped_candles = _synthetic_candles()
    skipped_candles[242] = skipped_candles[242].model_copy(
        update={
            "open": Decimal("137"),
            "high": Decimal("137.5"),
            "low": Decimal("136.5"),
            "close": Decimal("137"),
        }
    )
    for index in range(243, len(skipped_candles)):
        close = Decimal("137") - Decimal(index - 241) * Decimal("0.8")
        skipped_candles[index] = skipped_candles[index].model_copy(
            update={
                "open": close - Decimal("0.2"),
                "high": close + Decimal("0.3"),
                "low": close - Decimal("0.4"),
                "close": close,
            }
        )
    skipped = evaluate_candles(skipped_candles, period_label="synthetic")
    assert any(event.get("event") == "entry_skipped" for event in skipped["candidate"]["events"])
    injected = copy.deepcopy(skipped)
    injected["period"].update(
        {
            "label": "development",
            "start": "2021-01-01T00:00:00+00:00",
            "end_exclusive": "2023-01-01T00:00:00+00:00",
            "bars_processed": 4380,
            "authorized_historical_period": True,
        }
    )
    trade = _source_trade_template(target_output)
    injected["candidate"].update(
        {
            "trades": [trade],
            "trade_count": 1,
            "initial_equity": "1000.000000",
            "final_equity": "1021.692515",
        }
    )
    injected["statistics"]["trade"]["trade_count"] = 1
    val = _make_source_artifact(
        target_output,
        label="validation",
        start=datetime(2023, 1, 1, tzinfo=UTC),
        end_exclusive=datetime(2024, 1, 1, tzinfo=UTC),
        bars_processed=2190,
        trade_id_start=100,
        quarters=[VA],
        trade_count=0,
    )
    with pytest.raises(ValueError):
        combine_period_results(injected, val)


# ---------------------------------------------------------------------------
# Finding C — forbidden-period OHLCV parsing (independent adversarial tests).
# ---------------------------------------------------------------------------

MARKERS = (
    "FORBIDDEN_OPEN_MARKER",
    "FORBIDDEN_HIGH_MARKER",
    "FORBIDDEN_LOW_MARKER",
    "FORBIDDEN_CLOSE_MARKER",
    "FORBIDDEN_NESTED_MARKER",
)


def _dataset_row(
    open_time: datetime,
    *,
    open_: object = "100",
    high: object = "101",
    low: object = "99",
    close: object = "100.5",
    volume: object = "10",
) -> dict[str, Any]:
    return {
        "symbol": "BTCUSDT",
        "timeframe": "4h",
        "open_time": open_time.isoformat().replace("+00:00", "Z"),
        "close_time": (open_time + H4).isoformat().replace("+00:00", "Z"),
        "open": open_,
        "high": high,
        "low": low,
        "close": close,
        "volume": volume,
        "is_closed": True,
    }


def _forbidden_row(open_time: datetime, *, nested: bool = False) -> dict[str, Any]:
    return _dataset_row(
        open_time,
        open_="FORBIDDEN_OPEN_MARKER",
        high={"payload": ["FORBIDDEN_NESTED_MARKER"]} if nested else "FORBIDDEN_HIGH_MARKER",
        low="FORBIDDEN_LOW_MARKER",
        close="FORBIDDEN_CLOSE_MARKER",
        volume={"nested": [1, 2, {"x": "FORBIDDEN_NESTED_MARKER"}]} if nested else "10",
    )


class _JsonSpy:
    def __init__(self) -> None:
        self.texts: list[str] = []
        self.original = json.loads

    def __call__(self, text: str, *args: Any, **kwargs: Any) -> Any:
        self.texts.append(text)
        return self.original(text, *args, **kwargs)


class _DecimalSpy:
    def __init__(self) -> None:
        self.values: list[str] = []

    def __call__(self, value: object = "0") -> Decimal:
        text = str(value)
        self.values.append(text)
        return Decimal(text)


def _write_dataset(tmp_path: Path, raw: str) -> Path:
    path = tmp_path / "dataset.json"
    path.write_text(raw)
    return path


def test_finding_c_scanner_and_parser_spies_skip_forbidden_ohlcv(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    start = datetime(2021, 1, 1, tzinfo=UTC)
    end_exclusive = start + 2 * H4
    rows: list[dict[str, Any]] = [
        _forbidden_row(start - H4, nested=True),
        _dataset_row(start, open_="200", high="201", low="199", close="200.5"),
        _forbidden_row(start - timedelta(hours=2), nested=True),
        _dataset_row(start + H4, open_="202", high="203", low="201", close="202.5"),
        _forbidden_row(end_exclusive, nested=True),
        _forbidden_row(end_exclusive + H4),
    ]
    raw = json.dumps(rows)
    # Insert malformed bare JSON tokens inside forbidden payloads. They must be
    # structurally skipped, never decoded/validated by json.loads/Decimal.
    raw = raw.replace('"FORBIDDEN_HIGH_MARKER"', "1.2.3", 1)
    raw = raw.replace('"FORBIDDEN_CLOSE_MARKER"', "9.9.9", 1)
    path = _write_dataset(tmp_path, raw)
    json_spy = _JsonSpy()
    decimal_spy = _DecimalSpy()
    monkeypatch.setattr(stage3as_data.json, "loads", json_spy)
    monkeypatch.setattr(stage3as_data, "Decimal", decimal_spy)

    observed = list(stage3as_data._iter_dataset_rows(path, start, end_exclusive))
    assert [open_time for _index, open_time, _row in observed] == [
        start - H4,
        start,
        start - timedelta(hours=2),
        start + H4,
        end_exclusive,
        end_exclusive + H4,
    ]
    assert observed[0][2] is None
    assert observed[2][2] is None
    assert observed[4][2] is None
    assert observed[5][2] is None
    assert observed[1][2] is not None
    assert observed[3][2] is not None
    assert observed[1][2]["open"] == "200"
    assert observed[3][2]["close"] == "202.5"
    joined = "\n".join(json_spy.texts)
    for marker in MARKERS:
        assert marker not in joined
    assert "1.2.3" not in joined
    assert "9.9.9" not in joined
    assert all("FORBIDDEN" not in value for value in decimal_spy.values)
    # Authorized rows were parsed through json.loads as complete row objects.
    assert any('"open": "200"' in text for text in json_spy.texts)
    assert any('"close": "202.5"' in text for text in json_spy.texts)
    # Structural key reads do occur, but never for a forbidden payload value.
    assert '"open_time"' in json_spy.texts


def test_finding_c_loader_boundaries_and_mixed_period_safety(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    start = datetime(2021, 1, 1, tzinfo=UTC)
    end_exclusive = start + 2 * H4
    rows = [
        _forbidden_row(start - H4, nested=True),
        _dataset_row(start, open_="200", high="201", low="199", close="200.5"),
        _dataset_row(start + H4, open_="202", high="203", low="201", close="202.5"),
        _forbidden_row(end_exclusive, nested=True),
        _forbidden_row(end_exclusive + H4),
    ]
    path = _write_dataset(tmp_path, json.dumps(rows))
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    monkeypatch.setattr(stage3as_data, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(stage3as_data, "DATASET_PATH", "dataset.json")
    monkeypatch.setattr(stage3as_data, "DATASET_SHA256", sha)
    monkeypatch.setattr(stage3as_data, "DATASET_TOTAL_BARS", len(rows))
    monkeypatch.setattr(
        stage3as_data,
        "SPLITS",
        {
            "development": (start, end_exclusive),
            "validation": (end_exclusive, end_exclusive + H4),
            "quarantine": (
                datetime(2024, 1, 1, tzinfo=UTC),
                datetime(2024, 7, 1, tzinfo=UTC),
            ),
            "test_untouched": (
                datetime(2024, 7, 1, tzinfo=UTC),
                datetime(2026, 9, 1, tzinfo=UTC),
            ),
        },
    )
    monkeypatch.setattr(stage3as_data, "EXPECTED_PERIOD_BARS", {"development": 2, "validation": 1})
    validated: list[list[CandleData]] = []

    def record_validation(candles: list[CandleData], *, period_label: str) -> None:
        assert period_label == "development"
        validated.append(list(candles))

    monkeypatch.setattr(stage3as_data, "validate_evaluation_candles", record_validation)
    json_spy = _JsonSpy()
    decimal_spy = _DecimalSpy()
    monkeypatch.setattr(stage3as_data.json, "loads", json_spy)
    monkeypatch.setattr(stage3as_data, "Decimal", decimal_spy)

    candles = load_authorized_candles(period="development", dataset_path="dataset.json")
    assert len(candles) == 2
    assert [candle.open_time for candle in candles] == [start, start + H4]
    assert [str(candle.open) for candle in candles] == ["200", "202"]
    assert [str(candle.close) for candle in candles] == ["200.5", "202.5"]
    assert validated == [candles]
    joined = "\n".join(json_spy.texts)
    for marker in MARKERS:
        assert marker not in joined
    assert all("FORBIDDEN" not in value for value in decimal_spy.values)


def test_finding_c_forbidden_period_rejected_before_file_or_hash_access(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail_access(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("forbidden period must be rejected before file access")

    monkeypatch.setattr(stage3as_data, "resolve_repo_path", fail_access)
    monkeypatch.setattr(stage3as_data, "file_sha256", fail_access)
    monkeypatch.setattr(stage3as_data, "_iter_dataset_rows", fail_access)
    monkeypatch.setattr(stage3as_harness, "load_authorized_candles", fail_access)
    for forbidden in ("quarantine", "test_untouched", "all", "full_history"):
        with pytest.raises(ValueError):
            load_authorized_candles(period=forbidden)
    for forbidden in ("quarantine", "test_untouched", "all", "full_history"):
        with pytest.raises(ValueError):
            run_authorized_evaluation(period=forbidden)


def test_finding_c_malformed_json_timestamps_and_authorized_ohlcv_fail(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    start = datetime(2021, 1, 1, tzinfo=UTC)
    malformed_timestamp = _dataset_row(start)
    malformed_timestamp["open_time"] = "not-a-timestamp"
    path = _write_dataset(tmp_path, json.dumps([malformed_timestamp]))
    with pytest.raises(ValueError):
        list(stage3as_data._iter_dataset_rows(path, start, start + H4))

    missing_timestamp = _dataset_row(start)
    del missing_timestamp["open_time"]
    path = _write_dataset(tmp_path, json.dumps([missing_timestamp]))
    with pytest.raises(ValueError, match="missing open_time"):
        list(stage3as_data._iter_dataset_rows(path, start, start + H4))

    for raw in (
        '[{"open_time": "2021-01-01T00:00:00Z", "open": 1}] trailing',
        '[{"open_time": "2021-01-01T00:00:00Z", "open": 1},]',
        "[{open_time: 1}]",
        '[{"open_time": "2021-01-01T00:00:00Z", "open": 1}',
    ):
        path = _write_dataset(tmp_path, raw)
        with pytest.raises(ValueError):
            list(stage3as_data._iter_dataset_rows(path, start, start + H4))

    end_exclusive = start + H4
    rows = [
        _dataset_row(start, open_="NOT_A_DECIMAL", high="201", low="199", close="200.5"),
    ]
    path = _write_dataset(tmp_path, json.dumps(rows))
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    monkeypatch.setattr(stage3as_data, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(stage3as_data, "DATASET_PATH", "dataset.json")
    monkeypatch.setattr(stage3as_data, "DATASET_SHA256", sha)
    monkeypatch.setattr(stage3as_data, "DATASET_TOTAL_BARS", 1)
    monkeypatch.setattr(
        stage3as_data,
        "SPLITS",
        {
            "development": (start, end_exclusive),
            "validation": (end_exclusive, end_exclusive + H4),
            "quarantine": (
                datetime(2024, 1, 1, tzinfo=UTC),
                datetime(2024, 7, 1, tzinfo=UTC),
            ),
            "test_untouched": (
                datetime(2024, 7, 1, tzinfo=UTC),
                datetime(2026, 9, 1, tzinfo=UTC),
            ),
        },
    )
    monkeypatch.setattr(stage3as_data, "EXPECTED_PERIOD_BARS", {"development": 1, "validation": 1})
    monkeypatch.setattr(stage3as_data, "validate_evaluation_candles", lambda *a, **k: None)
    with pytest.raises(ValueError, match="invalid authorized candle OHLCV data"):
        load_authorized_candles(period="development", dataset_path="dataset.json")


# ---------------------------------------------------------------------------
# Full harness regression (independently calculated expected values).
# ---------------------------------------------------------------------------


def _sma(candles: list[CandleData], index: int, period: int = 200) -> Decimal:
    return sum(
        (bar.close for bar in candles[index - period + 1 : index + 1]), Decimal("0")
    ) / Decimal(period)


def _atr(candles: list[CandleData], index: int, period: int = 20) -> Decimal:
    ranges: list[Decimal] = []
    for cursor in range(index - period + 1, index + 1):
        bar = candles[cursor]
        previous_close = candles[cursor - 1].close
        ranges.append(
            max(bar.high - bar.low, abs(bar.high - previous_close), abs(bar.low - previous_close))
        )
    return sum(ranges, Decimal("0")) / Decimal(period)


def _prior_high(candles: list[CandleData], index: int, lookback: int = 30) -> Decimal:
    return max(bar.high for bar in candles[index - lookback : index])


def _cost_params(name: str) -> tuple[Decimal, Decimal]:
    fee_bp = Decimal("13")
    rates = {
        "optimistic": (Decimal("2"), Decimal("2"), Decimal("0")),
        "base": (Decimal("5"), Decimal("5"), Decimal("2")),
        "conservative": (Decimal("15"), Decimal("15"), Decimal("5")),
    }
    half, slip, impact = rates[name]
    return fee_bp / Decimal("10000"), (half + slip + impact) / Decimal("10000")


def _expected_entry(
    candles: list[CandleData], cost_name: str
) -> tuple[Decimal, Decimal, Decimal, Decimal, Decimal]:
    fee_rate, adverse = _cost_params(cost_name)
    entry_price = _q(candles[242].open * (Decimal("1") + adverse))
    stop_trigger = _q(entry_price - Decimal("2") * _atr(candles, 241))
    stop_fill = _q(stop_trigger * (Decimal("1") - adverse))
    risk_unit = entry_price - stop_fill
    equity = Decimal("1000")
    planned = equity * Decimal("0.01")
    raw_size = planned / risk_unit
    exposure_size = equity * Decimal("0.50") / entry_price
    cash_size = equity / (entry_price * (Decimal("1") + fee_rate))
    quantity = _floor(min(raw_size, exposure_size, cash_size))
    return entry_price, stop_trigger, stop_fill, quantity, planned


def _expected_trade(
    candles: list[CandleData],
    cost_name: str,
    *,
    exit_bar: int,
    exit_reference: Decimal,
) -> dict[str, Decimal]:
    fee_rate, adverse = _cost_params(cost_name)
    entry_price, stop_trigger, stop_fill, quantity, planned = _expected_entry(candles, cost_name)
    entry_notional = _q(quantity * entry_price)
    entry_fee = _q(entry_notional * fee_rate)
    exit_price = _q(exit_reference * (Decimal("1") - adverse))
    exit_notional = _q(quantity * exit_price)
    exit_fee = _q(exit_notional * fee_rate)
    gross = _q((exit_reference - candles[242].open) * quantity)
    fees = _q(entry_fee + exit_fee)
    net = _q((exit_notional - exit_fee) - (entry_notional + entry_fee))
    final = _q(Decimal("1000") + net)
    realized_r = _q(net / planned)
    return {
        "entry_price": entry_price,
        "stop_trigger": stop_trigger,
        "stop_fill": stop_fill,
        "quantity": quantity,
        "entry_notional": entry_notional,
        "entry_fee": entry_fee,
        "exit_price": exit_price,
        "exit_reference": exit_reference,
        "exit_fee": exit_fee,
        "fees": fees,
        "gross": gross,
        "net": net,
        "final": final,
        "realized_r": realized_r,
        "planned": planned,
        "entry_bar": Decimal(242),
        "exit_bar": Decimal(exit_bar),
    }


def test_full_regression_signal_indicators_and_next_open_execution(
    target_candles: list[CandleData], target_output: dict[str, Any]
) -> None:
    bar = target_candles[241]
    sma200 = _sma(target_candles, 241)
    lagged = _sma(target_candles, 241 - 30)
    atr20 = _atr(target_candles, 241)
    high = _prior_high(target_candles, 241)
    assert bar.close > sma200 > lagged
    assert bar.close <= Decimal("0.96") * high
    assert bar.close > target_candles[240].close
    signal = entry_signal(target_candles, 241)
    assert signal is not None
    assert signal.signal_bar_index == 241
    assert signal.signal_timestamp == bar.close_time.isoformat()
    assert signal.signal_close == bar.close
    assert signal.sma200 == sma200
    assert signal.sma200_lag == lagged
    assert signal.atr20 == atr20
    assert signal.prior_high_30 == high
    assert entry_signal(target_candles, 240) is None

    trade = target_output["candidate"]["trades"][0]
    assert trade["signal_bar_index"] == 241
    assert trade["entry_bar_index"] == 242
    assert trade["entry_reference_price"] == str(_q(target_candles[242].open))
    assert trade["entry_execution_timestamp"] == target_candles[242].open_time.isoformat()
    assert trade["exit_reason"] == "target"
    assert trade["exit_bar_index"] == 250
    assert trade["exit_reference_price"] == str(_q(target_candles[250].open))
    assert trade["exit_execution_timestamp"] == target_candles[250].open_time.isoformat()
    assert trade["holding_bars"] == 8

    # No lookahead: future bars cannot change the completed signal or trade.
    mutated = list(target_candles)
    for index in range(251, len(mutated)):
        mutated[index] = mutated[index].model_copy(
            update={
                "open": Decimal("999"),
                "high": Decimal("1000"),
                "low": Decimal("998"),
                "close": Decimal("999.5"),
            }
        )
    assert entry_signal(mutated, 241) == signal
    prefix = evaluate_candles(target_candles[:251], period_label="synthetic")
    assert prefix["candidate"]["trades"][0] == trade
    assert (
        prefix["candidate"]["mark_to_market_curve"]
        == (target_output["candidate"]["mark_to_market_curve"][:251])
    )
    mutated_output = evaluate_candles(mutated, period_label="synthetic")
    assert mutated_output["candidate"]["trades"][0] == trade


def test_full_regression_cost_scenarios_fills_fees_and_accounting(
    target_candles: list[CandleData], target_output: dict[str, Any]
) -> None:
    expected_net = {
        "optimistic": Decimal("22.528932"),
        "base": Decimal("21.692515"),
        "conservative": Decimal("17.543701"),
    }
    expected_final = {
        "optimistic": Decimal("1022.528932"),
        "base": Decimal("1021.692515"),
        "conservative": Decimal("1017.543701"),
    }
    base_trade = target_output["candidate"]["trades"][0]
    expected_base: dict[str, Decimal] | None = None
    for name in ("optimistic", "base", "conservative"):
        expected = _expected_trade(
            target_candles, name, exit_bar=250, exit_reference=target_candles[250].open
        )
        assert expected["net"] == expected_net[name]
        assert expected["final"] == expected_final[name]
        summary = target_output["statistics"]["scenario_summaries"][name]
        assert Decimal(str(summary["final_equity"])) == expected["final"]
        assert summary["net_return"] == pytest.approx(
            float(expected["final"] / Decimal("1000") - Decimal("1"))
        )
        assert summary["reconciliation_ok"] is True
        audit = target_output["ledger_audit"]["by_scenario"][name]
        assert audit["ok"] is True and audit["trade_count"] == 1 and audit["errors"] == []
        if name == "base":
            expected_base = expected
            assert Decimal(base_trade["entry_price"]) == expected["entry_price"]
            assert Decimal(base_trade["quantity"]) == expected["quantity"]
            assert Decimal(base_trade["entry_notional"]) == expected["entry_notional"]
            assert Decimal(base_trade["entry_fee"]) == expected["entry_fee"]
            assert Decimal(base_trade["initial_stop_trigger"]) == expected["stop_trigger"]
            assert Decimal(base_trade["initial_stop_fill"]) == expected["stop_fill"]
            assert Decimal(base_trade["exit_price"]) == expected["exit_price"]
            assert Decimal(base_trade["exit_fee"]) == expected["exit_fee"]
            assert Decimal(base_trade["fees"]) == expected["fees"]
            assert Decimal(base_trade["gross_pnl"]) == expected["gross"]
            assert Decimal(base_trade["net_pnl"]) == expected["net"]
            assert Decimal(base_trade["realized_r"]) == expected["realized_r"]
            assert _q(Decimal(base_trade["gross_pnl"]) - Decimal(base_trade["net_pnl"])) == Decimal(
                base_trade["total_cost"]
            )
            assert Decimal(base_trade["entry_notional"]) + Decimal(base_trade["entry_fee"]) <= 1000
            assert Decimal(base_trade["entry_notional"]) <= 500 + Decimal("0.000001")
            assert Decimal(base_trade["initial_risk_amount"]) <= expected["planned"]
    assert expected_base is not None
    assert target_output["candidate"]["reconciliation_ok"] is True
    assert target_output["candidate"]["reconciliation_residual"] == "0.000000"
    assert target_output["ledger_audit"]["base"]["ok"] is True
    assert target_output["statistics"]["risk_limits_ok"] is True
    assert target_output["statistics"]["cost_sensitivity"]["monotonic_non_increasing"] is True
    assert (
        target_output["statistics"]["cost_sensitivity"]["net_returns"]["optimistic"]
        > (target_output["statistics"]["cost_sensitivity"]["net_returns"]["conservative"])
    )


def test_full_regression_gap_stop_precedence_time_exit_and_liquidation(
    target_candles: list[CandleData],
) -> None:
    gap_candles = _candles_with_bar(
        243,
        open=Decimal("128"),
        high=Decimal("138.5"),
        low=Decimal("127"),
        close=Decimal("138"),
    )
    gap_output = evaluate_candles(gap_candles, period_label="synthetic")
    gap_trade = gap_output["candidate"]["trades"][0]
    assert gap_trade["exit_reason"] == "stop_loss"
    assert gap_trade["exit_bar_index"] == 243
    assert gap_trade["exit_reference_price"] == "128.000000"
    expected_gap_base = _expected_trade(
        gap_candles, "base", exit_bar=243, exit_reference=Decimal("128")
    )
    assert Decimal(gap_trade["net_pnl"]) == expected_gap_base["net"]
    assert gap_output["gap_stop_report"]["gap_through_stop_count"] == 1
    assert gap_output["gap_stop_report"]["normal_stop_loss_count"] == 0
    assert gap_output["ledger_audit"]["base"]["ok"] is True

    # Same-bar stop and target: intrabar stop has precedence.
    both_candles = _candles_with_bar(
        243,
        open=Decimal("131"),
        high=Decimal("138.5"),
        low=Decimal("129"),
        close=Decimal("138"),
    )
    both_output = evaluate_candles(both_candles, period_label="synthetic")
    both_trade = both_output["candidate"]["trades"][0]
    assert both_trade["exit_reason"] == "stop_loss"
    assert both_trade["exit_bar_index"] == 243
    expected_stop = _expected_trade(
        both_candles,
        "base",
        exit_bar=243,
        exit_reference=Decimal(both_trade["exit_reference_price"]),
    )
    assert Decimal(both_trade["initial_stop_fill"]) == expected_stop["stop_fill"]
    assert Decimal(both_trade["net_pnl"]) == expected_stop["net"]

    time_candles = _time_exit_candles()
    time_output = evaluate_candles(time_candles, period_label="synthetic")
    time_trade = time_output["candidate"]["trades"][0]
    assert time_trade["exit_reason"] == "time_exit"
    assert time_trade["exit_bar_index"] == 303
    assert time_trade["holding_bars"] == 61
    assert time_trade["exit_execution_timestamp"] == time_candles[303].open_time.isoformat()

    # End-of-data liquidation on the final bar close reconciles exactly.
    eod_candles = _synthetic_candles()[:244]
    eod_candles[243] = eod_candles[242].model_copy(
        update={
            "open_time": eod_candles[243].open_time,
            "close_time": eod_candles[243].close_time,
            "open": Decimal("132"),
            "high": Decimal("133"),
            "low": Decimal("131"),
            "close": Decimal("132.5"),
        }
    )
    eod_output = evaluate_candles(eod_candles, period_label="synthetic")
    eod_trade = eod_output["candidate"]["trades"][0]
    assert eod_trade["exit_reason"] == "end_of_data_liquidation"
    assert eod_trade["exit_bar_index"] == 243
    assert eod_trade["exit_reference_price"] == "132.500000"
    assert eod_trade["exit_execution_timestamp"] == eod_candles[243].close_time.isoformat()
    expected_eod = _expected_trade(
        eod_candles, "base", exit_bar=243, exit_reference=Decimal("132.5")
    )
    assert Decimal(eod_trade["net_pnl"]) == expected_eod["net"]
    assert Decimal(eod_output["candidate"]["final_equity"]) == expected_eod["final"]
    assert eod_output["ledger_audit"]["base"]["ok"] is True
    assert target_candles


def test_full_regression_drawdown_returns_exposure_benchmarks_and_ledgers(
    target_candles: list[CandleData], target_output: dict[str, Any]
) -> None:
    # Independent daily curve, returns, and drawdown from the bar equity curve.
    daily: list[dict[str, str]] = []
    for row in target_output["candidate"]["mark_to_market_curve"]:
        stamp = datetime.fromisoformat(row["timestamp"])
        day = (stamp - H4).date().isoformat()
        item = {
            "date": day,
            "cash": row["cash"],
            "position_value": row["position_value"],
            "equity": row["equity"],
        }
        if daily and daily[-1]["date"] == day:
            daily[-1] = item
        else:
            daily.append(item)
    assert target_output["daily_equity_curve"] == daily
    returns: list[float] = []
    for index in range(1, len(daily)):
        current = Decimal(daily[index]["equity"])
        previous = Decimal(daily[index - 1]["equity"])
        returns.append(float(current / previous - Decimal("1")))
    assert target_output["statistics"]["daily_return_count"] == len(returns)
    peak = Decimal("1000")
    worst = Decimal("0")
    for row in target_output["candidate"]["mark_to_market_curve"]:
        equity = Decimal(row["equity"])
        if equity > peak:
            peak = equity
        worst = max(worst, (peak - equity) / peak)
    assert target_output["statistics"]["max_drawdown"] == pytest.approx(float(worst))

    curve = target_output["candidate"]["mark_to_market_curve"]
    exposure_fractions = [
        Decimal(row["position_value"]) / Decimal(row["equity"])
        for row in curve
        if Decimal(row["equity"]) > 0
    ]
    average_exposure = sum(exposure_fractions, Decimal("0")) / Decimal(len(exposure_fractions))
    assert target_output["statistics"]["exposure"]["average_exposure_fraction"] == pytest.approx(
        float(average_exposure)
    )

    # Independent buy-and-hold full benchmark arithmetic for all scenarios.
    for name in ("optimistic", "base", "conservative"):
        fee_rate, adverse = _cost_params(name)
        entry_fill = _q(target_candles[0].open * (Decimal("1") + adverse))
        quantity = _floor(Decimal("1000") / (entry_fill * (Decimal("1") + fee_rate)))
        entry_notional = _q(quantity * entry_fill)
        entry_fee = _q(entry_notional * fee_rate)
        exit_fill = _q(target_candles[-1].close * (Decimal("1") - adverse))
        exit_notional = _q(quantity * exit_fill)
        exit_fee = _q(exit_notional * fee_rate)
        final = _q(Decimal("1000") - entry_notional - entry_fee + exit_notional - exit_fee)
        report = benchmark_buy_and_hold(
            candles=target_candles,
            costs=COST_SCENARIOS[name],
            initial_equity=Decimal("1000"),
            exposure_fraction=Decimal("1"),
            name=name,
        )
        assert report["entry_fill"] == str(entry_fill)
        assert report["quantity"] == str(quantity)
        assert report["entry_notional"] == str(entry_notional)
        assert report["entry_fee"] == str(entry_fee)
        assert report["exit_fill"] == str(exit_fill)
        assert report["exit_fee"] == str(exit_fee)
        assert report["final_equity"] == str(final)
    assert target_output["benchmarks"]["buy_and_hold_exposure_matched"] == target_output[
        "benchmarks"
    ]["buy_and_hold_risk_matched"] or (
        {
            key: value
            for key, value in target_output["benchmarks"]["buy_and_hold_exposure_matched"].items()
            if key != "name"
        }
        == {
            key: value
            for key, value in target_output["benchmarks"]["buy_and_hold_risk_matched"].items()
            if key != "name"
        }
    )
    assert target_output["benchmarks"]["cash"]["total_return"] == 0.0
    assert target_output["benchmarks"]["buy_and_hold_exposure_matched"]["name"] == (
        "buy_and_hold_exposure_matched"
    )
    assert target_output["ledger_audit"]["base"]["ok"] is True
    assert target_output["ledger_audit"]["base"]["errors"] == []


def _make_trade(
    trade_id: int,
    *,
    entry_timestamp: str,
    entry_notional: str,
    planned_risk: str,
    gross: str,
    net: str,
    entry_fee: str,
    exit_fee: str,
    spread: str,
    slippage: str,
    impact: str,
    total_cost: str,
) -> Trade:
    return Trade(
        trade_id=trade_id,
        signal_bar_index=trade_id,
        entry_bar_index=trade_id + 1,
        exit_bar_index=trade_id + 4,
        signal_timestamp=entry_timestamp,
        entry_execution_timestamp=entry_timestamp,
        exit_signal_timestamp=entry_timestamp,
        exit_execution_timestamp=entry_timestamp,
        entry_reference_price="100.000000",
        entry_price="100.000000",
        exit_reference_price="101.000000",
        exit_price="101.000000",
        quantity="1.000000",
        entry_notional=entry_notional,
        initial_stop_trigger="95.000000",
        initial_stop_fill="95.000000",
        target_price="102.000000",
        planned_risk_amount=planned_risk,
        initial_risk_amount="9.000000",
        effective_risk_at_entry_pct="0.009000",
        gross_pnl=gross,
        fees=str(_q(Decimal(entry_fee) + Decimal(exit_fee))),
        entry_fee=entry_fee,
        exit_fee=exit_fee,
        spread_cost=spread,
        slippage_cost=slippage,
        impact_cost=impact,
        total_cost=total_cost,
        net_pnl=net,
        realized_r=str(_q(Decimal(net) / Decimal(planned_risk))),
        holding_bars=3,
        exit_reason="target",
        cap_binding="risk",
    )


def _known_trades() -> list[Trade]:
    return [
        _make_trade(
            1,
            entry_timestamp="2021-01-05T00:00:00+00:00",
            entry_notional="1000.000000",
            planned_risk="100.000000",
            gross="100.000000",
            net="80.000000",
            entry_fee="5.000000",
            exit_fee="5.000000",
            spread="4.000000",
            slippage="4.000000",
            impact="2.000000",
            total_cost="20.000000",
        ),
        _make_trade(
            2,
            entry_timestamp="2021-04-10T00:00:00+00:00",
            entry_notional="1000.000000",
            planned_risk="50.000000",
            gross="40.000000",
            net="10.000000",
            entry_fee="10.000000",
            exit_fee="10.000000",
            spread="5.000000",
            slippage="5.000000",
            impact="0.000000",
            total_cost="30.000000",
        ),
        _make_trade(
            3,
            entry_timestamp="2021-07-10T00:00:00+00:00",
            entry_notional="2000.000000",
            planned_risk="100.000000",
            gross="-20.000000",
            net="-40.000000",
            entry_fee="2.000000",
            exit_fee="3.000000",
            spread="5.000000",
            slippage="5.000000",
            impact="5.000000",
            total_cost="20.000000",
        ),
        _make_trade(
            4,
            entry_timestamp="2021-07-11T00:00:00+00:00",
            entry_notional="1000.000000",
            planned_risk="100.000000",
            gross="30.000000",
            net="0.000000",
            entry_fee="4.000000",
            exit_fee="6.000000",
            spread="5.000000",
            slippage="5.000000",
            impact="10.000000",
            total_cost="30.000000",
        ),
    ]


def _reference_stationary(
    values: list[float], block: int, resamples: int, seed: int
) -> dict[str, float | None]:
    if not values:
        return {"mean": None, "low": None, "high": None}
    mean = sum(values) / len(values)
    n = len(values)
    if n < 2 or block < 1 or resamples < 1:
        return {"mean": mean, "low": None, "high": None}
    effective = max(1, min(block, n))
    max_length = max(effective * 3, 1)
    rng = random.Random(seed)
    means: list[float] = []
    for _ in range(resamples):
        sample: list[float] = []
        while len(sample) < n:
            start = rng.randrange(n)
            length = 1
            while length < max_length and rng.random() > 1 / effective:
                length += 1
            for offset in range(length):
                sample.append(values[(start + offset) % n])
                if len(sample) == n:
                    break
        means.append(sum(sample) / n)
    means.sort()

    def quantile(alpha: float) -> float:
        index = (len(means) - 1) * alpha
        lower = int(index)
        upper = min(lower + 1, len(means) - 1)
        weight = index - lower
        return means[lower] * (1 - weight) + means[upper] * weight

    return {"mean": mean, "low": quantile(0.025), "high": quantile(0.975)}


def _reference_cluster(
    values: list[float], clusters: list[str], resamples: int, seed: int
) -> dict[str, float | None]:
    mean = sum(values) / len(values)
    groups: dict[str, list[float]] = {}
    for value, cluster in zip(values, clusters, strict=True):
        groups.setdefault(cluster, []).append(value)
    keys = sorted(groups)
    if len(keys) < 2 or resamples < 1:
        return {"mean": mean, "low": None, "high": None}
    rng = random.Random(seed)
    means: list[float] = []
    for _ in range(resamples):
        sample: list[float] = []
        for _ in range(len(keys)):
            sample.extend(groups[keys[rng.randrange(len(keys))]])
        means.append(sum(sample) / len(sample))
    means.sort()

    def quantile(alpha: float) -> float:
        index = (len(means) - 1) * alpha
        lower = int(index)
        upper = min(lower + 1, len(means) - 1)
        weight = index - lower
        return means[lower] * (1 - weight) + means[upper] * weight

    return {"mean": mean, "low": quantile(0.025), "high": quantile(0.975)}


def test_full_regression_trade_statistics_concentration_folds_and_bootstraps() -> None:
    stats = trade_statistics(_known_trades(), FROZEN_CONFIG)
    assert stats["trade_count"] == 4
    assert stats["entry_quarter_count"] == 3
    assert stats["entry_quarters"] == ["2021-Q1", "2021-Q2", "2021-Q3"]
    assert stats["gross_expectancy_bp"] == pytest.approx((1000 + 400 - 100 + 300) / 4)
    assert stats["net_expectancy_r"] == pytest.approx((0.8 + 0.2 - 0.4 + 0.0) / 4)
    assert stats["total_gross_pnl_before_costs"] == "150.000000"
    assert stats["total_net_pnl"] == "50.000000"
    assert stats["total_fees"] == "45.000000"
    assert stats["total_cost"] == "100.000000"
    assert stats["total_gross_wins"] == "170.000000"
    assert stats["top1_gross_win_share"] == pytest.approx(100 / 170)
    assert stats["top3_gross_win_share"] == pytest.approx(1.0)
    assert stats["ex_top3_gross_win_share"] == pytest.approx(0.0)
    assert stats["ex_top3_net_pnl"] == "-40.000000"
    assert stats["win_rate"] == pytest.approx(0.5)

    folds = fold_statistics(
        [(5, Decimal("20")), (30, Decimal("10")), (60, Decimal("5")), (90, Decimal("5"))],
        total_bars=100,
        config=FROZEN_CONFIG,
    )
    assert folds["fold_boundaries"] == [0, 25, 50, 75, 100]
    assert folds["fold_net_pnl"] == ["20.000000", "10.000000", "5.000000", "5.000000"]
    assert folds["fold_net_pnl_shares"] == pytest.approx([0.5, 0.25, 0.125, 0.125])
    assert folds["stability_pass"] is True
    concentrated = fold_statistics(
        [(5, Decimal("80")), (30, Decimal("5")), (60, Decimal("-5")), (90, Decimal("0"))],
        total_bars=100,
        config=FROZEN_CONFIG,
    )
    assert concentrated["max_fold_net_pnl_share"] == pytest.approx(1.0)
    assert concentrated["stability_pass"] is False
    with pytest.raises(ValueError):
        fold_statistics([(100, Decimal("1"))], total_bars=100, config=FROZEN_CONFIG)

    values = [0.01, -0.005, 0.02, 0.0, 0.015, -0.01, 0.004, 0.012, -0.002, 0.006]
    assert stationary_block_bootstrap_ci(
        values, block_length=3, resamples=250, seed=20240101
    ) == _reference_stationary(values, 3, 250, 20240101)
    clusters = ["Q1", "Q1", "Q2", "Q2", "Q3", "Q3"]
    cluster_values = [1.0, 2.0, -0.5, 0.5, 0.2, 0.1]
    assert cluster_bootstrap_ci(
        cluster_values, clusters, resamples=250, seed=20240101
    ) == _reference_cluster(cluster_values, clusters, 250, 20240101)
    portfolio = portfolio_bootstraps(values, FROZEN_CONFIG)
    assert portfolio["primary_block_days"] == 28
    assert portfolio["sensitivity_days"] == [14, 28, 56]
    assert portfolio["by_days"]["28"] == portfolio["primary"]
    assert portfolio["primary"] == _reference_stationary(values, 28, 10000, 20240101)
    assert portfolio["by_days"]["14"] == _reference_stationary(values, 14, 10000, 20240101)
    assert portfolio["by_days"]["56"] == _reference_stationary(values, 56, 10000, 20240101)


def test_full_regression_gate_thresholds_and_decision_precedence() -> None:
    defaults: dict[str, Any] = {
        "trade_count": 60,
        "validation_trade_count": 20,
        "entry_quarter_count": 8,
        "gross_expectancy_bp": 120.0,
        "gross_expectancy_ci_low_bp": 80.0,
        "net_expectancy_r": 0.5,
        "net_expectancy_ci_low_r": 0.2,
        "net_expectancy_ci_high_r": 0.8,
        "portfolio_block_mean": 0.001,
        "portfolio_block_ci_low": 0.0002,
        "portfolio_block_ci_high": 0.002,
        "net_return_optimistic": 0.30,
        "net_return_base": 0.20,
        "net_return_conservative": 0.05,
        "max_drawdown": 0.20,
        "candidate_return": 0.20,
        "cash_return": 0.0,
        "exposure_matched_return": 0.10,
        "top1_gross_win_share": 0.20,
        "top3_gross_win_share": 0.50,
        "ex_top3_gross_win_share": 0.50,
        "ex_top3_net_pnl": "100.000000",
        "stability_pass": True,
        "non_negative_fold_count": 4,
        "max_fold_net_pnl_share": 0.30,
        "cost_monotonic": True,
        "risk_limits_ok": True,
        "accounting_and_timing_integrity_ok": True,
    }

    def gates_for(**overrides: Any) -> dict[str, dict[str, Any]]:
        metrics = GateMetrics(**{**defaults, **overrides})
        gates, _decision, _reason = build_gate_table(metrics, FROZEN_CONFIG)
        return {gate.gate_id: gate.to_dict() for gate in gates}

    all_pass = gates_for()
    assert len(all_pass) == 14
    assert all(gate["status"] == "PASS" for gate in all_pass.values())
    assert gates_for(trade_count=59)["G2"]["status"] == "INCONCLUSIVE"
    assert gates_for(validation_trade_count=19)["G2"]["status"] == "INCONCLUSIVE"
    assert gates_for(entry_quarter_count=7)["G2"]["status"] == "INCONCLUSIVE"
    for candidate in (
        {"trade_count": 39},
        {"validation_trade_count": 14},
    ):
        gate = gates_for(**candidate)["G2"]
        assert gate["status"] == "INCONCLUSIVE"
        assert "Below admissibility" in gate["explanation"]
    assert gates_for(gross_expectancy_bp=96.0)["G3"]["status"] == "PASS"
    assert gates_for(gross_expectancy_bp=95.999999)["G3"]["status"] == "FAIL"
    assert gates_for(gross_expectancy_ci_low_bp=50.000001)["G4"]["status"] == "PASS"
    assert gates_for(gross_expectancy_ci_low_bp=50.0)["G4"]["status"] == "FAIL"
    assert gates_for(net_expectancy_r=0.0)["G5"]["status"] == "FAIL"
    assert gates_for(net_expectancy_ci_low_r=0.0)["G5"]["status"] == "FAIL"
    assert gates_for(net_return_conservative=0.0)["G6"]["status"] == "FAIL"
    assert gates_for(max_drawdown=0.40)["G7"]["status"] == "PASS"
    assert gates_for(max_drawdown=0.400001)["G7"]["status"] == "FAIL"
    assert gates_for(risk_limits_ok=False)["G8"]["status"] == "FAIL"
    assert gates_for(candidate_return=0.10, exposure_matched_return=0.10)["G9"]["status"] == "FAIL"
    assert gates_for(net_expectancy_ci_low_r=-0.1)["G10"]["status"] == "INCONCLUSIVE"
    assert gates_for(top1_gross_win_share=0.50)["G11"]["status"] == "PASS"
    assert gates_for(top1_gross_win_share=0.500001)["G11"]["status"] == "FAIL"
    assert gates_for(stability_pass=False)["G12"]["status"] == "FAIL"
    assert gates_for(cost_monotonic=False)["G13"]["status"] == "FAIL"
    assert gates_for(accounting_and_timing_integrity_ok=False)["G14"]["status"] == "FAIL"

    metrics = GateMetrics(**defaults)
    _gates, decision, _reason = build_gate_table(metrics, FROZEN_CONFIG)
    assert decision == "PASS"
    _gates, decision, _reason = build_gate_table(
        GateMetrics(**{**defaults, "trade_count": 59}), FROZEN_CONFIG
    )
    assert decision == "INCONCLUSIVE"
    _gates, decision, _reason = build_gate_table(
        GateMetrics(**{**defaults, "max_drawdown": 0.50}), FROZEN_CONFIG
    )
    assert decision == "FAIL"
    _gates, decision, _reason = build_gate_table(
        GateMetrics(**{**defaults, "accounting_and_timing_integrity_ok": False}), FROZEN_CONFIG
    )
    assert decision == "FAIL"


def test_full_regression_period_isolation_and_determinism(
    target_candles: list[CandleData], target_output: dict[str, Any]
) -> None:
    assert AUTHORIZED_PERIODS == frozenset({"development", "validation"})
    assert FORBIDDEN_PERIODS == frozenset({"quarantine", "test_untouched"})
    assert assert_period_authorized("development") == SPLITS["development"]
    assert assert_period_authorized("validation") == SPLITS["validation"]
    for forbidden in ("quarantine", "test_untouched", "all", "full_history"):
        with pytest.raises(ValueError):
            assert_period_authorized(forbidden)

    assert_range_authorized(datetime(2021, 1, 1, tzinfo=UTC), datetime(2024, 1, 1, tzinfo=UTC))
    for start, end in (
        (datetime(2024, 1, 1, tzinfo=UTC), datetime(2024, 1, 2, tzinfo=UTC)),
        (datetime(2024, 6, 30, 20, tzinfo=UTC), datetime(2024, 7, 1, 4, tzinfo=UTC)),
        (datetime(2020, 12, 31, 20, tzinfo=UTC), datetime(2021, 1, 1, 4, tzinfo=UTC)),
        (datetime(2021, 1, 1), datetime(2021, 1, 2)),
        (datetime(2021, 1, 2, tzinfo=UTC), datetime(2021, 1, 1, tzinfo=UTC)),
    ):
        with pytest.raises(ValueError):
            assert_range_authorized(start, end)

    forbidden_candles = [
        candle.model_copy(
            update={
                "open_time": datetime(2024, 1, 1, tzinfo=UTC) + H4 * index,
                "close_time": datetime(2024, 1, 1, tzinfo=UTC) + H4 * (index + 1),
            }
        )
        for index, candle in enumerate(target_candles[:5])
    ]
    for label in ("synthetic", "quarantine", "test_untouched"):
        with pytest.raises(ValueError, match="forbidden"):
            assert_candles_authorized(forbidden_candles, period_label=label)
    with pytest.raises(ValueError):
        assert_candles_authorized(target_candles, period_label="validation")
    with pytest.raises(ValueError):
        assert_candles_authorized(target_candles, period_label="all")
    with pytest.raises(ValueError):
        validate_evaluation_candles(target_candles[:100], period_label="synthetic")
    malformed = [*target_candles]
    malformed[50] = malformed[50].model_copy(update={"open": Decimal("-1")})
    with pytest.raises(ValueError):
        validate_evaluation_candles(malformed, period_label="synthetic")
    gapped = target_candles[:50] + target_candles[51:]
    with pytest.raises(ValueError):
        validate_evaluation_candles(gapped, period_label="synthetic")

    first = evaluate_candles(target_candles, period_label="synthetic")
    second = evaluate_candles(target_candles, period_label="synthetic")
    assert first == second
    assert json.dumps(first, sort_keys=True) == json.dumps(target_output, sort_keys=True)
    assert first["period"]["label"] == "synthetic"
    assert first["period"]["authorized_historical_period"] is False
    assert first["period"]["test_period_touched"] is False
    assert first["period"]["quarantine_touched"] is False

    # Exact same trade engine run directly is also deterministic across cost
    # scenarios and reconciles its ledger independently.
    for name, costs in COST_SCENARIOS.items():
        run_a = run_backtest(target_candles, costs=costs, initial_equity=Decimal("1000"))
        run_b = run_backtest(target_candles, costs=costs, initial_equity=Decimal("1000"))
        assert run_a == run_b
        audit = ledger_integrity(run_a, target_candles, costs)
        assert audit["ok"] is True
        assert run_a.reconciliation_ok is True
        assert name in FROZEN_COST_SCENARIOS
    assert isinstance(RunResult, type)
