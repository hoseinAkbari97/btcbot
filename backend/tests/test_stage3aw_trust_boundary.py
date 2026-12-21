"""Stage 3AW independent adversarial trust-boundary regression tests.

All fixtures are deterministic synthetic 4h candles or synthetic serialized
artifacts.  No historical OHLCV row is loaded, parsed, or evaluated.  Expected
values and mutations are constructed from the frozen Stage 3AP/3AS contract.
"""

from __future__ import annotations

import copy
from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

import pytest

from app.schemas.market_data import CandleData, Timeframe
from app.services.backtest.stage3as import (
    AUTHORIZED_PERIODS,
    FROZEN_CONFIG,
    FROZEN_CONFIG_HASH,
    SPLITS,
    EvaluationConfig,
    FrozenConfigurationError,
    GateMetrics,
    build_gate_table,
    combine_period_results,
    evaluate_candles,
    fold_statistics,
    portfolio_bootstraps,
    trade_statistics,
)
from app.services.backtest.stage3as.config import validate_config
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


def _make_source_artifact(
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
    artifact = copy.deepcopy(template)
    artifact["period"].update(
        {
            "label": label,
            "start": start.isoformat(),
            "end_exclusive": end_exclusive.isoformat(),
            "bars_processed": bars,
            "authorized_historical_period": label in AUTHORIZED_PERIODS,
            "test_period_touched": False,
            "quarantine_touched": False,
        }
    )
    base_row = copy.deepcopy(template["candidate"]["trades"][0])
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
    artifact["candidate"].update(
        {
            "trades": rows,
            "events": [event for _, _, event in events],
            "trade_count": len(rows),
            "initial_equity": "1000.000000",
            "final_equity": "1000.000000",
        }
    )
    artifact["statistics"]["trade"]["trade_count"] = len(rows)
    artifact["decision"] = "INCONCLUSIVE"
    return artifact


def _valid_pair(template: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    dev = _make_source_artifact(
        template,
        label="development",
        trade_count=1,
        quarters=[QA],
        trade_id_start=1,
    )
    val = _make_source_artifact(
        template,
        label="validation",
        trade_count=1,
        quarters=[VA],
        trade_id_start=2,
    )
    return dev, val


# ---------------------------------------------------------------------------
# A1 — exact-type configuration validation, no overridable dispatch.
# ---------------------------------------------------------------------------


def test_forged_config_subclass_overrides_are_never_invoked(template: dict[str, Any]) -> None:
    calls: list[str] = []

    class ForgedConfig(EvaluationConfig):
        def validate(self) -> None:
            calls.append("validate")

        def canonical_dict(self) -> dict[str, Any]:
            calls.append("canonical_dict")
            return FROZEN_CONFIG.canonical_dict()

        def canonical_json(self) -> str:
            calls.append("canonical_json")
            return FROZEN_CONFIG.canonical_json()

        def config_hash(self) -> str:
            calls.append("config_hash")
            return FROZEN_CONFIG_HASH

    forged = ForgedConfig()
    empty_metrics = GateMetrics(**{name: None for name in GateMetrics.__dataclass_fields__})
    checks = [
        lambda: validate_config(forged),
        lambda: evaluate_candles(_synthetic_candles(), period_label="synthetic", config=forged),
        lambda: combine_period_results({}, {}, config=forged),
        lambda: build_gate_table(empty_metrics, forged),
        lambda: trade_statistics([], forged),
        lambda: portfolio_bootstraps([], forged),
        lambda: fold_statistics([], total_bars=10, config=forged),
        lambda: risk_limits_ok([], forged),
    ]
    for check in checks:
        with pytest.raises(FrozenConfigurationError):
            check()
    assert calls == []


def test_exact_config_with_noncanonical_nested_values_rejected() -> None:
    forged = EvaluationConfig(initial_equity=Decimal("1000.000000"))
    # Numerically equal but not the exact frozen Decimal scale/identity.
    with pytest.raises(FrozenConfigurationError):
        validate_config(forged)
    mutated = replace(FROZEN_CONFIG, initial_equity=Decimal("1000.0"))
    with pytest.raises(FrozenConfigurationError):
        validate_config(mutated)


# ---------------------------------------------------------------------------
# A2 — complete embedded artifact configuration validation.
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "mutator",
    [
        lambda a: a["config"].__setitem__("initial_equity", "1000000.000000"),
        lambda a: a["config"].__setitem__("workers", 99),
        lambda a: a["config"].__setitem__("bootstrap_seed", 1),
        lambda a: a["config"].__setitem__("sample_pass_min_total", 1),
        lambda a: a["config"].__setitem__("historical_evaluation_enabled", True),
        lambda a: a["config"]["cost_scenarios_bp_per_side"]["base"].__setitem__(
            "round_trip_bp", "10"
        ),
        lambda a: a["config"]["splits"]["quarantine"].__setitem__("authorized", True),
        lambda a: a["config"].pop("gross_edge_floor_bp"),
        lambda a: a["config"].__setitem__("unexpected_field", "1"),
        lambda a: a.__setitem__("cost_scenarios_bp_per_side", {"base": {}}),
    ],
)
def test_artifact_embedded_config_tampering_rejected_despite_copied_hash(
    template: dict[str, Any], mutator: Any
) -> None:
    dev, val = _valid_pair(template)
    mutator(dev)
    assert dev["config_hash"] == FROZEN_CONFIG_HASH
    with pytest.raises((ValueError, FrozenConfigurationError)):
        combine_period_results(dev, val)


def test_both_artifacts_are_fully_validated_before_deriving_results(
    template: dict[str, Any],
) -> None:
    dev, val = _valid_pair(template)
    val["config"]["max_drawdown"] = "0.99"
    with pytest.raises((ValueError, FrozenConfigurationError)):
        combine_period_results(dev, val)
    # A tampered validation artifact must fail even when development is valid
    # and placed first; no partial result is returned.
    assert val["config_hash"] == FROZEN_CONFIG_HASH


# ---------------------------------------------------------------------------
# B1 — canonical semantic trade identity.
# ---------------------------------------------------------------------------


def test_decimal_and_timestamp_formatting_duplicate_is_rejected(
    template: dict[str, Any],
) -> None:
    dev, val = _valid_pair(template)
    duplicate = copy.deepcopy(dev["candidate"]["trades"][0])
    duplicate["trade_id"] = 999
    duplicate["quantity"] = "3.78907900e0"
    duplicate["signal_timestamp"] = duplicate["signal_timestamp"].replace("+00:00", "Z")
    duplicate["entry_execution_timestamp"] = duplicate["entry_execution_timestamp"].replace(
        "+00:00", "Z"
    )
    dev["candidate"]["trades"].append(duplicate)
    dev["candidate"]["trade_count"] = 2
    dev["statistics"]["trade"]["trade_count"] = 2
    with pytest.raises(ValueError, match="duplicate"):
        combine_period_results(dev, val)


def test_same_execution_identity_with_conflicting_economics_is_rejected(
    template: dict[str, Any],
) -> None:
    dev, val = _valid_pair(template)
    conflicting = copy.deepcopy(dev["candidate"]["trades"][0])
    conflicting["trade_id"] = 999
    conflicting["exit_price"] = "138.500000"
    dev["candidate"]["trades"].append(conflicting)
    dev["candidate"]["trade_count"] = 2
    dev["statistics"]["trade"]["trade_count"] = 2
    with pytest.raises(ValueError, match="conflict"):
        combine_period_results(dev, val)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("quantity", 3.7),
        ("quantity", "NaN"),
        ("quantity", "Infinity"),
        ("exit_reason", "winner"),
        ("cap_binding", "risk+unknown"),
    ],
)
def test_noncanonical_or_float_trade_fields_rejected(
    template: dict[str, Any], field: str, value: object
) -> None:
    dev, val = _valid_pair(template)
    dev["candidate"]["trades"][0][field] = value
    with pytest.raises(ValueError):
        combine_period_results(dev, val)


