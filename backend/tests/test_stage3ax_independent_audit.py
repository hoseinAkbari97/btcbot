"""Stage 3AX independent adversarial audit of the Stage 3AW re-freeze.

All fixtures are deterministic synthetic 4h candles or synthetic JSON-like
artifact payloads.  No historical OHLCV row, quarantine row, or untouched-test
row is loaded, parsed, or evaluated.  Expected values are constructed from the
frozen Stage 3AP preregistration constants and hand-built inputs, not copied
from the implementation under audit.
"""

from __future__ import annotations

import copy
import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from app.schemas.market_data import CandleData, Timeframe
from app.services.backtest.stage3aq import entry_signal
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
    assert_period_authorized,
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
from app.services.backtest.stage3as.config import (
    artifact_config_dict,
    canonical_dict_for_config,
    canonical_json_for_config,
    config_hash_for_config,
)
from app.services.backtest.stage3as.data import _iter_dataset_rows
from app.services.backtest.stage3as.integrity import (
    canonical_decimal_string,
    canonical_timestamp,
    validate_artifact_config,
    validate_source_artifact,
)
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
    """Independent deterministic fixture producing one valid candidate trade."""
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
    quarters: list[datetime],
    trade_id_start: int = 1,
    net_pnl: str = "0.000000",
) -> dict[str, Any]:
    if label not in EXPECTED_BARS:
        raise ValueError("helper supports authorized labels only")
    start, end_exclusive = SPLITS[label]
    bars = EXPECTED_BARS[label]
    artifact = copy.deepcopy(template)
    artifact["period"] = {
        "label": label,
        "start": start.isoformat(),
        "end_exclusive": end_exclusive.isoformat(),
        "bars_processed": bars,
        "authorized_historical_period": True,
        "test_period_touched": False,
        "quarantine_touched": False,
    }
    base_row = template["candidate"]["trades"][0]
    rows: list[dict[str, Any]] = []
    events: list[tuple[int, int, dict[str, Any]]] = []
    for index in range(trade_count):
        quarter = quarters[index % len(quarters)]
        occurrence = index // len(quarters)
        entry_time = quarter + H4 * (1 + 6 * occurrence)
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
                "holding_bars": 2,
                "signal_timestamp": entry_time.isoformat(),
                "entry_execution_timestamp": entry_time.isoformat(),
                "exit_signal_timestamp": exit_time.isoformat(),
                "exit_execution_timestamp": exit_time.isoformat(),
                "exit_reason": "target",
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
                        "atr": "1.000000",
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
                    {"event": "exit_scheduled", "bar": exit_index - 1, "reason": "target"},
                ),
                (
                    exit_index,
                    3,
                    {
                        "event": "exit_filled",
                        "bar": exit_index,
                        "reason": "target",
                        "fill": row["exit_price"],
                        "net_pnl": row["net_pnl"],
                    },
                ),
            ]
        )
    events.sort(key=lambda item: (item[0], item[1]))
    final_equity = Decimal("1000") + Decimal(net_pnl) * trade_count
    artifact["candidate"].update(
        {
            "trades": rows,
            "events": [event for _, _, event in events],
            "trade_count": len(rows),
            "initial_equity": "1000.000000",
            "final_equity": f"{final_equity:.6f}",
        }
    )
    artifact["statistics"]["trade"]["trade_count"] = len(rows)
    return artifact


def _pair(
    template: dict[str, Any],
    *,
    dev_trades: int = 1,
    val_trades: int = 1,
    dev_quarters: list[datetime] | None = None,
    val_quarters: list[datetime] | None = None,
    dev_id_start: int = 1,
    val_id_start: int = 1000,
) -> tuple[dict[str, Any], dict[str, Any]]:
    dev = _make_artifact(
        template,
        label="development",
        trade_count=dev_trades,
        quarters=dev_quarters or [QA],
        trade_id_start=dev_id_start,
    )
    val = _make_artifact(
        template,
        label="validation",
        trade_count=val_trades,
        quarters=val_quarters or [VA],
        trade_id_start=val_id_start,
    )
    return dev, val


def _gate(artifact: dict[str, Any], gate_id: str) -> dict[str, Any]:
    return next(gate for gate in artifact["gates"] if gate["gate_id"] == gate_id)


# ---------------------------------------------------------------------------
# Preflight identities / frozen assumptions
# ---------------------------------------------------------------------------


def test_frozen_config_and_preregistration_identities_are_unchanged() -> None:
    assert FROZEN_INITIAL_EQUITY == Decimal("1000")
    assert FROZEN_PRIMARY_COST_SCENARIO == "base"
    assert FROZEN_CONFIG_HASH == (
        "7da3ab21ddb0454fd601d7af19b987db640fc0746cf33c8e38f7ac732b465510"
    )
    assert FROZEN_COST_SCENARIOS["optimistic"]["round_trip_bp"] == "34"
    assert FROZEN_COST_SCENARIOS["base"]["round_trip_bp"] == "50"
    assert FROZEN_COST_SCENARIOS["conservative"]["round_trip_bp"] == "96"
    assert SPLITS["development"] == (START, datetime(2023, 1, 1, tzinfo=UTC))
    assert SPLITS["validation"] == (
        datetime(2023, 1, 1, tzinfo=UTC),
        datetime(2024, 1, 1, tzinfo=UTC),
    )
    assert AUTHORIZED_PERIODS == frozenset({"development", "validation"})
    assert FORBIDDEN_PERIODS == frozenset({"quarantine", "test_untouched"})
    assert FROZEN_CONFIG.sample_admissibility_min_total == 40
    assert FROZEN_CONFIG.sample_admissibility_min_validation == 15
    assert FROZEN_CONFIG.sample_pass_min_total == 60
    assert FROZEN_CONFIG.sample_pass_min_validation == 20
    assert FROZEN_CONFIG.sample_pass_min_entry_quarters == 8


# ---------------------------------------------------------------------------
# Findings A1 / A2 — configuration and embedded artifact configuration
# ---------------------------------------------------------------------------


