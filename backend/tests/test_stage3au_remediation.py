"""Stage 3AU remediation regression tests for the Stage 3AT audit findings.

Every fixture is deterministic synthetic 4h candle data or hand-built artifact
objects.  No historical OHLCV row is loaded or evaluated.  Expected values are
constructed from the frozen Stage 3AP/3AS contract, not from implementation
helpers under test.
"""

from __future__ import annotations

import copy
import hashlib
import inspect
import json
from dataclasses import fields, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from app.schemas.market_data import CandleData, Timeframe
from app.services.backtest.stage3as import (
    FROZEN_CONFIG,
    FROZEN_CONFIG_HASH,
    FROZEN_COST_SCENARIOS,
    FROZEN_INITIAL_EQUITY,
    FROZEN_PRIMARY_COST_SCENARIO,
    FrozenConfigurationError,
    GateMetrics,
    SampleSize,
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
)
from app.services.backtest.stage3as import config as stage3as_config
from app.services.backtest.stage3as import data as stage3as_data
from app.services.backtest.stage3as.metrics import risk_limits_ok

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


def _candles(
    start: datetime = START,
    *,
    gap_up_entry: bool = False,
) -> list[CandleData]:
    """Synthetic fixture: one pullback/stabilization signal at bar 241."""
    result: list[CandleData] = []

    def add(open_: object, high: object, low: object, close: object) -> None:
        index = len(result)
        open_time = start + H4 * index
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
    if gap_up_entry:
        # Entry gaps above the frozen minimum-target threshold: rejected order.
        add(137, Decimal("137.5"), Decimal("136.5"), Decimal("137"))
        for index in range(10):
            close = Decimal("137") - Decimal(index + 1) * Decimal("0.8")
            add(close - Decimal("0.2"), close + Decimal("0.3"), close - Decimal("0.4"), close)
    else:
        close = Decimal("131.2") + Decimal("0.8")
        add(close - Decimal("0.2"), close + Decimal("0.3"), close - Decimal("0.4"), close)
        for _ in range(10):
            close = close + Decimal("0.8")
            add(
                close - Decimal("0.2"),
                close + Decimal("0.3"),
                close - Decimal("0.4"),
                close,
            )
    return result


@pytest.fixture(scope="module")
def target_candles() -> list[CandleData]:
    return _candles()


@pytest.fixture(scope="module")
def target_output(target_candles: list[CandleData]) -> dict[str, Any]:
    return evaluate_candles(target_candles, period_label="synthetic")


@pytest.fixture(scope="module")
def skipped_output() -> dict[str, Any]:
    return evaluate_candles(_candles(gap_up_entry=True), period_label="synthetic")


def _gate_map(artifact: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {gate["gate_id"]: gate for gate in artifact["gates"]}


# ---------------------------------------------------------------------------
# Finding A — frozen evaluation configuration is enforced.
# ---------------------------------------------------------------------------


def test_finding_a_modified_initial_equity_is_rejected(
    target_candles: list[CandleData],
) -> None:
    for modified in (Decimal("1000000"), Decimal("1"), Decimal("1000.000001")):
        config = replace(FROZEN_CONFIG, initial_equity=modified)
        assert config.config_hash() != FROZEN_CONFIG_HASH
        with pytest.raises(FrozenConfigurationError, match="initial_equity"):
            config.validate()
        with pytest.raises(FrozenConfigurationError):
            evaluate_candles(target_candles, period_label="synthetic", config=config)


def test_finding_a_modified_default_cost_scenario_is_rejected(
    target_candles: list[CandleData],
) -> None:
    for scenario in ("optimistic", "conservative", "unknown"):
        config = replace(FROZEN_CONFIG, default_cost_scenario=scenario)
        assert config.config_hash() != FROZEN_CONFIG_HASH
        with pytest.raises(FrozenConfigurationError):
            config.validate()
        with pytest.raises(FrozenConfigurationError):
            evaluate_candles(target_candles, period_label="synthetic", config=config)


def test_finding_a_other_frozen_configuration_fields_are_rejected() -> None:
    changes: list[dict[str, Any]] = [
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
    ]
    for change in changes:
        config = replace(FROZEN_CONFIG, **change)
        with pytest.raises(FrozenConfigurationError):
            config.validate()


def test_finding_a_nested_configuration_mutation_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
    target_candles: list[CandleData],
) -> None:
    # Cost scenario table is a nested module-level object referenced by the
    # canonical configuration identity.
    monkeypatch.setitem(stage3as_config.FROZEN_COST_SCENARIOS["base"], "round_trip_bp", "10")
    with pytest.raises(FrozenConfigurationError):
        FROZEN_CONFIG.validate()
    with pytest.raises(FrozenConfigurationError):
        evaluate_candles(target_candles, period_label="synthetic")
    monkeypatch.undo()

    # Nested split boundary mutation is likewise rejected through identity.
    monkeypatch.setitem(
        stage3as_config.SPLITS,
        "development",
        (datetime(2021, 1, 1, 4, tzinfo=UTC), datetime(2023, 1, 1, tzinfo=UTC)),
    )
    with pytest.raises(FrozenConfigurationError):
        FROZEN_CONFIG.validate()

    # The unmodified frozen identity remains valid.
    monkeypatch.undo()
    assert FROZEN_CONFIG.validate() is None