def test_canonical_utc_offset_timestamp_is_normalized_and_accepted(
    template: dict[str, Any],
) -> None:
    dev, val = _valid_pair(template)
    offset = timezone(timedelta(hours=2))
    for trade in dev["candidate"]["trades"]:
        for field in (
            "signal_timestamp",
            "entry_execution_timestamp",
            "exit_signal_timestamp",
            "exit_execution_timestamp",
        ):
            trade[field] = datetime.fromisoformat(trade[field]).astimezone(offset).isoformat()
    combined = combine_period_results(dev, val)
    assert combined["candidate"]["trade_count"] == 2


# ---------------------------------------------------------------------------
# B2 — frozen-boundary period membership from canonical entry timestamps.
# ---------------------------------------------------------------------------


def test_trade_at_end_boundary_outside_source_period_rejected(
    template: dict[str, Any],
) -> None:
    dev, val = _valid_pair(template)
    trade = dev["candidate"]["trades"][0]
    trade["entry_execution_timestamp"] = dev["period"]["end_exclusive"]
    trade["signal_timestamp"] = dev["period"]["end_exclusive"]
    trade["exit_execution_timestamp"] = dev["period"]["end_exclusive"]
    trade["exit_signal_timestamp"] = dev["period"]["end_exclusive"]
    with pytest.raises(ValueError, match="outside its source period"):
        combine_period_results(dev, val)