def test_a1_forged_subclasses_properties_and_side_effects_never_invoked() -> None:
    calls: list[str] = []

    class Forged(EvaluationConfig):
        @property
        def forged_property(self) -> str:
            calls.append("property")
            return "x"

        def __getattribute__(self, name: str) -> Any:
            if name in {"initial_equity", "validate", "config_hash"}:
                calls.append(f"get:{name}")
            return super().__getattribute__(name)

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

    forged = Forged(
        initial_equity=Decimal("1000000"),
        sample_pass_min_total=1,
        sample_pass_min_validation=1,
        sample_pass_min_entry_quarters=1,
        workers=4,
        historical_evaluation_enabled=True,
    )
    empty_metrics = GateMetrics(**{name: None for name in GateMetrics.__dataclass_fields__})
    attempts = [
        lambda: stage3as_config.validate_config(forged),
        lambda: canonical_dict_for_config(forged),
        lambda: canonical_json_for_config(forged),
        lambda: config_hash_for_config(forged),
        lambda: artifact_config_dict(forged),
        lambda: evaluate_candles(_synthetic_candles(), period_label="synthetic", config=forged),
        lambda: combine_period_results({}, {}, config=forged),
        lambda: run_authorized_evaluation(period="development", config=forged),
        lambda: run_authorized_development_and_validation(config=forged),
        lambda: reproducibility_manifest(config=forged),
        lambda: load_authorized_candles(period="development", config=forged),
        lambda: build_gate_table(empty_metrics, forged),
        lambda: trade_statistics([], forged),
        lambda: portfolio_bootstraps([], forged),
        lambda: fold_statistics([], total_bars=10, config=forged),
        lambda: risk_limits_ok([], forged),
    ]
    for attempt in attempts:
        with pytest.raises(FrozenConfigurationError):
            attempt()
    assert calls == []


@pytest.mark.parametrize(
    "changes",
    [
        {"initial_equity": Decimal("1000000")},
        {"initial_equity": Decimal("999")},
        {"sample_pass_min_total": 1},
        {"sample_pass_min_validation": 1},
        {"sample_pass_min_entry_quarters": 1},
        {"sample_admissibility_min_total": 1},
        {"sample_admissibility_min_validation": 1},
        {"workers": 2},
        {"ram_target_gb": 5},
        {"ram_hard_limit_gb": 7},
        {"default_cost_scenario": "optimistic"},
        {"bootstrap_seed": 1},
        {"confidence_level": Decimal("0.90")},
        {"gross_edge_floor_bp": Decimal("1")},
        {"max_drawdown": Decimal("0.99")},
        {"historical_evaluation_enabled": True},
        {"test_period_authorization_enabled": True},
        {"block_sensitivity_days": (14, 28)},
        {"block_sensitivity_days": [14, 28, 56]},
        {"block_days": 27},
        {"sample_admissibility_min_validation": 14},
        {"gross_ci_floor_bp": Decimal("49")},
        {"max_top1_gross_win_share": Decimal("0.49")},
        {"stability_folds": 5},
        {"min_non_negative_folds": 1},
        {"max_fold_net_pnl_share": Decimal("0.74")},
        {"ram_target_gb": 3},
        {"ram_hard_limit_gb": 5},
    ],
)
def test_a1_modified_exact_config_fields_rejected(changes: dict[str, Any]) -> None:
    with pytest.raises(FrozenConfigurationError):
        stage3as_config.validate_config(replace(FROZEN_CONFIG, **changes))


def test_a1_nested_global_mutation_is_detected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(FROZEN_COST_SCENARIOS["base"], "round_trip_bp", "10")
    with pytest.raises(FrozenConfigurationError):
        stage3as_config.validate_config(FROZEN_CONFIG)
    with pytest.raises(FrozenConfigurationError):
        evaluate_candles(_synthetic_candles(), period_label="synthetic")


def test_a1_serialization_roundtrip_tampering_rejected(template: dict[str, Any]) -> None:
    dev, val = _pair(template)
    raw = json.loads(json.dumps(dev["config"]))
    raw["initial_equity"] = "1000000.000000"
    with pytest.raises(FrozenConfigurationError):
        validate_artifact_config(raw, declared_config_hash=FROZEN_CONFIG_HASH)

    valid_roundtrip = json.loads(json.dumps(artifact_config_dict(FROZEN_CONFIG)))
    assert (
        validate_artifact_config(valid_roundtrip, declared_config_hash=FROZEN_CONFIG_HASH)
        == FROZEN_CONFIG_HASH
    )
    assert config_hash_for_config(EvaluationConfig()) == FROZEN_CONFIG_HASH


@pytest.mark.parametrize(
    "mutator",
    [
        lambda a: a["config"].__setitem__("initial_equity", "1000000.000000"),
        lambda a: a["config"].__setitem__("workers", 99),
        lambda a: a["config"].__setitem__("sample_pass_min_total", 1),
        lambda a: a["config"].__setitem__("sample_pass_min_validation", 1),
        lambda a: a["config"].__setitem__("historical_evaluation_enabled", True),
        lambda a: a["config"].__setitem__("test_period_authorization_enabled", True),
        lambda a: a["config"]["cost_scenarios_bp_per_side"]["base"].__setitem__(
            "round_trip_bp", "10"
        ),
        lambda a: a["config"]["splits"]["quarantine"].__setitem__("authorized", True),
        lambda a: a["config"]["splits"]["validation"].__setitem__(
            "end_exclusive", "2024-07-01T00:00:00+00:00"
        ),
        lambda a: a["config"]["authorized_periods"].append("quarantine"),
        lambda a: a["config"].__setitem__("preregistration_sha256", "0" * 64),
        lambda a: a["config"].pop("confidence_level"),
        lambda a: a["config"].__setitem__("unexpected", "x"),
        lambda a: a.__setitem__("config_hash", "0" * 64),
    ],
)
def test_a2_embedded_config_tampering_rejected_even_with_copied_hash(
    template: dict[str, Any], mutator: Any
) -> None:
    dev, val = _pair(template)
    mutator(dev)
    with pytest.raises((ValueError, FrozenConfigurationError)):
        combine_period_results(dev, val)