def test_finding_a_configuration_identity_hash_is_frozen_and_validated(
    target_candles: list[CandleData],
) -> None:
    assert FROZEN_CONFIG_HASH == (
        "7da3ab21ddb0454fd601d7af19b987db640fc0746cf33c8e38f7ac732b465510"
    )
    assert FROZEN_CONFIG.config_hash() == FROZEN_CONFIG_HASH
    assert replace(FROZEN_CONFIG, default_cost_scenario="optimistic").config_hash() != (
        FROZEN_CONFIG_HASH
    )
    # Public gate construction validates the configuration identity as well.
    empty_metrics = GateMetrics(**{field.name: None for field in fields(GateMetrics)})
    modified = replace(FROZEN_CONFIG, sample_pass_min_total=1)
    with pytest.raises(FrozenConfigurationError):
        build_gate_table(empty_metrics, modified)
    gates, decision, _reason = build_gate_table(empty_metrics, FROZEN_CONFIG)
    assert len(gates) == 14
    assert decision == "INCONCLUSIVE"
    assert target_candles


def test_finding_a_lower_level_public_helpers_validate_config() -> None:
    modified = replace(FROZEN_CONFIG, max_fold_net_pnl_share=Decimal("0.99"))
    with pytest.raises(FrozenConfigurationError):
        trade_statistics([], modified)
    with pytest.raises(FrozenConfigurationError):
        portfolio_bootstraps([], modified)
    with pytest.raises(FrozenConfigurationError):
        fold_statistics([], total_bars=10, config=modified)
    with pytest.raises(FrozenConfigurationError):
        risk_limits_ok([], modified)