def test_forbidden_period_label_cannot_masquerade_as_development(
    template: dict[str, Any],
) -> None:
    dev, val = _valid_pair(template)
    dev["period"].update(
        {
            "label": "quarantine",
            "start": SPLITS["quarantine"][0].isoformat(),
            "end_exclusive": SPLITS["quarantine"][1].isoformat(),
            "bars_processed": 1092,
            "authorized_historical_period": True,
        }
    )
    with pytest.raises(ValueError):
        combine_period_results(dev, val)


def test_validation_trade_in_development_window_rejected(template: dict[str, Any]) -> None:
    dev, val = _valid_pair(template)
    trade = val["candidate"]["trades"][0]
    # Move a validation trade into an earlier frozen development timestamp.
    early = datetime(2022, 6, 1, tzinfo=UTC)
    late = early + H4
    trade["signal_timestamp"] = early.isoformat()
    trade["entry_execution_timestamp"] = early.isoformat()
    trade["exit_signal_timestamp"] = late.isoformat()
    trade["exit_execution_timestamp"] = late.isoformat()
    with pytest.raises(ValueError):
        combine_period_results(dev, val)


# ---------------------------------------------------------------------------
# B3 — execution event lifecycle reconciliation.
# ---------------------------------------------------------------------------


def _event_index(artifact: dict[str, Any], event_type: str) -> int:
    return next(
        index
        for index, event in enumerate(artifact["candidate"]["events"])
        if event["event"] == event_type
    )


@pytest.mark.parametrize(
    "mutation",
    [
        "skipped_contradiction",
        "missing_entry_filled",
        "missing_exit_filled",
        "duplicate_entry_filled",
        "duplicate_exit_filled",
        "quantity_mismatch",
        "price_mismatch",
        "net_pnl_mismatch",
        "reversed_order",
    ],
)
def test_execution_event_lifecycle_violations_rejected(
    template: dict[str, Any], mutation: str
) -> None:
    dev, val = _valid_pair(template)
    events = dev["candidate"]["events"]
    trade = dev["candidate"]["trades"][0]
    if mutation == "skipped_contradiction":
        dev["candidate"]["events"] = [
            events[0],
            {
                "event": "entry_skipped",
                "bar": trade["entry_bar_index"],
                "reason": "minimum_target_gross_move",
                "target": trade["target_price"],
                "entry": trade["entry_price"],
            },
        ]
    elif mutation == "missing_entry_filled":
        del events[_event_index(dev, "entry_filled")]
    elif mutation == "missing_exit_filled":
        del events[_event_index(dev, "exit_filled")]
    elif mutation == "duplicate_entry_filled":
        index = _event_index(dev, "entry_filled")
        events.insert(index + 1, copy.deepcopy(events[index]))
    elif mutation == "duplicate_exit_filled":
        events.append(copy.deepcopy(events[-1]))
    elif mutation == "quantity_mismatch":
        events[_event_index(dev, "entry_filled")]["quantity"] = "4.000000"
    elif mutation == "price_mismatch":
        events[_event_index(dev, "exit_filled")]["fill"] = "139.000000"
    elif mutation == "net_pnl_mismatch":
        events[_event_index(dev, "exit_filled")]["net_pnl"] = "1.000000"
    else:
        events.reverse()
    with pytest.raises(ValueError):
        combine_period_results(dev, val)


def test_reused_entry_fill_cannot_support_two_completed_trades(
    template: dict[str, Any],
) -> None:
    dev, val = _valid_pair(template)
    first = dev["candidate"]["trades"][0]
    second = copy.deepcopy(first)
    second["trade_id"] = 2
    extra_exit = second["exit_bar_index"] + 3
    second["exit_bar_index"] = extra_exit
    second["holding_bars"] = extra_exit - second["entry_bar_index"]
    exit_time = datetime.fromisoformat(dev["period"]["start"]) + H4 * extra_exit
    second["exit_signal_timestamp"] = exit_time.isoformat()
    second["exit_execution_timestamp"] = exit_time.isoformat()
    dev["candidate"]["trades"].append(second)
    dev["candidate"]["trade_count"] = 2
    dev["statistics"]["trade"]["trade_count"] = 2
    dev["candidate"]["events"].insert(
        -1,
        {"event": "exit_scheduled", "bar": extra_exit - 1, "reason": "target"},
    )
    dev["candidate"]["events"].append(
        {
            "event": "exit_filled",
            "bar": extra_exit,
            "reason": "target",
            "fill": second["exit_price"],
            "net_pnl": second["net_pnl"],
        }
    )
    with pytest.raises(ValueError):
        combine_period_results(dev, val)