def test_a2_both_artifacts_validated_before_combination(template: dict[str, Any]) -> None:
    for tampered_side in ("development", "validation"):
        dev, val = _pair(template)
        target = dev if tampered_side == "development" else val
        target["config"]["initial_equity"] = "1000000.000000"
        with pytest.raises((ValueError, FrozenConfigurationError)):
            combine_period_results(dev, val)

    dev, val = _pair(template)
    val["config"]["workers"] = 99
    with pytest.raises((ValueError, FrozenConfigurationError)):
        validate_source_artifact(val, expected_label="validation")


@pytest.mark.xfail(
    strict=True,
    reason=(
        "STAGE3AX-R1: validate_artifact_config treats declared_config_hash=None as absent, "
        "so an artifact with config_hash null and valid embedded fields is accepted"
    ),
)
def test_a2_null_declared_config_hash_must_be_rejected(template: dict[str, Any]) -> None:
    dev, val = _pair(template)
    dev["config_hash"] = None
    with pytest.raises((ValueError, FrozenConfigurationError)):
        combine_period_results(dev, val)


# ---------------------------------------------------------------------------
# Finding B1 — canonical semantic trade identity
# ---------------------------------------------------------------------------


def test_b1_decimal_canonicalization_exact_and_non_rounding() -> None:
    assert {canonical_decimal_string(v, field_name="x") for v in ("1", "1.0", "1.000")} == {"1"}
    assert canonical_decimal_string("0001.2500e0", field_name="x") == "1.25"
    assert canonical_decimal_string("-0.000", field_name="x") == "0"
    assert (
        canonical_decimal_string("0.123456789012345678901234567890", field_name="x")
        == "0.12345678901234567890123456789"
    )
    assert canonical_decimal_string("0.123456789012345678901234567890", field_name="x") != (
        canonical_decimal_string("0.123456789012345678901234567891", field_name="x")
    )
    for bad in (1.0, True, "NaN", "Infinity", "", "1..0", Decimal("NaN")):
        with pytest.raises(ValueError):
            canonical_decimal_string(bad, field_name="x")


def test_b1_timestamp_canonicalization_normalizes_offsets_and_rejects_naive() -> None:
    stamp = datetime(2021, 1, 1, 2, tzinfo=timezone(timedelta(hours=2)))
    assert canonical_timestamp(stamp.isoformat(), field_name="ts") == "2021-01-01T00:00:00+00:00"
    assert canonical_timestamp("2021-01-01T00:00:00Z", field_name="ts") == (
        "2021-01-01T00:00:00+00:00"
    )
    with pytest.raises(ValueError):
        canonical_timestamp("2021-01-01T00:00:00", field_name="ts")


def test_b1_semantic_decimal_and_timestamp_duplicates_rejected(
    template: dict[str, Any],
) -> None:
    dev, val = _pair(template)
    original = dev["candidate"]["trades"][0]
    duplicate = copy.deepcopy(original)
    duplicate.update(
        {
            "trade_id": 999,
            "quantity": original["quantity"] + "000",
            "entry_price": original["entry_price"].rstrip("0") + "0",
            "signal_timestamp": original["signal_timestamp"].replace("+00:00", "Z"),
            "entry_execution_timestamp": original["entry_execution_timestamp"].replace(
                "+00:00", "Z"
            ),
            "exit_execution_timestamp": original["exit_execution_timestamp"].replace("+00:00", "Z"),
        }
    )
    dev["candidate"]["trades"].append(duplicate)
    dev["candidate"]["trade_count"] = 2
    dev["statistics"]["trade"]["trade_count"] = 2
    with pytest.raises(ValueError, match="duplicate"):
        combine_period_results(dev, val)


def test_b1_conflicting_same_identity_and_duplicate_ids_rejected(
    template: dict[str, Any],
) -> None:
    dev, val = _pair(template)
    conflict = copy.deepcopy(dev["candidate"]["trades"][0])
    conflict["trade_id"] = 500
    conflict["exit_price"] = "140.000000"
    dev["candidate"]["trades"].append(conflict)
    dev["candidate"]["trade_count"] = 2
    dev["statistics"]["trade"]["trade_count"] = 2
    with pytest.raises(ValueError, match="conflict"):
        combine_period_results(dev, val)

    dev, val = _pair(template)
    duplicate = copy.deepcopy(dev["candidate"]["trades"][0])
    duplicate["exit_bar_index"] += 5
    duplicate["holding_bars"] += 5
    dev["candidate"]["trades"].append(duplicate)
    dev["candidate"]["trade_count"] = 2
    dev["statistics"]["trade"]["trade_count"] = 2
    with pytest.raises(ValueError, match="trade_id"):
        combine_period_results(dev, val)


def test_b1_genuinely_distinct_trades_remain_distinguishable(
    template: dict[str, Any],
) -> None:
    dev, val = _pair(
        template,
        dev_trades=2,
        val_trades=0,
        dev_quarters=[QA, QB],
        val_quarters=[VA],
    )
    combined = combine_period_results(dev, val)
    assert combined["gate_metrics"]["trade_count"] == 2
    assert combined["gate_metrics"]["entry_quarter_count"] == 2


def test_b1_missing_extra_float_and_invalid_category_rejected(
    template: dict[str, Any],
) -> None:
    mutations = [
        ("missing", None),
        ("extra", "unexpected"),
        ("float", 1.5),
        ("nan", "NaN"),
        ("exit_reason", "take_profit"),
        ("cap_binding", "risk+unknown"),
    ]
    for field, value in mutations:
        dev, val = _pair(template)
        if field == "missing":
            del dev["candidate"]["trades"][0]["net_pnl"]
        elif field == "extra":
            dev["candidate"]["trades"][0]["extra"] = value
        else:
            dev["candidate"]["trades"][0][field] = value
        with pytest.raises(ValueError):
            combine_period_results(dev, val)