def test_finding_a_invalid_configuration_rejected_before_row_or_loader_access(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    modified = replace(FROZEN_CONFIG, initial_equity=Decimal("1000000"))

    def fail_access(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("invalid configuration must be rejected before data access")

    monkeypatch.setattr(stage3as_data, "resolve_repo_path", fail_access)
    monkeypatch.setattr(stage3as_data, "file_sha256", fail_access)
    monkeypatch.setattr(stage3as_data, "_iter_dataset_rows", fail_access)
    monkeypatch.setattr(
        "app.services.backtest.stage3as.harness.load_authorized_candles", fail_access
    )
    with pytest.raises(FrozenConfigurationError):
        load_authorized_candles(period="development", dataset_path="dataset.json", config=modified)
    with pytest.raises(FrozenConfigurationError):
        run_authorized_evaluation(period="development", config=modified)
    with pytest.raises(FrozenConfigurationError):
        run_authorized_development_and_validation(config=modified)
    with pytest.raises(FrozenConfigurationError):
        combine_period_results({}, {}, config=modified)
    with pytest.raises(FrozenConfigurationError):
        reproducibility_manifest(modified)


def test_finding_a_frozen_configuration_values_and_primary_scenario(
    target_output: dict[str, Any],
) -> None:
    assert FROZEN_CONFIG.initial_equity == Decimal("1000")
    assert FROZEN_CONFIG.initial_equity == FROZEN_INITIAL_EQUITY
    assert FROZEN_CONFIG.default_cost_scenario == "base"
    assert FROZEN_CONFIG.default_cost_scenario == FROZEN_PRIMARY_COST_SCENARIO
    assert FROZEN_CONFIG.sample_pass_min_total == 60
    assert FROZEN_CONFIG.sample_pass_min_validation == 20
    assert FROZEN_CONFIG.sample_pass_min_entry_quarters == 8
    assert FROZEN_CONFIG.validate() is None
    assert target_output["cost_scenario"] == "base"
    assert Decimal(str(target_output["config"]["initial_equity"])) == Decimal("1000")
    assert set(target_output["statistics"]["scenario_summaries"]) == {
        "optimistic",
        "base",
        "conservative",
    }
    assert set(FROZEN_COST_SCENARIOS) == {"optimistic", "base", "conservative"}
    assert FROZEN_COST_SCENARIOS["base"]["round_trip_bp"] == "50"


# ---------------------------------------------------------------------------
# Finding B — sample-size counts derive solely from actual trade artifacts.
# ---------------------------------------------------------------------------


def test_finding_b_public_api_exposes_no_sample_size_override(
    target_candles: list[CandleData],
) -> None:
    for func in (
        evaluate_candles,
        combine_period_results,
        run_authorized_evaluation,
        run_authorized_development_and_validation,
    ):
        assert "sample_size" not in inspect.signature(func).parameters
    with pytest.raises(TypeError):
        evaluate_candles(
            target_candles,
            period_label="synthetic",
            sample_size=SampleSize(total_trades=60, validation_trades=20, entry_quarters=8),
        )  # type: ignore[call-arg]


def test_finding_b_one_trade_cannot_pass_g2_or_overall_decision(
    target_output: dict[str, Any],
) -> None:
    assert target_output["candidate"]["trade_count"] == 1
    gates = _gate_map(target_output)
    assert gates["G2"]["status"] == "INCONCLUSIVE"
    assert gates["G2"]["observed_value"] == {
        "total_dev_val_trades": 1,
        "validation_trades": 1,
        "entry_quarters": 1,
    }
    assert target_output["decision"] == "INCONCLUSIVE"
    assert target_output["decision"] != "PASS"


def _trade_template(template: dict[str, Any]) -> dict[str, Any]:
    return copy.deepcopy(template["candidate"]["trades"][0])


def _quarter_starts(year: int, quarters: list[int]) -> list[datetime]:
    return [datetime(year, (quarter - 1) * 3 + 1, 1, tzinfo=UTC) for quarter in quarters]


def _make_artifact(
    template: dict[str, Any],
    *,
    label: str,
    start: datetime,
    end_exclusive: datetime,
    bars_processed: int,
    trade_id_start: int,
    quarters: list[datetime],
    trade_count: int,
) -> dict[str, Any]:
    """Build a structurally valid source artifact with exact synthetic trades."""
    artifact = copy.deepcopy(template)
    artifact["period"].update(
        {
            "label": label,
            "start": start.isoformat(),
            "end_exclusive": end_exclusive.isoformat(),
            "bars_processed": bars_processed,
            "authorized_historical_period": label in {"development", "validation"},
        }
    )
    base_row = _trade_template(template)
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
                "gross_pnl": "0.000000",
                "net_pnl": "0.000000",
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
    artifact["candidate"]["trades"] = rows
    artifact["candidate"]["events"] = [event for _, _, event in events]
    artifact["candidate"]["trade_count"] = len(rows)
    artifact["candidate"]["initial_equity"] = "1000.000000"
    artifact["candidate"]["final_equity"] = "1000.000000"
    artifact["statistics"]["trade"]["trade_count"] = len(rows)
    artifact["decision"] = "INCONCLUSIVE"
    return artifact


def _combined_pair(
    template: dict[str, Any],
    *,
    dev_trades: int,
    val_trades: int,
    dev_quarters: list[datetime],
    val_quarters: list[datetime],
) -> tuple[dict[str, Any], dict[str, Any]]:
    dev = _make_artifact(
        template,
        label="development",
        start=datetime(2021, 1, 1, tzinfo=UTC),
        end_exclusive=datetime(2023, 1, 1, tzinfo=UTC),
        bars_processed=4380,
        trade_id_start=1,
        quarters=dev_quarters,
        trade_count=dev_trades,
    )
    val = _make_artifact(
        template,
        label="validation",
        start=datetime(2023, 1, 1, tzinfo=UTC),
        end_exclusive=datetime(2024, 1, 1, tzinfo=UTC),
        bars_processed=2190,
        trade_id_start=dev_trades + 1,
        quarters=val_quarters,
        trade_count=val_trades,
    )
    return dev, val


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
def test_finding_b_combined_g2_uses_actual_artifact_trades_only(
    target_output: dict[str, Any],
    dev_trades: int,
    val_trades: int,
    dev_quarters: list[datetime],
    val_quarters: list[datetime],
    expected_g2: str,
) -> None:
    dev, val = _combined_pair(
        target_output,
        dev_trades=dev_trades,
        val_trades=val_trades,
        dev_quarters=dev_quarters,
        val_quarters=val_quarters,
    )
    combined = combine_period_results(dev, val)
    observed = combined["gate_metrics"]
    # Independent expectation: counts come from the rows we supplied.
    assert observed["trade_count"] == dev_trades + val_trades
    assert observed["validation_trade_count"] == val_trades
    expected_quarters = {
        quarter
        for quarter in (
            [dev_quarters[i % len(dev_quarters)] for i in range(dev_trades)]
            + [val_quarters[i % len(val_quarters)] for i in range(val_trades)]
        )
    }
    assert observed["entry_quarter_count"] == len(expected_quarters)
    gates = _gate_map(combined)
    assert gates["G2"]["status"] == expected_g2
    if expected_g2 != "PASS":
        assert combined["decision"] == "INCONCLUSIVE"


def test_finding_b_fake_summary_and_report_counts_are_ignored_or_rejected(
    target_output: dict[str, Any],
) -> None:
    dev, val = _combined_pair(
        target_output,
        dev_trades=20,
        val_trades=10,
        dev_quarters=[QA, QB],
        val_quarters=[VA],
    )
    assert dev["candidate"]["trade_count"] == 20
    assert val["candidate"]["trade_count"] == 10

    # Contradictory serialized candidate trade_count is rejected.
    broken = copy.deepcopy(dev)
    broken["candidate"]["trade_count"] = 60
    with pytest.raises(ValueError, match="trade_count"):
        combine_period_results(broken, val)

    # Contradictory serialized statistics count is rejected.
    broken_stats = copy.deepcopy(dev)
    broken_stats["statistics"]["trade"]["trade_count"] = 60
    with pytest.raises(ValueError, match="statistics trade_count"):
        combine_period_results(broken_stats, val)

    # Fake quarter metadata and fake gate_metrics cannot change derived gates.
    faked = copy.deepcopy(dev)
    faked["statistics"]["trade"]["entry_quarter_count"] = 8
    faked["statistics"]["trade"]["entry_quarters"] = ["fake-Q"] * 8
    faked["gate_metrics"].update(
        {
            "trade_count": 60,
            "validation_trade_count": 20,
            "entry_quarter_count": 8,
        }
    )
    faked["gates"][1]["status"] = "PASS"
    combined = combine_period_results(faked, val)
    metrics = combined["gate_metrics"]
    assert metrics["trade_count"] == 30
    assert metrics["validation_trade_count"] == 10
    assert metrics["entry_quarter_count"] == 3
    assert _gate_map(combined)["G2"]["status"] == "INCONCLUSIVE"


def test_finding_b_duplicate_trades_cannot_inflate_counts(
    target_output: dict[str, Any],
) -> None:
    dev, val = _combined_pair(
        target_output,
        dev_trades=20,
        val_trades=10,
        dev_quarters=[QA, QB],
        val_quarters=[VA],
    )
    duplicated = copy.deepcopy(dev)
    duplicated["candidate"]["trades"].append(copy.deepcopy(duplicated["candidate"]["trades"][0]))
    duplicated["candidate"]["trade_count"] = 21
    duplicated["statistics"]["trade"]["trade_count"] = 21
    with pytest.raises(ValueError, match="duplicate"):
        combine_period_results(duplicated, val)

    # New trade_id but identical economic/timestamp signature is still a duplicate.
    signature_duplicate = copy.deepcopy(duplicated)
    signature_duplicate["candidate"]["trades"][-1]["trade_id"] = 999
    with pytest.raises(ValueError, match="duplicates"):
        combine_period_results(signature_duplicate, val)


def test_finding_b_incomplete_and_inconsistent_trade_artifacts_cannot_pass(
    target_output: dict[str, Any],
) -> None:
    dev, val = _combined_pair(
        target_output,
        dev_trades=20,
        val_trades=10,
        dev_quarters=[QA, QB],
        val_quarters=[VA],
    )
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


def test_finding_b_quarter_count_is_derived_from_entry_timestamps(
    target_output: dict[str, Any],
) -> None:
    dev, val = _combined_pair(
        target_output,
        dev_trades=20,
        val_trades=10,
        dev_quarters=[QA, QB],
        val_quarters=[VA, VB, VC, VD],
    )
    combined = combine_period_results(dev, val)
    assert combined["gate_metrics"]["entry_quarter_count"] == 6
    first_entry = dev["candidate"]["trades"][0]["entry_execution_timestamp"]
    assert datetime.fromisoformat(first_entry).tzinfo is not None
    # Metadata claims are irrelevant to the derived count.
    dev["statistics"]["trade"]["entry_quarter_count"] = 99
    combined_again = combine_period_results(dev, val)
    assert combined_again["gate_metrics"]["entry_quarter_count"] == 6


def test_finding_b_rejected_orders_and_empty_artifacts_never_count_as_trades(
    skipped_output: dict[str, Any],
    target_output: dict[str, Any],
) -> None:
    assert skipped_output["candidate"]["trade_count"] == 0
    events = skipped_output["candidate"]["events"]
    assert any(event.get("event") == "entry_skipped" for event in events)
    assert _gate_map(skipped_output)["G2"]["status"] == "INCONCLUSIVE"
    assert skipped_output["decision"] == "INCONCLUSIVE"

    # An empty development/validation pair is likewise INCONCLUSIVE.
    dev, val = _combined_pair(
        target_output,
        dev_trades=0,
        val_trades=0,
        dev_quarters=[QA],
        val_quarters=[VA],
    )
    combined = combine_period_results(dev, val)
    assert combined["candidate"]["trade_count"] == 0
    assert combined["gate_metrics"]["trade_count"] == 0
    assert _gate_map(combined)["G2"]["status"] == "INCONCLUSIVE"
    assert combined["decision"] == "INCONCLUSIVE"


# ---------------------------------------------------------------------------
# Finding C — forbidden-period OHLCV values are never parsed or validated.
# ---------------------------------------------------------------------------

FORBIDDEN_MARKERS = (
    "FORBIDDEN_OPEN_SENTINEL",
    "FORBIDDEN_HIGH_SENTINEL",
    "FORBIDDEN_NESTED_SENTINEL",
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
        open_="FORBIDDEN_OPEN_SENTINEL",
        high={"payload": ["FORBIDDEN_NESTED_SENTINEL"]} if nested else "FORBIDDEN_HIGH_SENTINEL",
        low="FORBIDDEN_LOW_SENTINEL",
        close="FORBIDDEN_CLOSE_SENTINEL",
        volume={"nested": ["FORBIDDEN_NESTED_SENTINEL"]} if nested else "10",
    )


class _JsonLoadsSpy:
    def __init__(self, original: Any) -> None:
        self.original = original
        self.arguments: list[str] = []

    def __call__(self, text: str, *args: Any, **kwargs: Any) -> Any:
        self.arguments.append(text)
        return self.original(text, *args, **kwargs)


def _write_dataset(tmp_path: Path, raw: str) -> Path:
    path = tmp_path / "dataset.json"
    path.write_text(raw)
    return path


def test_finding_c_scanner_never_parses_forbidden_ohlcv_values(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    start = datetime(2021, 1, 1, tzinfo=UTC)
    end_exclusive = start + 2 * H4
    rows = [
        _forbidden_row(start - H4, nested=True),
        _dataset_row(start, open_="200", high="201", low="199", close="200.5"),
        _dataset_row(start + H4, open_="202", high="203", low="201", close="202.5"),
        _forbidden_row(end_exclusive),
        _forbidden_row(end_exclusive + H4, nested=True),
    ]
    path = _write_dataset(tmp_path, json.dumps(rows))
    spy = _JsonLoadsSpy(json.loads)
    monkeypatch.setattr(stage3as_data.json, "loads", spy)

    observed = list(stage3as_data._iter_dataset_rows(path, start, end_exclusive))
    assert len(observed) == 5
    for index, (row_index, open_time, row) in enumerate(observed):
        assert row_index == index
        if start <= open_time < end_exclusive:
            assert row is not None
            assert row["open_time"].replace("Z", "+00:00") == open_time.isoformat()
        else:
            assert row is None
    assert [open_time for _i, open_time, _row in observed] == [
        start - H4,
        start,
        start + H4,
        end_exclusive,
        end_exclusive + H4,
    ]
    assert observed[1][2]["open"] == "200"
    assert observed[2][2]["close"] == "202.5"
    assert all(marker not in text for text in spy.arguments for marker in FORBIDDEN_MARKERS)


def test_finding_c_scanner_skips_malformed_forbidden_ohlcv_payload(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    start = datetime(2021, 1, 1, tzinfo=UTC)
    rows = [
        _dataset_row(start - H4, volume="BARE_TOKEN_PLACEHOLDER"),
        _dataset_row(start, open_="200", high="201", low="199", close="200.5"),
    ]
    raw = json.dumps(rows).replace('"BARE_TOKEN_PLACEHOLDER"', "1.2.3")
    path = _write_dataset(tmp_path, raw)
    spy = _JsonLoadsSpy(json.loads)
    monkeypatch.setattr(stage3as_data.json, "loads", spy)

    observed = list(stage3as_data._iter_dataset_rows(path, start, start + H4))
    assert observed[0][2] is None
    assert observed[1][2] is not None
    assert observed[1][2]["close"] == "200.5"
    assert all("1.2.3" not in text for text in spy.arguments)
    assert all(marker not in text for text in spy.arguments for marker in FORBIDDEN_MARKERS)


def test_finding_c_loader_boundary_and_mixed_period_safety(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    target_candles: list[CandleData],
) -> None:
    start = datetime(2021, 1, 1, tzinfo=UTC)
    end_exclusive = start + 2 * H4
    rows = [
        _forbidden_row(start - H4, nested=True),
        _dataset_row(start, open_="200", high="201", low="199", close="200.5"),
        _dataset_row(start + H4, open_="202", high="203", low="201", close="202.5"),
        _forbidden_row(end_exclusive),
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
    spy = _JsonLoadsSpy(json.loads)
    monkeypatch.setattr(stage3as_data.json, "loads", spy)

    candles = load_authorized_candles(period="development", dataset_path="dataset.json")
    assert len(candles) == 2
    assert [candle.open_time for candle in candles] == [start, start + H4]
    assert [str(candle.open) for candle in candles] == ["200", "202"]
    assert [str(candle.close) for candle in candles] == ["200.5", "202.5"]
    assert validated == [candles]
    assert all(marker not in text for text in spy.arguments for marker in FORBIDDEN_MARKERS)
    assert target_candles  # fixture remains synthetic-only


def test_finding_c_loader_skips_forbidden_malformed_payload(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    start = datetime(2021, 1, 1, tzinfo=UTC)
    end_exclusive = start + H4
    rows = [
        _dataset_row(start - H4, volume="BARE_TOKEN_PLACEHOLDER"),
        _dataset_row(start, open_="200", high="201", low="199", close="200.5"),
    ]
    raw = json.dumps(rows).replace('"BARE_TOKEN_PLACEHOLDER"', "1.2.3")
    path = _write_dataset(tmp_path, raw)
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
    monkeypatch.setattr(stage3as_data, "EXPECTED_PERIOD_BARS", {"development": 1, "validation": 1})
    monkeypatch.setattr(stage3as_data, "validate_evaluation_candles", lambda *a, **k: None)
    spy = _JsonLoadsSpy(json.loads)
    monkeypatch.setattr(stage3as_data.json, "loads", spy)
    candles = load_authorized_candles(period="development", dataset_path="dataset.json")
    assert len(candles) == 1
    assert str(candles[0].open) == "200"
    assert all("1.2.3" not in text for text in spy.arguments)


def test_finding_c_authorized_malformed_ohlcv_fails_validation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    start = datetime(2021, 1, 1, tzinfo=UTC)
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


def test_finding_c_malformed_timestamps_fail_safely(tmp_path: Path) -> None:
    start = datetime(2021, 1, 1, tzinfo=UTC)
    row = _dataset_row(start)
    row["open_time"] = "not-a-timestamp"
    path = _write_dataset(tmp_path, json.dumps([row]))
    with pytest.raises(ValueError):
        list(stage3as_data._iter_dataset_rows(path, start, start + H4))

    missing = _dataset_row(start)
    del missing["open_time"]
    path = _write_dataset(tmp_path, json.dumps([missing]))
    with pytest.raises(ValueError, match="missing open_time"):
        list(stage3as_data._iter_dataset_rows(path, start, start + H4))


def test_finding_c_scanner_boundary_classification(tmp_path: Path) -> None:
    start = datetime(2021, 1, 1, tzinfo=UTC)
    end_exclusive = start + 2 * H4
    rows = [
        _dataset_row(start - H4),
        _dataset_row(start),
        _dataset_row(end_exclusive - H4),
        _dataset_row(end_exclusive),
        _dataset_row(end_exclusive + H4),
    ]
    path = _write_dataset(tmp_path, json.dumps(rows))
    observed = list(stage3as_data._iter_dataset_rows(path, start, end_exclusive))
    selected = [open_time for _i, open_time, row in observed if row is not None]
    assert selected == [start, end_exclusive - H4]
    assert observed[0][2] is None
    assert observed[3][2] is None
    assert observed[4][2] is None