def test_valid_frozen_synthetic_artifacts_combine_and_short_sample_is_inconclusive(
    template: dict[str, Any],
) -> None:
    dev, val = _valid_pair(template)
    combined = combine_period_results(dev, val)
    gates = {gate["gate_id"]: gate for gate in combined["gates"]}
    assert combined["candidate"]["trade_count"] == 2
    assert gates["G2"]["status"] == "INCONCLUSIVE"
    assert combined["decision"] == "INCONCLUSIVE"

    full_dev = _make_source_artifact(
        template,
        label="development",
        trade_count=40,
        quarters=[QA, QB, QC, QD],
        trade_id_start=1,
    )
    full_val = _make_source_artifact(
        template,
        label="validation",
        trade_count=20,
        quarters=[VA, VB, VC, VD],
        trade_id_start=41,
    )
    full = combine_period_results(full_dev, full_val)
    full_gates = {gate["gate_id"]: gate for gate in full["gates"]}
    assert full["candidate"]["trade_count"] == 60
    assert full["gate_metrics"]["validation_trade_count"] == 20
    assert full_gates["G2"]["status"] == "PASS"


# ---------------------------------------------------------------------------
# Additional adversarial schema and lifecycle checks beyond the five residuals.
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("schema_version", "0.0.0"),
        ("strategy_id", "other_strategy"),
        ("strategy_version", "9.9.9"),
        ("preregistration_sha256", "0" * 64),
        ("cost_scenario", "optimistic"),
        ("decision", "MAYBE"),
    ],
)
def test_artifact_provenance_mismatch_rejected(
    template: dict[str, Any], field: str, value: object
) -> None:
    dev, val = _valid_pair(template)
    dev[field] = value
    with pytest.raises(ValueError):
        combine_period_results(dev, val)


def test_non_object_artifact_and_embedded_config_rejected(template: dict[str, Any]) -> None:
    _dev, val = _valid_pair(template)
    with pytest.raises(ValueError):
        combine_period_results([], val)  # type: ignore[arg-type]
    dev, val = _valid_pair(template)
    dev["config"] = []
    with pytest.raises(FrozenConfigurationError):
        combine_period_results(dev, val)


def test_missing_required_artifact_section_rejected(template: dict[str, Any]) -> None:
    dev, val = _valid_pair(template)
    del dev["ledger_audit"]
    with pytest.raises(ValueError, match="missing required fields"):
        combine_period_results(dev, val)


def test_naive_ambiguous_timestamp_rejected(template: dict[str, Any]) -> None:
    dev, val = _valid_pair(template)
    trade = dev["candidate"]["trades"][0]
    trade["entry_execution_timestamp"] = trade["entry_execution_timestamp"].replace("+00:00", "")
    with pytest.raises(ValueError, match="UTC-aware"):
        combine_period_results(dev, val)


def test_duplicate_trade_id_and_unexpected_event_schema_rejected(
    template: dict[str, Any],
) -> None:
    dev, val = _valid_pair(template)
    duplicate = copy.deepcopy(dev["candidate"]["trades"][0])
    duplicate["entry_execution_timestamp"] = "2021-01-02T00:00:00+00:00"
    dev["candidate"]["trades"].append(duplicate)
    dev["candidate"]["trade_count"] = 2
    dev["statistics"]["trade"]["trade_count"] = 2
    with pytest.raises(ValueError, match="duplicate/invalid trade_id"):
        combine_period_results(dev, val)

    dev, val = _valid_pair(template)
    dev["candidate"]["events"][0]["extra"] = "unexpected"
    with pytest.raises(ValueError, match="schema mismatch"):
        combine_period_results(dev, val)


def test_unfilled_signal_and_unscheduled_exit_rejected(template: dict[str, Any]) -> None:
    dev, val = _valid_pair(template)
    dev["candidate"]["events"] = [dev["candidate"]["events"][0]]
    dev["candidate"]["trades"] = []
    dev["candidate"]["trade_count"] = 0
    dev["statistics"]["trade"]["trade_count"] = 0
    dev["candidate"]["final_equity"] = "1000.000000"
    with pytest.raises(ValueError, match="unfilled pending entry signal"):
        combine_period_results(dev, val)

    dev, val = _valid_pair(template)
    dev["candidate"]["events"] = [
        event for event in dev["candidate"]["events"] if event["event"] != "exit_scheduled"
    ]
    with pytest.raises(ValueError, match="lacks a required exit_scheduled"):
        combine_period_results(dev, val)