# ---------------------------------------------------------------------------
# Finding B2 — frozen period derivation and sample gates
# ---------------------------------------------------------------------------


def test_b2_fabricated_splits_labels_and_bar_counts_rejected(
    template: dict[str, Any],
) -> None:
    dev, val = _pair(template, dev_trades=40, val_trades=20)
    fabricated = copy.deepcopy(dev)
    fabricated["period"].update(
        {
            "start": "2021-01-01T00:00:00+00:00",
            "end_exclusive": "2022-01-01T00:00:00+00:00",
            "bars_processed": 4380,
        }
    )
    with pytest.raises(ValueError):
        combine_period_results(fabricated, val)

    wrong_bars = copy.deepcopy(val)
    wrong_bars["period"]["bars_processed"] = 4380
    with pytest.raises(ValueError):
        combine_period_results(dev, wrong_bars)

    forbidden = copy.deepcopy(dev)
    forbidden["period"].update(
        {
            "label": "quarantine",
            "start": SPLITS["quarantine"][0].isoformat(),
            "end_exclusive": SPLITS["quarantine"][1].isoformat(),
            "bars_processed": 1092,
        }
    )
    with pytest.raises(ValueError):
        combine_period_results(forbidden, val)


def test_b2_membership_derived_from_entry_timestamp_and_half_open_window(
    template: dict[str, Any],
) -> None:
    dev, val = _pair(template)
    trade = dev["candidate"]["trades"][0]
    trade["entry_execution_timestamp"] = SPLITS["development"][1].isoformat()
    trade["signal_timestamp"] = SPLITS["development"][1].isoformat()
    trade["exit_signal_timestamp"] = (SPLITS["development"][1] + H4).isoformat()
    trade["exit_execution_timestamp"] = (SPLITS["development"][1] + H4).isoformat()
    with pytest.raises(ValueError):
        combine_period_results(dev, val)

    dev, val = _pair(template)
    move = val["candidate"]["trades"][0]
    move["entry_execution_timestamp"] = datetime(2022, 6, 1, tzinfo=UTC).isoformat()
    move["signal_timestamp"] = move["entry_execution_timestamp"]
    move["exit_signal_timestamp"] = datetime(2022, 6, 1, 8, tzinfo=UTC).isoformat()
    move["exit_execution_timestamp"] = move["exit_signal_timestamp"]
    with pytest.raises(ValueError):
        combine_period_results(dev, val)


@pytest.mark.parametrize(
    ("dev_trades", "val_trades", "dev_quarters", "val_quarters", "quarters_expected", "status"),
    [
        (0, 0, [QA], [VA], 0, "INCONCLUSIVE"),
        (40, 0, [QA, QB, QC, QD], [VA], 4, "INCONCLUSIVE"),
        (50, 14, [QA, QB, QC, QD], [VA, VB, VC, VD], 8, "INCONCLUSIVE"),
        (50, 15, [QA, QB, QC, QD], [VA, VB, VC, VD], 8, "INCONCLUSIVE"),
        (50, 19, [QA, QB, QC, QD], [VA, VB, VC, VD], 8, "INCONCLUSIVE"),
        (50, 20, [QA, QB, QC, QD], [VA, VB, VC, VD], 8, "PASS"),
        (40, 19, [QA, QB, QC, QD], [VA, VB, VC, VD], 8, "INCONCLUSIVE"),
        (40, 20, [QA, QB, QC, QD], [VA, VB, VC, VD], 8, "PASS"),
        (59, 1, [QA, QB, QC, QD], [VA], 5, "INCONCLUSIVE"),
        (39, 20, [QA, QB, QC, QD], [VA, VB, VC, VD], 8, "INCONCLUSIVE"),
        (40, 20, [QA, QB, QC, QD], [VA, VB, VC], 7, "INCONCLUSIVE"),
    ],
)
def test_b2_sample_floors_derived_from_trades(
    template: dict[str, Any],
    dev_trades: int,
    val_trades: int,
    dev_quarters: list[datetime],
    val_quarters: list[datetime],
    quarters_expected: int,
    status: str,
) -> None:
    dev, val = _pair(
        template,
        dev_trades=dev_trades,
        val_trades=val_trades,
        dev_quarters=dev_quarters,
        val_quarters=val_quarters,
    )
    combined = combine_period_results(dev, val)
    assert combined["gate_metrics"]["trade_count"] == dev_trades + val_trades
    assert combined["gate_metrics"]["validation_trade_count"] == val_trades
    assert combined["gate_metrics"]["entry_quarter_count"] == quarters_expected
    assert _gate(combined, "G2")["status"] == status
    if status != "PASS":
        assert combined["decision"] == "INCONCLUSIVE"


def test_b2_report_metadata_cannot_override_derived_counts(
    template: dict[str, Any],
) -> None:
    dev, val = _pair(template, dev_trades=1, val_trades=1)
    dev["statistics"]["trade"]["trade_count"] = 60
    val["statistics"]["trade"]["trade_count"] = 20
    dev["statistics"]["trade"]["entry_quarter_count"] = 99
    dev["gate_metrics"].update(
        {"trade_count": 60, "validation_trade_count": 20, "entry_quarter_count": 8}
    )
    with pytest.raises(ValueError):
        combine_period_results(dev, val)

    dev, val = _pair(template, dev_trades=1, val_trades=1)
    dev["statistics"]["trade"]["entry_quarter_count"] = 99
    dev["gate_metrics"].update({"trade_count": 999})
    combined = combine_period_results(dev, val)
    assert combined["gate_metrics"]["trade_count"] == 2
    assert combined["gate_metrics"]["entry_quarter_count"] == 2
    assert _gate(combined, "G2")["status"] == "INCONCLUSIVE"


# ---------------------------------------------------------------------------
# Finding B3 — execution event lifecycle reconciliation
# ---------------------------------------------------------------------------


def _event_index(artifact: dict[str, Any], event_type: str, occurrence: int = 0) -> int:
    matches = [
        index
        for index, event in enumerate(artifact["candidate"]["events"])
        if event["event"] == event_type
    ]
    return matches[occurrence]


@pytest.mark.parametrize(
    "attack",
    [
        "skipped_contradiction",
        "missing_entry_fill",
        "missing_exit_fill",
        "duplicate_entry_fill",
        "duplicate_exit_fill",
        "quantity_mismatch",
        "price_mismatch",
        "pnl_mismatch",
        "reversed_event_order",
        "unknown_event_type",
        "extra_event_field",
        "open_position_at_end",
        "unfilled_pending_signal",
    ],
)
def test_b3_event_lifecycle_violations_rejected(template: dict[str, Any], attack: str) -> None:
    dev, val = _pair(template)
    events = dev["candidate"]["events"]
    trade = dev["candidate"]["trades"][0]
    if attack == "skipped_contradiction":
        events.clear()
        events.extend(
            [
                events[0]
                if events
                else {
                    "event": "entry_signal",
                    "bar": trade["signal_bar_index"],
                    "close": "131.200000",
                    "atr": "1.000000",
                    "target": trade["target_price"],
                },
                {
                    "event": "entry_skipped",
                    "bar": trade["entry_bar_index"],
                    "reason": "minimum_target_gross_move",
                    "target": trade["target_price"],
                    "entry": trade["entry_price"],
                },
            ]
        )
    elif attack == "missing_entry_fill":
        del events[_event_index(dev, "entry_filled")]
    elif attack == "missing_exit_fill":
        del events[_event_index(dev, "exit_filled")]
    elif attack == "duplicate_entry_fill":
        index = _event_index(dev, "entry_filled")
        events.insert(index + 1, copy.deepcopy(events[index]))
    elif attack == "duplicate_exit_fill":
        events.append(copy.deepcopy(events[_event_index(dev, "exit_filled")]))
    elif attack == "quantity_mismatch":
        events[_event_index(dev, "entry_filled")]["quantity"] = "9.000000"
    elif attack == "price_mismatch":
        events[_event_index(dev, "exit_filled")]["fill"] = "1.000000"
    elif attack == "pnl_mismatch":
        events[_event_index(dev, "exit_filled")]["net_pnl"] = "5.000000"
    elif attack == "reversed_event_order":
        events.reverse()
    elif attack == "unknown_event_type":
        events[0]["event"] = "entry_teleported"
    elif attack == "extra_event_field":
        events[0]["unexpected"] = "x"
    elif attack == "open_position_at_end":
        events[:] = [event for event in events if event["event"] != "exit_filled"]
        events[:] = [event for event in events if event["event"] != "exit_scheduled"]
    else:  # unfilled_pending_signal
        dev["candidate"]["trades"] = []
        dev["candidate"]["trade_count"] = 0
        dev["candidate"]["final_equity"] = "1000.000000"
        dev["statistics"]["trade"]["trade_count"] = 0
        events[:] = [event for event in events if event["event"] == "entry_signal"]
    with pytest.raises(ValueError):
        combine_period_results(dev, val)


def test_b3_reused_fill_cannot_support_two_completed_trades(
    template: dict[str, Any],
) -> None:
    dev, val = _pair(template)
    first = dev["candidate"]["trades"][0]
    second = copy.deepcopy(first)
    second["trade_id"] = 2
    second["exit_bar_index"] = first["exit_bar_index"] + 3
    second["holding_bars"] = second["exit_bar_index"] - second["entry_bar_index"]
    second_exit_time = SPLITS["development"][0] + H4 * second["exit_bar_index"]
    second["exit_signal_timestamp"] = second_exit_time.isoformat()
    second["exit_execution_timestamp"] = second_exit_time.isoformat()
    dev["candidate"]["trades"].append(second)
    dev["candidate"]["trade_count"] = 2
    dev["statistics"]["trade"]["trade_count"] = 2
    dev["candidate"]["events"].insert(
        -1,
        {"event": "exit_scheduled", "bar": second["exit_bar_index"] - 1, "reason": "target"},
    )
    dev["candidate"]["events"].append(
        {
            "event": "exit_filled",
            "bar": second["exit_bar_index"],
            "reason": "target",
            "fill": second["exit_price"],
            "net_pnl": second["net_pnl"],
        }
    )
    with pytest.raises(ValueError):
        combine_period_results(dev, val)


def test_b3_entry_skipped_artifact_with_injected_trade_rejected(
    template: dict[str, Any],
) -> None:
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


def test_b3_valid_synthetic_event_lifecycle_passes(template: dict[str, Any]) -> None:
    dev, val = _pair(template)
    valid = validate_source_artifact(dev, expected_label="development")
    assert valid.label == "development"
    assert len(valid.trades) == 1
    assert [event["event"] for event in valid.events] == [
        "entry_signal",
        "entry_filled",
        "exit_scheduled",
        "exit_filled",
    ]
    combined = combine_period_results(dev, val)
    assert combined["candidate"]["trade_count"] == 2


# ---------------------------------------------------------------------------
# Trust-boundary pipeline / strategy and forbidden-data boundary audits
# ---------------------------------------------------------------------------


def test_direct_lower_level_pipeline_entry_point_validates_artifacts(
    template: dict[str, Any],
) -> None:
    dev, val = _pair(template)
    dev["period"]["label"] = "validation"
    with pytest.raises(ValueError):
        validate_source_artifact(dev, expected_label="development")
    val["config"]["workers"] = 9
    with pytest.raises((ValueError, FrozenConfigurationError)):
        validate_source_artifact(val, expected_label="validation")


def test_signal_has_no_future_lookahead_and_entry_is_next_bar(
    template: dict[str, Any],
) -> None:
    candles = _synthetic_candles()
    signal_index = next(
        index for index in range(len(candles)) if entry_signal(candles, index) is not None
    )
    before = entry_signal(candles, signal_index)
    mutated = copy.deepcopy(candles)
    for index in range(signal_index + 1, len(mutated)):
        bar = mutated[index]
        mutated[index] = bar.model_copy(
            update={
                "open": bar.open * Decimal("5"),
                "high": bar.high * Decimal("5"),
                "low": bar.low * Decimal("5"),
                "close": bar.close * Decimal("5"),
            }
        )
    assert entry_signal(mutated, signal_index) == before
    trade = template["candidate"]["trades"][0]
    assert trade["entry_bar_index"] == trade["signal_bar_index"] + 1
    assert template["candidate"]["trade_count"] == 1


def test_forbidden_period_rejected_before_any_file_access(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = 0

    def fail(*_args: Any, **_kwargs: Any) -> Any:
        nonlocal calls
        calls += 1
        raise AssertionError("file access attempted")

    monkeypatch.setattr(stage3as_data, "file_sha256", fail)
    monkeypatch.setattr(stage3as_data, "_iter_dataset_rows", fail)
    for period in (
        "quarantine",
        "test_untouched",
        "unknown",
        "all",
        "full_history",
        "both",
    ):
        with pytest.raises(ValueError):
            assert_period_authorized(period)
        with pytest.raises(ValueError):
            load_authorized_candles(period=period)
    assert calls == 0


def test_forbidden_ohlcv_payloads_are_never_parsed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The forbidden rows deliberately contain marker values and, in one case,
    # an invalid bare JSON token.  A parser that decoded them would fail or
    # expose the marker in the strings passed to json.loads.
    authorized_row = (
        '{"symbol":"BTCUSDT","timeframe":"4h",'
        '"open_time":"2021-01-01T00:00:00Z",'
        '"close_time":"2021-01-01T04:00:00Z",'
        '"open":"100","high":"101","low":"99","close":"100.5","volume":"10"}'
    )
    forbidden_rows = [
        (
            '{"symbol":"BTCUSDT","open_time":"2024-01-01T00:00:00Z",'
            '"open":"FORBIDDEN_OPEN_MARKER","high":"FORBIDDEN_HIGH_MARKER",'
            '"low":"FORBIDDEN_LOW_MARKER","close":"FORBIDDEN_CLOSE_MARKER"}'
        ),
        (
            '{"symbol":"BTCUSDT","open_time":"2024-07-01T00:00:00Z",'
            '"open":"FORBIDDEN_NESTED_MARKER","high":FORBIDDEN_BARE_TOKEN,'
            '"low":"99","close":"100.5"}'
        ),
    ]
    dataset = tmp_path / "synthetic-dataset.json"
    dataset.write_text("[" + ",".join([authorized_row, *forbidden_rows]) + "]")

    decoded_payloads: list[str] = []
    original_loads = json.loads

    def recording_loads(raw: Any, *args: Any, **kwargs: Any) -> Any:
        if isinstance(raw, str | bytes | bytearray):
            decoded_payloads.append(
                raw.decode("utf-8") if isinstance(raw, bytes | bytearray) else raw
            )
        return original_loads(raw, *args, **kwargs)

    monkeypatch.setattr(stage3as_data.json, "loads", recording_loads)
    rows = list(
        _iter_dataset_rows(
            dataset,
            datetime(2021, 1, 1, tzinfo=UTC),
            datetime(2023, 1, 1, tzinfo=UTC),
        )
    )
    monkeypatch.undo()
    assert len(rows) == 3
    assert rows[0][2] is not None
    assert rows[0][2]["open_time"] == "2021-01-01T00:00:00Z"
    assert rows[1][2] is None
    assert rows[2][2] is None
    assert decoded_payloads
    assert not any("FORBIDDEN" in payload for payload in decoded_payloads)


def test_forbidden_boundary_timestamps_are_exclusive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    times = [
        ("2022-12-31T20:00:00Z", "dev-last"),
        ("2023-01-01T00:00:00Z", "val-first"),
        ("2024-01-01T00:00:00Z", "quarantine-first"),
        ("2024-07-01T00:00:00Z", "test-first"),
    ]
    rows = [
        {"open_time": stamp, "open": "1", "high": "1", "low": "1", "close": "1"}
        for stamp, _ in times
    ]
    dataset = tmp_path / "boundaries.json"
    dataset.write_text(json.dumps(rows))
    decoded_payloads: list[str] = []
    original_loads = json.loads

    def recording_loads(raw: Any, *args: Any, **kwargs: Any) -> Any:
        if isinstance(raw, str | bytes | bytearray):
            decoded_payloads.append(
                raw.decode("utf-8") if isinstance(raw, bytes | bytearray) else raw
            )
        return original_loads(raw, *args, **kwargs)

    monkeypatch.setattr(stage3as_data.json, "loads", recording_loads)
    validation_rows = list(
        _iter_dataset_rows(
            dataset,
            datetime(2023, 1, 1, tzinfo=UTC),
            datetime(2024, 1, 1, tzinfo=UTC),
        )
    )
    monkeypatch.undo()
    decoded = [row for _, _, row in validation_rows if row is not None]
    assert len(decoded) == 1
    assert decoded[0]["open_time"] == "2023-01-01T00:00:00Z"
    assert decoded_payloads
    assert not any(
        "quarantine-first" in payload or "test-first" in payload for payload in decoded_payloads
    )


def test_validate_evaluation_candles_rejects_forbidden_synthetic_overlap() -> None:
    with pytest.raises(ValueError):
        validate_evaluation_candles([], period_label="synthetic")
    with pytest.raises(ValueError):
        validate_evaluation_candles(_synthetic_candles(), period_label="quarantine")


def test_independent_base_economics_match_hand_calculated_formulas(
    template: dict[str, Any],
) -> None:
    """Check frozen execution/PnL values against hand-derived Decimal formulas.

    Base scenario: adverse buy rate 0.0012, adverse sell rate 0.0012,
    fee rate 0.0013. Signal at bar 241 enters at bar 242 open 131.80 and exits
    at bar 250 open 138.20. Quantity 3.789079 is the frozen risk/cap floor.
    """
    trade = template["candidate"]["trades"][0]
    assert trade["signal_bar_index"] == 241
    assert trade["entry_bar_index"] == 242
    assert trade["exit_bar_index"] == 250
    assert trade["entry_reference_price"] == "131.800000"
    assert trade["entry_price"] == "131.958160"
    assert trade["exit_reference_price"] == "138.200000"
    assert trade["exit_price"] == "138.034160"
    assert trade["quantity"] == "3.789079"
    assert trade["entry_notional"] == "499.999893"
    assert trade["gross_pnl"] == "24.250106"
    assert trade["entry_fee"] == "0.650000"
    assert trade["exit_fee"] == "0.679929"
    assert trade["fees"] == "1.329929"
    assert trade["total_cost"] == "2.557591"
    assert trade["net_pnl"] == "21.692515"
    assert trade["realized_r"] == "2.169252"
    assert template["candidate"]["final_equity"] == "1021.692515"
    assert template["statistics"]["scenario_summaries"]["optimistic"]["final_equity"] == (
        "1022.528932"
    )
    assert template["statistics"]["scenario_summaries"]["base"]["final_equity"] == ("1021.692515")
    assert template["statistics"]["scenario_summaries"]["conservative"]["final_equity"] == (
        "1017.543701"
    )
    assert template["statistics"]["cost_sensitivity"]["monotonic_non_increasing"] is True
    assert template["statistics"]["risk_limits_ok"] is True


def _passing_gate_metrics() -> GateMetrics:
    return GateMetrics(
        trade_count=60,
        validation_trade_count=20,
        entry_quarter_count=8,
        gross_expectancy_bp=96.0,
        gross_expectancy_ci_low_bp=50.000001,
        net_expectancy_r=0.10,
        net_expectancy_ci_low_r=0.01,
        net_expectancy_ci_high_r=0.20,
        portfolio_block_mean=0.10,
        portfolio_block_ci_low=0.01,
        portfolio_block_ci_high=0.20,
        net_return_optimistic=0.05,
        net_return_base=0.04,
        net_return_conservative=0.03,
        max_drawdown=0.40,
        candidate_return=0.04,
        cash_return=0.0,
        exposure_matched_return=0.03,
        top1_gross_win_share=0.50,
        top3_gross_win_share=0.80,
        ex_top3_gross_win_share=0.20,
        ex_top3_net_pnl="10.000000",
        stability_pass=True,
        non_negative_fold_count=2,
        max_fold_net_pnl_share=0.75,
        cost_monotonic=True,
        risk_limits_ok=True,
        accounting_and_timing_integrity_ok=True,
    )


def test_gate_threshold_boundaries_and_decision_precedence() -> None:
    metrics = _passing_gate_metrics()
    gates, decision, _reason = build_gate_table(metrics, FROZEN_CONFIG)
    assert [gate.gate_id for gate in gates] == [f"G{number}" for number in range(1, 15)]
    assert all(gate.status == "PASS" for gate in gates)
    assert decision == "PASS"

    cases: list[tuple[str, GateMetrics, str, str]] = [
        ("G2", replace(metrics, trade_count=59), "INCONCLUSIVE", "INCONCLUSIVE"),
        (
            "G2",
            replace(metrics, trade_count=80, validation_trade_count=19),
            "INCONCLUSIVE",
            "INCONCLUSIVE",
        ),
        ("G2", replace(metrics, entry_quarter_count=7), "INCONCLUSIVE", "INCONCLUSIVE"),
        ("G3", replace(metrics, gross_expectancy_bp=95.999999), "FAIL", "FAIL"),
        ("G4", replace(metrics, gross_expectancy_ci_low_bp=50.0), "FAIL", "FAIL"),
        ("G5", replace(metrics, net_expectancy_ci_low_r=0.0), "FAIL", "FAIL"),
        ("G6", replace(metrics, net_return_conservative=0.0), "FAIL", "FAIL"),
        ("G7", replace(metrics, max_drawdown=0.400001), "FAIL", "FAIL"),
        ("G8", replace(metrics, risk_limits_ok=False), "FAIL", "FAIL"),
        ("G9", replace(metrics, cash_return=0.04), "FAIL", "FAIL"),
        ("G9", replace(metrics, exposure_matched_return=0.04), "FAIL", "FAIL"),
        (
            "G10",
            replace(
                metrics,
                portfolio_block_mean=-0.10,
                portfolio_block_ci_low=-0.20,
                portfolio_block_ci_high=-0.05,
            ),
            "INCONCLUSIVE",
            "INCONCLUSIVE",
        ),
        ("G11", replace(metrics, top1_gross_win_share=0.500001), "FAIL", "FAIL"),
        ("G12", replace(metrics, stability_pass=False), "FAIL", "FAIL"),
        ("G13", replace(metrics, cost_monotonic=False), "FAIL", "FAIL"),
        ("G14", replace(metrics, accounting_and_timing_integrity_ok=False), "FAIL", "FAIL"),
    ]
    for gate_id, case_metrics, gate_status, expected_decision in cases:
        case_gates, case_decision, _ = build_gate_table(case_metrics, FROZEN_CONFIG)
        by_id = {gate.gate_id: gate for gate in case_gates}
        assert by_id[gate_id].status == gate_status, gate_id
        assert case_decision == expected_decision, gate_id

    # G2 non-PASS takes precedence over non-critical FAIL gates.
    below_floor_and_fold_fail = replace(metrics, trade_count=39, stability_pass=False)
    _, precedence_decision, _ = build_gate_table(below_floor_and_fold_fail, FROZEN_CONFIG)
    assert precedence_decision == "INCONCLUSIVE"
    # Critical G1/G14 failure takes precedence over G2 INCONCLUSIVE.
    integrity_fail_below_floor = replace(
        metrics, trade_count=39, accounting_and_timing_integrity_ok=False
    )
    _, critical_decision, _ = build_gate_table(integrity_fail_below_floor, FROZEN_CONFIG)
    assert critical_decision == "FAIL"


def test_trust_boundary_rejects_forged_config_before_artifact_trade_fields(
    template: dict[str, Any],
) -> None:
    dev, val = _pair(template)
    dev["config"]["workers"] = 2
    dev["candidate"]["trades"] = []
    with pytest.raises(FrozenConfigurationError):
        validate_source_artifact(dev, expected_label="development")
    with pytest.raises(FrozenConfigurationError):
        combine_period_results(dev, val)


def test_evaluation_is_deterministic_for_identical_synthetic_inputs() -> None:
    first = evaluate_candles(_synthetic_candles(), period_label="synthetic")
    second = evaluate_candles(_synthetic_candles(), period_label="synthetic")
    assert first == second
    assert first["candidate"]["trades"][0]["net_pnl"] == "21.692515"


def test_forbidden_non_utf8_ohlcv_payload_is_skipped_without_decoding(
    tmp_path: Path,
) -> None:
    authorized = (
        b'{"open_time":"2021-01-01T00:00:00Z","open":"100","high":"101",'
        b'"low":"99","close":"100.5","volume":"10"}'
    )
    forbidden = (
        b'{"open_time":"2024-01-01T00:00:00Z","open":"' + b"\xff" + b'",'
        b'"high":"1","low":"1","close":"1"}'
    )
    dataset = tmp_path / "invalid-utf8-forbidden.json"
    dataset.write_bytes(b"[" + authorized + b"," + forbidden + b"]")
    rows = list(
        _iter_dataset_rows(
            dataset,
            datetime(2021, 1, 1, tzinfo=UTC),
            datetime(2023, 1, 1, tzinfo=UTC),
        )
    )
    assert len(rows) == 2
    assert rows[0][2] is not None
    assert rows[1][2] is None


def _prepare_end_of_data_trade(artifact: dict[str, Any], *, label: str) -> None:
    start, _end = SPLITS[label]
    bars = EXPECTED_BARS[label]
    signal_index = bars - 3
    entry_index = bars - 2
    exit_index = bars - 1
    entry_time = start + H4 * entry_index
    exit_time = start + H4 * bars
    trade = artifact["candidate"]["trades"][0]
    trade.update(
        {
            "signal_bar_index": signal_index,
            "entry_bar_index": entry_index,
            "exit_bar_index": exit_index,
            "holding_bars": 1,
            "signal_timestamp": entry_time.isoformat(),
            "entry_execution_timestamp": entry_time.isoformat(),
            "exit_signal_timestamp": exit_time.isoformat(),
            "exit_execution_timestamp": exit_time.isoformat(),
            "exit_reason": "end_of_data_liquidation",
        }
    )
    artifact["candidate"]["events"] = [
        {
            "event": "entry_signal",
            "bar": signal_index,
            "close": "131.200000",
            "atr": "1.000000",
            "target": trade["target_price"],
        },
        {
            "event": "entry_filled",
            "bar": entry_index,
            "entry_price": trade["entry_price"],
            "quantity": trade["quantity"],
            "stop": trade["initial_stop_trigger"],
            "target": trade["target_price"],
            "cap_binding": trade["cap_binding"],
        },
        {
            "event": "exit_filled",
            "bar": exit_index,
            "reason": "end_of_data_liquidation",
            "fill": trade["exit_price"],
            "net_pnl": trade["net_pnl"],
        },
    ]


def test_end_of_data_liquidation_is_accepted_only_on_final_bar(
    template: dict[str, Any],
) -> None:
    dev, val = _pair(template)
    _prepare_end_of_data_trade(dev, label="development")
    validated = validate_source_artifact(dev, expected_label="development")
    assert validated.window.bars_processed == EXPECTED_BARS["development"]
    assert validated.trades[0]["exit_reason"] == "end_of_data_liquidation"

    non_final = copy.deepcopy(dev)
    row = non_final["candidate"]["trades"][0]
    row["exit_bar_index"] -= 1
    row["holding_bars"] -= 1
    with pytest.raises(ValueError):
        validate_source_artifact(non_final, expected_label="development")


# ---------------------------------------------------------------------------
# Residual Stage 3AX findings (strict xfail pending remediation)
# ---------------------------------------------------------------------------


@pytest.mark.xfail(
    strict=True,
    reason=(
        "STAGE3AX-R2: combine_period_results accepts tampered source summary/curve/"
        "benchmark/ledger claims without validation and uses them in economic gates"
    ),
)
def test_r2_tampered_source_summaries_must_be_rejected(template: dict[str, Any]) -> None:
    dev, val = _pair(template)
    dev["statistics"]["scenario_summaries"]["base"]["net_return"] = 999.0
    dev["statistics"]["risk_limits_ok"] = False
    dev["ledger_audit"]["base"]["ok"] = False
    dev["benchmarks"]["buy_and_hold_risk_matched"]["total_return"] = -999.0
    dev["candidate"]["mark_to_market_curve"][-1]["equity"] = "1.000000"
    with pytest.raises((ValueError, FrozenConfigurationError)):
        combine_period_results(dev, val)


@pytest.mark.xfail(
    strict=True,
    reason=(
        "STAGE3AX-R3: trade/event validation does not check economic signs, fee/cost, "
        "risk or ledger identities; unvalidated ledger_audit/risk claims can yield a false PASS"
    ),
)
def test_r3_economically_impossible_artifacts_must_not_yield_pass(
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
        combine_period_results(dev, val)


@pytest.mark.xfail(
    strict=True,
    reason=(
        "STAGE3AX-R3: negative quantity/price trade and matching fill event are accepted "
        "because event/trade economic signs are not validated"
    ),
)
def test_r3_negative_quantity_trade_must_be_rejected(template: dict[str, Any]) -> None:
    dev, val = _pair(template)
    dev["candidate"]["trades"][0]["quantity"] = "-1.000000"
    for event in dev["candidate"]["events"]:
        if event["event"] == "entry_filled":
            event["quantity"] = "-1.000000"
    with pytest.raises(ValueError):
        combine_period_results(dev, val)
