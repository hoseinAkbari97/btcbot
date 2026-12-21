"""Independent tests for the isolated Stage 3AS evaluation harness.

Synthetic fixtures only.  No historical OHLCV row is loaded or evaluated.
Expected metric values are computed independently of the harness helpers.
"""

from __future__ import annotations

import copy
import hashlib
import itertools
import random
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from app.schemas.market_data import CandleData, Timeframe
from app.services.backtest import stage3as
from app.services.backtest.registry import default_registry
from app.services.backtest.stage3aq import (
    BASE_COSTS,
    PREREGISTRATION_SHA256,
    RunResult,
    Trade,
    run_backtest,
)
from app.services.backtest.stage3as import (
    AUTHORIZED_PERIODS,
    COST_ORDER,
    DATASET_FINGERPRINT,
    DATASET_SHA256,
    FORBIDDEN_PERIODS,
    FROZEN_CONFIG,
    FROZEN_CONFIG_HASH,
    FROZEN_COST_SCENARIOS,
    SPLITS,
    FrozenCandidateAdapter,
    GateMetrics,
    assert_candles_authorized,
    assert_period_authorized,
    assert_range_authorized,
    build_gate_table,
    cluster_bootstrap_ci,
    combine_period_results,
    dataset_metadata,
    evaluate_candles,
    fold_statistics,
    gap_stop_report,
    ledger_integrity,
    load_authorized_candles,
    max_drawdown,
    reproducibility_manifest,
    run_authorized_evaluation,
    source_hashes,
    stationary_block_bootstrap_ci,
    trade_statistics,
    validate_evaluation_candles,
    verify_candidate_contract,
)
from app.services.backtest.stage3as import data as stage3as_data
from app.services.backtest.stage3as.gates import GateResult
from app.services.backtest.stage3as.metrics import (
    benchmark_buy_and_hold,
    build_benchmarks,
    daily_equity_curve,
    daily_returns,
    dec,
    exposure_metrics,
    risk_limits_ok,
    verify_cost_monotonicity,
)

H4 = timedelta(hours=4)
Q = Decimal("0.000001")
START = datetime(2021, 1, 1, tzinfo=UTC)


def _q(value: Decimal) -> Decimal:
    return value.quantize(Q, rounding=ROUND_HALF_UP)


def _floor(value: Decimal) -> Decimal:
    return value.quantize(Q, rounding=ROUND_DOWN)


def _candles(start: datetime = START, *, gap_after_signal: bool = False) -> list[CandleData]:
    """Deterministic synthetic 4h candles producing one candidate trade.

    Bars 0..229 rise slowly to establish a positive SMA200 slope.  Bars
    230..239 drift higher, bar 240 is a pullback close, and bar 241 is a
    completed up-bar at least 4% below the prior 30-bar high (the signal).
    """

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
    if gap_after_signal:
        add(Decimal("131.2"), Decimal("131.8"), Decimal("130.5"), Decimal("131.5"))
        add(Decimal("120"), Decimal("120.5"), Decimal("118"), Decimal("119"))
        for _ in range(5):
            add(119, Decimal("119.5"), Decimal("118.5"), Decimal("119.2"))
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
def gap_candles() -> list[CandleData]:
    return _candles(gap_after_signal=True)


@pytest.fixture(scope="module")
def target_output(target_candles: list[CandleData]) -> dict[str, Any]:
    return evaluate_candles(target_candles, period_label="synthetic")


@pytest.fixture(scope="module")
def gap_output(gap_candles: list[CandleData]) -> dict[str, Any]:
    return evaluate_candles(gap_candles, period_label="synthetic")


def _trade(
    trade_id: int = 1,
    *,
    entry_timestamp: str = "2021-01-05T00:00:00+00:00",
    signal_bar_index: int = 1,
    entry_bar_index: int = 2,
    exit_bar_index: int = 5,
    entry_notional: str = "100.000000",
    entry_fee: str = "0.130000",
    exit_fee: str = "0.130000",
    fees: str = "0.260000",
    spread_cost: str = "0.100000",
    slippage_cost: str = "0.100000",
    impact_cost: str = "0.020000",
    total_cost: str = "0.480000",
    gross_pnl: str = "1.000000",
    net_pnl: str = "0.520000",
    planned_risk_amount: str = "10.000000",
    initial_risk_amount: str = "9.500000",
    effective_risk_at_entry_pct: str = "0.009500",
    realized_r: str = "0.052000",
    exit_reason: str = "target",
    exit_reference_price: str = "101.000000",
    initial_stop_trigger: str = "95.000000",
    initial_stop_fill: str = "94.280000",
    entry_reference_price: str = "100.000000",
    entry_price: str = "100.280000",
    entry_price_alias: str | None = None,
    exit_price: str = "100.720000",
    quantity: str = "1.000000",
    target_price: str = "102.000000",
    cap_binding: str = "risk",
) -> Trade:
    del entry_price_alias
    return Trade(
        trade_id=trade_id,
        signal_bar_index=signal_bar_index,
        entry_bar_index=entry_bar_index,
        exit_bar_index=exit_bar_index,
        signal_timestamp=entry_timestamp,
        entry_execution_timestamp=entry_timestamp,
        exit_signal_timestamp=entry_timestamp,
        exit_execution_timestamp=entry_timestamp,
        entry_reference_price=entry_reference_price,
        entry_price=entry_price,
        exit_reference_price=exit_reference_price,
        exit_price=exit_price,
        quantity=quantity,
        entry_notional=entry_notional,
        initial_stop_trigger=initial_stop_trigger,
        initial_stop_fill=initial_stop_fill,
        target_price=target_price,
        planned_risk_amount=planned_risk_amount,
        initial_risk_amount=initial_risk_amount,
        effective_risk_at_entry_pct=effective_risk_at_entry_pct,
        gross_pnl=gross_pnl,
        fees=fees,
        entry_fee=entry_fee,
        exit_fee=exit_fee,
        spread_cost=spread_cost,
        slippage_cost=slippage_cost,
        impact_cost=impact_cost,
        total_cost=total_cost,
        net_pnl=net_pnl,
        realized_r=realized_r,
        holding_bars=exit_bar_index - entry_bar_index,
        exit_reason=exit_reason,
        cap_binding=cap_binding,
    )


def _passing_metrics(**overrides: Any) -> GateMetrics:
    base = GateMetrics(
        trade_count=60,
        validation_trade_count=20,
        entry_quarter_count=8,
        gross_expectancy_bp=120.0,
        gross_expectancy_ci_low_bp=80.0,
        net_expectancy_r=0.5,
        net_expectancy_ci_low_r=0.2,
        net_expectancy_ci_high_r=0.8,
        portfolio_block_mean=0.001,
        portfolio_block_ci_low=0.0002,
        portfolio_block_ci_high=0.002,
        net_return_optimistic=0.30,
        net_return_base=0.20,
        net_return_conservative=0.05,
        max_drawdown=0.20,
        candidate_return=0.20,
        cash_return=0.0,
        exposure_matched_return=0.10,
        top1_gross_win_share=0.20,
        top3_gross_win_share=0.50,
        ex_top3_gross_win_share=0.50,
        ex_top3_net_pnl="100.000000",
        stability_pass=True,
        non_negative_fold_count=4,
        max_fold_net_pnl_share=0.30,
        cost_monotonic=True,
        risk_limits_ok=True,
        accounting_and_timing_integrity_ok=True,
    )
    return replace(base, **overrides)


def _gate_map(metrics: GateMetrics) -> dict[str, GateResult]:
    gates, _decision, _reason = build_gate_table(metrics, FROZEN_CONFIG)
    return {gate.gate_id: gate for gate in gates}


def test_frozen_configuration_and_cost_scenarios() -> None:
    assert FROZEN_CONFIG.validate() is None
    assert FROZEN_CONFIG.workers == 1
    assert FROZEN_CONFIG.ram_target_gb <= 4
    assert FROZEN_CONFIG.ram_hard_limit_gb <= 6
    assert FROZEN_CONFIG.historical_evaluation_enabled is False
    assert FROZEN_CONFIG.test_period_authorization_enabled is False
    assert FROZEN_CONFIG.bootstrap_resamples == 10000
    assert FROZEN_CONFIG.bootstrap_seed == 20240101
    assert FROZEN_CONFIG.sample_pass_min_total == 60
    assert FROZEN_CONFIG.sample_pass_min_validation == 20
    assert FROZEN_CONFIG.sample_pass_min_entry_quarters == 8
    assert FROZEN_CONFIG.gross_edge_floor_bp == Decimal("96")
    assert FROZEN_CONFIG.gross_ci_floor_bp == Decimal("50")
    assert FROZEN_CONFIG.max_drawdown == Decimal("0.40")
    assert FROZEN_CONFIG.max_top1_gross_win_share == Decimal("0.50")
    assert FROZEN_CONFIG.max_fold_net_pnl_share == Decimal("0.75")
    assert FROZEN_COST_SCENARIOS == {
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
    assert FROZEN_CONFIG_HASH == FROZEN_CONFIG.config_hash()
    assert len(FROZEN_CONFIG_HASH) == 64


def test_preregistration_hash_and_candidate_contract() -> None:
    prereg = Path("docs/research/stage3ap/preregistration.json")
    assert hashlib.sha256(prereg.read_bytes()).hexdigest() == PREREGISTRATION_SHA256
    assert PREREGISTRATION_SHA256 == (
        "a63a17f51c5ddd3c10c4380ba1fd61d13a2e03ba3a3358b5fdfc3922d995c484"
    )
    contract = verify_candidate_contract()
    assert contract["cost_scenarios_verified"] is True
    assert contract["strategy_id"] == "btcusdt_4h_trend_pullback_continuation_v1"
    assert contract["strategy_version"] == "1.0.0"
    for name, expected in FROZEN_COST_SCENARIOS.items():
        scenario = stage3as.execution.cost_scenario(name)
        assert str(scenario.round_trip_bp) == expected["round_trip_bp"]
        assert str((scenario.adverse_rate * Decimal("10000")).normalize()) == expected["adverse_bp"]
    with pytest.raises(ValueError):
        stage3as.execution.cost_scenario("unknown")


@pytest.mark.parametrize(
    "changes",
    [
        {"bootstrap_resamples": 9999},
        {"bootstrap_seed": 7},
        {"confidence_level": Decimal("0.90")},
        {"block_days": 14},
        {"block_sensitivity_days": (28,)},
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
        {"initial_equity": Decimal("0")},
        {"default_cost_scenario": "discount"},
    ],
)
def test_config_rejects_relaxation_or_unauthorized_changes(changes: dict[str, Any]) -> None:
    config = replace(FROZEN_CONFIG, **changes)
    with pytest.raises(ValueError):
        config.validate()


def test_period_and_calendar_boundaries() -> None:
    assert AUTHORIZED_PERIODS == frozenset({"development", "validation"})
    assert FORBIDDEN_PERIODS == frozenset({"quarantine", "test_untouched"})
    assert assert_period_authorized("development") == SPLITS["development"]
    assert assert_period_authorized("validation") == SPLITS["validation"]
    for forbidden in ("quarantine", "test_untouched", "all", "full_history"):
        with pytest.raises(ValueError):
            assert_period_authorized(forbidden)
    # Development/validation exact ranges are authorized; touching forbidden
    # calendar ranges or going outside the authorized envelope is rejected.
    assert_range_authorized(datetime(2021, 1, 1, tzinfo=UTC), datetime(2024, 1, 1, tzinfo=UTC))
    for start, end in [
        (datetime(2023, 12, 31, 20, tzinfo=UTC), datetime(2024, 1, 1, 4, tzinfo=UTC)),
        (datetime(2024, 6, 30, 20, tzinfo=UTC), datetime(2024, 7, 1, 4, tzinfo=UTC)),
        (datetime(2020, 12, 31, 20, tzinfo=UTC), datetime(2021, 1, 1, 4, tzinfo=UTC)),
        (datetime(2024, 1, 2, tzinfo=UTC), datetime(2024, 1, 3, tzinfo=UTC)),
        (datetime(2021, 1, 1), datetime(2021, 1, 2)),  # naive
        (datetime(2021, 1, 2, tzinfo=UTC), datetime(2021, 1, 1, tzinfo=UTC)),
    ]:
        with pytest.raises(ValueError):
            assert_range_authorized(start, end)
    # Non-UTC offsets are rejected even if the instant is in 2021.
    offset_start = datetime(2021, 1, 1, tzinfo=UTC).astimezone(ZoneInfo("Europe/Berlin"))
    with pytest.raises(ValueError):
        assert_range_authorized(offset_start, datetime(2021, 1, 2, tzinfo=UTC))


def test_candle_authorization_rejects_forbidden_ranges_and_wrong_labels(
    target_candles: list[CandleData],
) -> None:
    forbidden_start = datetime(2024, 1, 1, tzinfo=UTC)
    forbidden_candles = [
        candle.model_copy(
            update={
                "open_time": forbidden_start + H4 * index,
                "close_time": forbidden_start + H4 * (index + 1),
            }
        )
        for index, candle in enumerate(target_candles[:5])
    ]
    with pytest.raises(ValueError, match="forbidden"):
        assert_candles_authorized(forbidden_candles, period_label="synthetic")
    with pytest.raises(ValueError, match="forbidden"):
        assert_candles_authorized(forbidden_candles, period_label="quarantine")
    with pytest.raises(ValueError, match="forbidden"):
        assert_candles_authorized(target_candles, period_label="test_untouched")
    with pytest.raises(ValueError):
        assert_candles_authorized(target_candles, period_label="validation")
    with pytest.raises(ValueError):
        assert_candles_authorized([], period_label="synthetic")
    with pytest.raises(ValueError):
        assert_candles_authorized(target_candles, period_label="all")


def test_loader_rejects_forbidden_periods_before_any_file_access(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail_path(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("path resolution/file access must not occur")

    monkeypatch.setattr(stage3as_data, "resolve_repo_path", fail_path)
    for forbidden in ("quarantine", "test_untouched"):
        with pytest.raises(ValueError, match="forbidden"):
            load_authorized_candles(period=forbidden)
    with pytest.raises(ValueError):
        load_authorized_candles(period="all_periods")


def test_authorized_entrypoint_rejects_forbidden_before_loading(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail_load(**_kwargs: Any) -> Any:
        raise AssertionError("loader must not be called for forbidden period")

    monkeypatch.setattr(stage3as.harness, "load_authorized_candles", fail_load)
    for forbidden in ("quarantine", "test_untouched"):
        with pytest.raises(ValueError, match="forbidden"):
            run_authorized_evaluation(period=forbidden)
    # There is no all-period/default fallback function.
    assert not hasattr(stage3as, "run_all_periods")
    assert not hasattr(stage3as.harness, "run_all_periods")


def test_dataset_metadata_has_no_ohlcv_row_load() -> None:
    metadata = dataset_metadata()
    assert metadata["exists"] is True
    assert metadata["sha256_matches"] is True
    assert metadata["expected_sha256"] == DATASET_SHA256
    assert metadata["expected_fingerprint"] == DATASET_FINGERPRINT
    assert metadata["expected_total_bars"] == 12414
    assert metadata["ohlcv_rows_loaded"] is False
    manifest_entry = metadata["manifest_entry"]
    assert manifest_entry is not None
    assert manifest_entry["bars"] == 12414
    assert manifest_entry["gap_count"] == 0
    assert manifest_entry["sha256"] == DATASET_SHA256


def test_candle_validation_rejects_malformed_and_gapped_synthetic_inputs(
    target_candles: list[CandleData],
) -> None:
    validate_evaluation_candles(target_candles, period_label="synthetic")
    bad_closed = list(target_candles)
    bad_closed[10] = bad_closed[10].model_copy(update={"is_closed": False})
    with pytest.raises(ValueError, match="not closed"):
        validate_evaluation_candles(bad_closed, period_label="synthetic")
    gapped = target_candles[:50] + target_candles[51:]
    with pytest.raises(ValueError, match="missing 4h bar"):
        validate_evaluation_candles(gapped, period_label="synthetic")
    unordered = list(reversed(target_candles))
    with pytest.raises(ValueError, match="out of order"):
        validate_evaluation_candles(unordered, period_label="synthetic")
    bad_ohl = list(target_candles)
    bad_ohl[10] = bad_ohl[10].model_copy(update={"high": bad_ohl[10].low - Decimal("1")})
    with pytest.raises(ValueError):
        validate_evaluation_candles(bad_ohl, period_label="synthetic")
    with pytest.raises(ValueError, match="insufficient warm-up"):
        validate_evaluation_candles(target_candles[:100], period_label="synthetic")


def test_no_lookahead_signal_is_unchanged_by_future_mutation(
    target_candles: list[CandleData],
) -> None:
    adapter = FrozenCandidateAdapter()
    signal = adapter.signal(target_candles, 241)
    assert signal is not None
    assert signal.signal_bar_index == 241
    prefix = target_candles[:242]
    assert adapter.signal(prefix, 241) == signal
    mutated = list(target_candles)
    for index in range(242, len(mutated)):
        bar = mutated[index]
        mutated[index] = bar.model_copy(
            update={
                "open": Decimal("1"),
                "high": Decimal("2"),
                "low": Decimal("0.5"),
                "close": Decimal("1.5"),
            }
        )
    assert adapter.signal(mutated, 241) == signal
    # Signal bars are visible only after completion; changing bar 241 itself
    # may change the signal, but no later bar can.
    later_prefix = target_candles[:241]
    assert adapter.signal(later_prefix, 241) is None


def test_evaluate_candles_rejects_forbidden_and_bad_primary_cost(
    target_candles: list[CandleData],
) -> None:
    with pytest.raises(ValueError, match="forbidden"):
        evaluate_candles(target_candles, period_label="quarantine")
    forbidden_start = datetime(2024, 1, 1, tzinfo=UTC)
    forbidden = [
        candle.model_copy(
            update={
                "open_time": forbidden_start + H4 * index,
                "close_time": forbidden_start + H4 * (index + 1),
            }
        )
        for index, candle in enumerate(target_candles)
    ]
    with pytest.raises(ValueError, match="forbidden"):
        evaluate_candles(forbidden, period_label="synthetic")
    with pytest.raises(ValueError, match="primary statistical scenario"):
        evaluate_candles(
            target_candles, period_label="synthetic", cost_scenario_name="conservative"
        )


def test_evaluate_synthetic_fixture_is_deterministic_and_complete(
    target_candles: list[CandleData],
    target_output: dict[str, Any],
) -> None:
    output = target_output
    repeated = evaluate_candles(target_candles, period_label="synthetic")
    assert output == repeated
    assert output["harness_version"] == "1.0.0"
    assert output["strategy_id"] == "btcusdt_4h_trend_pullback_continuation_v1"
    assert output["preregistration_sha256"] == PREREGISTRATION_SHA256
    assert output["config_hash"] == FROZEN_CONFIG_HASH
    assert output["cost_scenario"] == "base"
    assert output["period"] == {
        "label": "synthetic",
        "start": target_candles[0].open_time.isoformat(),
        "end_exclusive": (target_candles[-1].open_time + H4).isoformat(),
        "bars_processed": len(target_candles),
        "authorized_historical_period": False,
        "test_period_touched": False,
        "quarantine_touched": False,
    }
    assert output["candidate"]["trade_count"] == 1
    assert output["candidate"]["reconciliation_ok"] is True
    # Four independent gates G1..G14, each with the required machine-readable fields.
    gates = output["gates"]
    assert [gate["gate_id"] for gate in gates] == [f"G{i}" for i in range(1, 15)]
    for gate in gates:
        assert set(gate) == {
            "gate_id",
            "description",
            "required_threshold",
            "observed_value",
            "status",
            "explanation",
        }
        assert gate["status"] in {"PASS", "FAIL", "INCONCLUSIVE"}
        assert gate["description"]
        assert gate["required_threshold"]
        assert gate["explanation"]
    # Insufficient sample must never PASS overall.
    assert output["decision"] == "INCONCLUSIVE"
    # All three frozen cost scenarios were executed and audited.
    assert set(output["statistics"]["cost_sensitivity"]["returns"]) == set(COST_ORDER)
    assert output["statistics"]["cost_sensitivity"]["monotonic_non_increasing"] is True
    returns = output["statistics"]["cost_sensitivity"]["returns"]
    assert returns["optimistic"] >= returns["base"] >= returns["conservative"]
    assert set(output["ledger_audit"]["by_scenario"]) == set(COST_ORDER)
    assert all(audit["ok"] for audit in output["ledger_audit"]["by_scenario"].values())
    assert output["ledger_audit"]["base"]["ok"] is True
    assert output["benchmarks"]["cash"]["total_return"] == 0.0
    assert "buy_and_hold_full" in output["benchmarks"]
    assert "buy_and_hold_risk_matched" in output["benchmarks"]
    assert "buy_and_hold_exposure_matched" in output["benchmarks"]
    assert len(output["regime_analysis"]["by_calendar_half_year"]) == 1
    assert output["regime_analysis"]["by_calendar_half_year"]["2021-H1"]["trade_count"] == 1


def test_gap_stop_and_end_of_fixture_ledger_are_reported(
    target_candles: list[CandleData],
    gap_output: dict[str, Any],
) -> None:
    gap = gap_output["gap_stop_report"]
    assert gap["gap_through_stop_count"] == 1
    assert gap["normal_stop_loss_count"] == 0
    assert gap["all_stop_loss_count"] == 1
    assert gap["gap_through_stop_mean_realized_r"] is not None
    assert gap["gap_through_stop_worst_realized_r"] is not None
    assert gap_output["ledger_audit"]["base"]["ok"] is True
    # Base fixture has a target exit, not a gap stop.
    assert (
        gap_stop_report(run_backtest(target_candles, costs=BASE_COSTS))["gap_through_stop_count"]
        == 0
    )


def test_evaluate_output_ledger_corruption_is_detected() -> None:
    candles = _candles()
    result = run_backtest(candles, costs=BASE_COSTS)
    assert ledger_integrity(result, candles, BASE_COSTS)["ok"] is True
    trade = result.trades[0]

    corrupted_trade_cases = {
        "net": replace(trade, net_pnl="999.000000"),
        "entry_fill": replace(trade, entry_price="1.000000"),
        "fee": replace(trade, entry_fee="9.000000"),
        "negative_component": replace(trade, spread_cost="-1.000000"),
        "timestamp": replace(trade, entry_execution_timestamp="2021-01-01T00:00:00+00:00"),
        "latency": replace(trade, entry_bar_index=trade.signal_bar_index),
        "exit_reason": replace(trade, exit_reason="mystery"),
    }
    for label, corrupted in corrupted_trade_cases.items():
        bad_result = replace(result, trades=(corrupted,))
        audit = ledger_integrity(bad_result, candles, BASE_COSTS)
        assert audit["ok"] is False, label
        assert audit["errors"], label
    # Optimistic impact must be exactly zero; changing it must fail.
    optimistic = run_backtest(candles, costs=stage3as.execution.cost_scenario("optimistic"))
    assert (
        ledger_integrity(optimistic, candles, stage3as.execution.cost_scenario("optimistic"))["ok"]
        is True
    )
    bad_impact = replace(
        optimistic,
        trades=(replace(optimistic.trades[0], impact_cost="0.100000"),),
    )
    audit = ledger_integrity(bad_impact, candles, stage3as.execution.cost_scenario("optimistic"))
    assert audit["ok"] is False
    assert any("zero-impact" in error for error in audit["errors"])
    # Corrupted final equity / reconciliation is detected.
    bad_final = replace(result, final_equity="1.000000", reconciliation_ok=False)
    assert ledger_integrity(bad_final, candles, BASE_COSTS)["ok"] is False


def test_ledger_integrity_replays_cash_and_marks() -> None:
    candles = _candles()
    result = run_backtest(candles, costs=BASE_COSTS)
    audit = ledger_integrity(result, candles, BASE_COSTS)
    assert audit["ok"] is True
    assert audit["fills_verified"] is True
    assert audit["fees_verified"] is True
    assert audit["timestamps_verified"] is True
    assert audit["ledger_identities_verified"] is True
    # Independent replay of the single trade's cash and final equity.
    trade = result.trades[0]
    entry_cash = (
        _q(Decimal(result.initial_equity)) - dec(trade.entry_notional) - dec(trade.entry_fee)
    )
    final_cash = entry_cash + _q(dec(trade.quantity) * dec(trade.exit_price)) - dec(trade.exit_fee)
    assert final_cash == dec(result.final_equity)
    assert _q(Decimal(result.initial_equity) + dec(trade.net_pnl)) == dec(result.final_equity)


def test_verify_cost_monotonicity_detects_inversion() -> None:
    candles = _candles()
    scenarios = {
        name: run_backtest(candles, costs=stage3as.execution.cost_scenario(name))
        for name in COST_ORDER
    }
    report = verify_cost_monotonicity(scenarios, Decimal("1000"))
    assert report["monotonic_non_increasing"] is True
    inverted = dict(scenarios)
    inverted["base"] = replace(
        scenarios["optimistic"],
        final_equity=str(_q(dec(scenarios["optimistic"].final_equity) + 1)),
    )
    assert verify_cost_monotonicity(inverted, Decimal("1000"))["monotonic_non_increasing"] is False


def test_trade_statistics_independent_expected_values() -> None:
    trades = [
        _trade(
            1,
            entry_timestamp="2021-01-05T00:00:00+00:00",
            entry_notional="1000.000000",
            planned_risk_amount="100.000000",
            gross_pnl="100.000000",
            net_pnl="80.000000",
            entry_fee="5.000000",
            exit_fee="5.000000",
            fees="10.000000",
            spread_cost="4.000000",
            slippage_cost="4.000000",
            impact_cost="2.000000",
            total_cost="20.000000",
        ),
        _trade(
            2,
            entry_timestamp="2021-04-10T00:00:00+00:00",
            entry_notional="1000.000000",
            planned_risk_amount="50.000000",
            gross_pnl="40.000000",
            net_pnl="10.000000",
            entry_fee="10.000000",
            exit_fee="10.000000",
            fees="20.000000",
            spread_cost="5.000000",
            slippage_cost="5.000000",
            impact_cost="0.000000",
            total_cost="30.000000",
        ),
        _trade(
            3,
            entry_timestamp="2021-07-10T00:00:00+00:00",
            entry_notional="2000.000000",
            planned_risk_amount="100.000000",
            gross_pnl="-20.000000",
            net_pnl="-40.000000",
            entry_fee="2.000000",
            exit_fee="3.000000",
            fees="5.000000",
            spread_cost="5.000000",
            slippage_cost="5.000000",
            impact_cost="5.000000",
            total_cost="20.000000",
        ),
        _trade(
            4,
            entry_timestamp="2021-07-11T00:00:00+00:00",
            entry_notional="1000.000000",
            planned_risk_amount="100.000000",
            gross_pnl="30.000000",
            net_pnl="0.000000",
            entry_fee="4.000000",
            exit_fee="6.000000",
            fees="10.000000",
            spread_cost="5.000000",
            slippage_cost="5.000000",
            impact_cost="10.000000",
            total_cost="30.000000",
        ),
    ]
    stats = trade_statistics(trades, FROZEN_CONFIG)
    assert stats["trade_count"] == 4
    assert stats["entry_quarter_count"] == 3
    assert stats["entry_quarters"] == ["2021-Q1", "2021-Q2", "2021-Q3"]
    assert stats["gross_expectancy_bp"] == pytest.approx(400.0)
    assert stats["net_expectancy_r"] == pytest.approx(0.15)
    assert stats["gross_expectancy_ci_low_bp"] is not None
    assert stats["gross_expectancy_ci_high_bp"] is not None
    assert stats["net_expectancy_ci_low_r"] is not None
    assert stats["net_expectancy_ci_high_r"] is not None
    assert stats["top1_gross_win_trade_id"] == 1
    assert stats["top3_gross_win_trade_ids"] == [1, 2, 4]
    assert stats["top1_gross_win_share"] == pytest.approx(100 / 170)
    assert stats["top3_gross_win_share"] == pytest.approx(1.0)
    assert stats["ex_top3_gross_win_share"] == pytest.approx(0.0)
    assert stats["ex_top3_net_pnl"] == "-40.000000"
    assert stats["total_gross_wins"] == "170.000000"
    assert stats["win_rate"] == pytest.approx(0.5)
    assert stats["total_net_pnl"] == "50.000000"
    assert stats["total_gross_pnl_before_costs"] == "150.000000"
    assert stats["total_fees"] == "45.000000"
    assert stats["total_spread_cost"] == "19.000000"
    assert stats["total_slippage_cost"] == "19.000000"
    assert stats["total_impact_cost"] == "17.000000"
    assert stats["total_cost"] == "100.000000"
    assert stats["planned_risk_sum"] == "350.000000"
    empty = trade_statistics([], FROZEN_CONFIG)
    assert empty["trade_count"] == 0
    assert empty["gross_expectancy_bp"] is None


def _reference_stationary(
    values: list[float], block: int, resamples: int, seed: int
) -> dict[str, float | None]:
    if not values:
        return {"mean": None, "low": None, "high": None}
    mean = sum(values) / len(values)
    n = len(values)
    if n < 2:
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
    index = (len(means) - 1) * 0.025
    lo_i, hi_i = int(index), min(int(index) + 1, len(means) - 1)
    lo_w = index - lo_i
    low = means[lo_i] * (1 - lo_w) + means[hi_i] * lo_w
    index2 = (len(means) - 1) * 0.975
    lo2, hi2 = int(index2), min(int(index2) + 1, len(means) - 1)
    hi_w = index2 - lo2
    high = means[lo2] * (1 - hi_w) + means[hi2] * hi_w
    return {"mean": mean, "low": low, "high": high}


def _reference_cluster(
    values: list[float], clusters: list[str], resamples: int, seed: int
) -> dict[str, float | None]:
    mean = sum(values) / len(values)
    groups: dict[str, list[float]] = {}
    for value, cluster in zip(values, clusters, strict=True):
        groups.setdefault(cluster, []).append(value)
    keys = sorted(groups)
    if len(keys) < 2:
        return {"mean": mean, "low": None, "high": None}
    rng = random.Random(seed)
    means: list[float] = []
    for _ in range(resamples):
        sample: list[float] = []
        for _ in range(len(keys)):
            sample.extend(groups[keys[rng.randrange(len(keys))]])
        means.append(sum(sample) / len(sample))
    means.sort()
    index = (len(means) - 1) * 0.025
    lo_i, hi_i = int(index), min(int(index) + 1, len(means) - 1)
    lo_w = index - lo_i
    low = means[lo_i] * (1 - lo_w) + means[hi_i] * lo_w
    index2 = (len(means) - 1) * 0.975
    lo2, hi2 = int(index2), min(int(index2) + 1, len(means) - 1)
    hi_w = index2 - lo2
    high = means[lo2] * (1 - hi_w) + means[hi2] * hi_w
    return {"mean": mean, "low": low, "high": high}


def test_bootstrap_algorithms_match_independent_reference() -> None:
    values = [0.01, -0.005, 0.02, 0.0, 0.015, -0.01, 0.004, 0.012, -0.002, 0.006]
    expected = _reference_stationary(values, 3, 200, 20240101)
    actual = stationary_block_bootstrap_ci(values, block_length=3, resamples=200, seed=20240101)
    assert actual == expected
    assert actual["low"] is not None and actual["high"] is not None
    assert actual["mean"] == pytest.approx(sum(values) / len(values))
    assert (
        stationary_block_bootstrap_ci(values, block_length=3, resamples=200, seed=20240101)
        == actual
    )
    assert stationary_block_bootstrap_ci([], block_length=3, resamples=200, seed=1) == {
        "mean": None,
        "low": None,
        "high": None,
    }
    assert stationary_block_bootstrap_ci([0.1], block_length=3, resamples=200, seed=1) == {
        "mean": 0.1,
        "low": None,
        "high": None,
    }

    clusters = ["Q1", "Q1", "Q2", "Q2", "Q3", "Q3"]
    cluster_values = [1.0, 2.0, -0.5, 0.5, 0.2, 0.1]
    expected_cluster = _reference_cluster(cluster_values, clusters, 200, 20240101)
    actual_cluster = cluster_bootstrap_ci(cluster_values, clusters, resamples=200, seed=20240101)
    assert actual_cluster == expected_cluster
    assert cluster_bootstrap_ci([1.0, 2.0], ["Q1", "Q1"], resamples=200, seed=1) == {
        "mean": 1.5,
        "low": None,
        "high": None,
    }


def test_fold_stability_independent_expected_values() -> None:
    config = FROZEN_CONFIG
    passed = fold_statistics(
        [
            (5, Decimal("20")),
            (30, Decimal("10")),
            (60, Decimal("5")),
            (90, Decimal("5")),
        ],
        total_bars=100,
        config=config,
    )
    assert passed["fold_boundaries"] == [0, 25, 50, 75, 100]
    assert passed["fold_net_pnl"] == [
        "20.000000",
        "10.000000",
        "5.000000",
        "5.000000",
    ]
    assert passed["fold_net_pnl_shares"] == pytest.approx([0.5, 0.25, 0.125, 0.125])
    assert passed["total_net_pnl"] == "40.000000"
    assert passed["non_negative_fold_count"] == 4
    assert passed["max_fold_net_pnl_share"] == pytest.approx(0.5)
    assert passed["stability_pass"] is True
    concentrated = fold_statistics(
        [
            (5, Decimal("80")),
            (30, Decimal("5")),
            (60, Decimal("-5")),
            (90, Decimal("0")),
        ],
        total_bars=100,
        config=config,
    )
    assert concentrated["max_fold_net_pnl_share"] == pytest.approx(1.0)
    assert concentrated["stability_pass"] is False
    few_non_negative = fold_statistics(
        [
            (5, Decimal("30")),
            (30, Decimal("-10")),
            (60, Decimal("-5")),
            (90, Decimal("-5")),
        ],
        total_bars=100,
        config=config,
    )
    assert few_non_negative["total_net_pnl"] == "10.000000"
    assert few_non_negative["non_negative_fold_count"] == 1
    assert few_non_negative["stability_pass"] is False
    non_positive_total = fold_statistics(
        [
            (5, Decimal("-10")),
            (30, Decimal("-5")),
            (60, Decimal("0")),
            (90, Decimal("0")),
        ],
        total_bars=100,
        config=config,
    )
    assert non_positive_total["total_net_pnl"] == "-15.000000"
    assert non_positive_total["stability_pass"] is False
    assert non_positive_total["fold_net_pnl_shares"] is None
    with pytest.raises(ValueError):
        fold_statistics([(100, Decimal("1"))], total_bars=100, config=config)


def test_gap_stop_report_classifies_gap_versus_normal_stops() -> None:
    trades = (
        _trade(
            1,
            exit_reason="stop_loss",
            exit_reference_price="99.000000",
            initial_stop_trigger="100.000000",
            net_pnl="-2.000000",
            initial_risk_amount="1.000000",
            realized_r="-2.000000",
        ),
        _trade(
            2,
            exit_reason="stop_loss",
            exit_reference_price="100.000000",
            initial_stop_trigger="100.000000",
            net_pnl="-1.200000",
            initial_risk_amount="1.000000",
            realized_r="-1.200000",
        ),
        _trade(3, exit_reason="target", net_pnl="3.000000", realized_r="3.000000"),
    )
    result = RunResult(
        strategy_id="x",
        strategy_version="1.0.0",
        preregistration_sha256="h",
        cost_scenario={},
        initial_equity="1000.000000",
        final_equity="999.800000",
        net_pnl_sum="-0.200000",
        reconciliation_ok=True,
        reconciliation_residual="0.000000",
        trades=trades,
        events=(),
        equity_curve=(),
        bars_processed=10,
        start="",
        end="",
    )
    report = gap_stop_report(result)
    assert report["gap_through_stop_count"] == 1
    assert report["gap_through_stop_trade_ids"] == [1]
    assert report["gap_through_stop_net_pnl"] == "-2.000000"
    assert report["gap_through_stop_loss_beyond_initial_risk"] == "1.000000"
    assert report["gap_through_stop_mean_realized_r"] == pytest.approx(-2.0)
    assert report["gap_through_stop_worst_realized_r"] == pytest.approx(-2.0)
    assert report["normal_stop_loss_count"] == 1
    assert report["normal_stop_loss_trade_ids"] == [2]
    assert report["normal_stop_loss_net_pnl"] == "-1.200000"
    assert report["all_stop_loss_count"] == 2


def test_daily_curve_returns_and_drawdown_independent_values() -> None:
    candles = _candles()[:7]
    equity_values = [
        "1000.000000",
        "1010.000000",
        "990.000000",
        "1020.000000",
        "1020.000000",
        "1000.000000",
        "1005.000000",
    ]
    curve = [
        {
            "timestamp": candles[i].close_time.isoformat(),
            "cash": "1000.000000",
            "position_value": "0.000000",
            "equity": equity_values[i],
        }
        for i in range(7)
    ]
    result = RunResult(
        strategy_id="x",
        strategy_version="1.0.0",
        preregistration_sha256="h",
        cost_scenario={},
        initial_equity="1000.000000",
        final_equity="1000.000000",
        net_pnl_sum="0.000000",
        reconciliation_ok=True,
        reconciliation_residual="0.000000",
        trades=(),
        events=(),
        equity_curve=tuple(curve),
        bars_processed=7,
        start="",
        end="",
    )
    daily = daily_equity_curve(result, candles)
    assert len(daily) == 2
    assert daily[0]["date"] == "2021-01-01"
    # Last bar of UTC day 2021-01-01 is index 5 (00:00, 04:00, ..., 20:00 open).
    assert daily[0]["equity"] == "1000.000000"
    assert daily[1]["date"] == "2021-01-02"
    assert daily[1]["equity"] == "1005.000000"
    # With two days the return is independently (1005-1000)/1000 = 0.005.
    assert daily_returns(daily) == pytest.approx([0.005])
    # Full 6-bar curve has five returns; independently calculated.
    returns = [(Decimal(b) - Decimal(a)) / Decimal(a) for a, b in itertools.pairwise(equity_values)]
    curve2 = daily_equity_curve(
        replace(
            result,
            equity_curve=tuple(
                {
                    **row,
                    "timestamp": candles[i].close_time.isoformat(),
                }
                for i, row in enumerate(curve)
            ),
        ),
        candles,
    )
    assert len(curve2) == 2
    assert returns[0] == Decimal("0.01")
    assert max_drawdown(Decimal("1000"), result) == pytest.approx(20 / 1010)


def test_exposure_benchmark_and_risk_limit_checks_independent() -> None:
    candles = _candles()
    result = run_backtest(candles, costs=BASE_COSTS)
    trade = result.trades[0]
    exposure = exposure_metrics(result)
    # Independently compute bar-weighted deployed notional utilization.
    active_bars = max(1, trade.exit_bar_index - trade.entry_bar_index + 1)
    expected_util = min(
        Decimal("1"),
        dec(trade.entry_notional)
        * Decimal(active_bars)
        / (Decimal("1000") * Decimal(len(candles))),
    )
    assert exposure["bar_weighted_capital_utilization"] == expected_util
    expected_entry_frac = dec(trade.entry_notional) / (
        dec(trade.planned_risk_amount) / Decimal("0.01")
    )
    assert exposure["max_entry_notional_fraction"] == expected_entry_frac
    benchmarks = build_benchmarks(
        candles=candles,
        costs=BASE_COSTS,
        initial_equity=Decimal("1000"),
        candidate_result=result,
    )
    matched = benchmarks["buy_and_hold_risk_matched"]
    assert matched["exposure_fraction"] == pytest.approx(float(expected_util))
    assert benchmarks["buy_and_hold_exposure_matched"]["total_return"] == matched["total_return"]

    # Independent benchmark arithmetic for a fixed exposure fraction.
    raw_entry = candles[0].open
    entry_fill = _q(raw_entry * (Decimal("1") + BASE_COSTS.adverse_rate))
    allocated = Decimal("1000") * Decimal("0.25")
    quantity = _floor(allocated / (entry_fill * (Decimal("1") + BASE_COSTS.fee_rate)))
    entry_notional = _q(quantity * entry_fill)
    entry_fee = _q(entry_notional * BASE_COSTS.fee_rate)
    cash = Decimal("1000") - entry_notional - entry_fee
    raw_exit = candles[-1].close
    exit_fill = _q(raw_exit * (Decimal("1") - BASE_COSTS.adverse_rate))
    exit_notional = _q(quantity * exit_fill)
    exit_fee = _q(exit_notional * BASE_COSTS.fee_rate)
    final_equity = _q(cash + exit_notional - exit_fee)
    benchmark = benchmark_buy_and_hold(
        candles=candles,
        costs=BASE_COSTS,
        initial_equity=Decimal("1000"),
        exposure_fraction=Decimal("0.25"),
        name="manual",
    )
    assert benchmark["entry_fill"] == str(entry_fill)
    assert benchmark["quantity"] == str(quantity)
    assert benchmark["entry_notional"] == str(entry_notional)
    assert benchmark["entry_fee"] == str(entry_fee)
    assert benchmark["exit_notional"] == str(exit_notional)
    assert benchmark["final_equity"] == str(final_equity)
    zero = benchmark_buy_and_hold(
        candles=candles,
        costs=BASE_COSTS,
        initial_equity=Decimal("1000"),
        exposure_fraction=Decimal("0"),
        name="zero",
    )
    assert zero["final_equity"] == "1000.000000"
    assert zero["total_return"] == 0.0

    valid = _trade(
        planned_risk_amount="10.000000",
        entry_notional="500.000000",
        entry_fee="0.650000",
        initial_risk_amount="10.000000",
        effective_risk_at_entry_pct="0.010000",
        entry_bar_index=2,
        exit_bar_index=5,
    )
    assert risk_limits_ok([valid], FROZEN_CONFIG) is True
    assert risk_limits_ok([replace(valid, entry_notional="500.000002")], FROZEN_CONFIG) is False
    assert risk_limits_ok([replace(valid, initial_risk_amount="10.000010")], FROZEN_CONFIG) is False
    assert (
        risk_limits_ok([replace(valid, effective_risk_at_entry_pct="0.010010")], FROZEN_CONFIG)
        is False
    )
    second = replace(
        valid,
        trade_id=2,
        entry_bar_index=5,
        exit_bar_index=8,
        signal_bar_index=4,
    )
    assert risk_limits_ok([valid, second], FROZEN_CONFIG) is False
    second_ok = replace(second, entry_bar_index=6, signal_bar_index=5, exit_bar_index=9)
    assert risk_limits_ok([valid, second_ok], FROZEN_CONFIG) is True


def test_gate_table_passes_only_when_all_fourteen_pass() -> None:
    metrics = _passing_metrics()
    gates, decision, reason = build_gate_table(metrics, FROZEN_CONFIG)
    assert [gate.gate_id for gate in gates] == [f"G{i}" for i in range(1, 15)]
    assert all(gate.status == "PASS" for gate in gates)
    assert decision == "PASS"
    assert "All G1-G14" in reason
    for gate in gates:
        assert gate.description and gate.required_threshold and gate.explanation


@pytest.mark.parametrize(
    ("overrides", "expected_status"),
    [
        ({"trade_count": 60, "validation_trade_count": 20, "entry_quarter_count": 8}, "PASS"),
        ({"trade_count": 59}, "INCONCLUSIVE"),
        ({"trade_count": 40}, "INCONCLUSIVE"),
        ({"trade_count": 39}, "INCONCLUSIVE"),
        ({"trade_count": 0}, "INCONCLUSIVE"),
        ({"validation_trade_count": 19}, "INCONCLUSIVE"),
        ({"validation_trade_count": 15}, "INCONCLUSIVE"),
        ({"validation_trade_count": 14}, "INCONCLUSIVE"),
        ({"validation_trade_count": 0}, "INCONCLUSIVE"),
        ({"entry_quarter_count": 7}, "INCONCLUSIVE"),
        ({"entry_quarter_count": 0}, "INCONCLUSIVE"),
        ({"trade_count": None}, "INCONCLUSIVE"),
        ({"validation_trade_count": None}, "INCONCLUSIVE"),
        ({"entry_quarter_count": None}, "INCONCLUSIVE"),
    ],
)
def test_g2_sample_size_never_passes_below_floors(
    overrides: dict[str, Any], expected_status: str
) -> None:
    metrics = _passing_metrics(**overrides)
    gates = _gate_map(metrics)
    assert gates["G2"].status == expected_status
    _all, decision, _reason = build_gate_table(metrics, FROZEN_CONFIG)
    assert decision == ("PASS" if expected_status == "PASS" else "INCONCLUSIVE")


def test_g1_to_g14_individual_threshold_boundaries() -> None:
    def status(**overrides: Any) -> str:
        return _gate_map(_passing_metrics(**overrides))["G1"].status

    assert status() == "PASS"
    assert status(accounting_and_timing_integrity_ok=False) == "FAIL"
    assert status(accounting_and_timing_integrity_ok=None) == "INCONCLUSIVE"

    assert _gate_map(_passing_metrics(gross_expectancy_bp=96.0))["G3"].status == "PASS"
    assert _gate_map(_passing_metrics(gross_expectancy_bp=95.9999))["G3"].status == "FAIL"
    assert _gate_map(_passing_metrics(gross_expectancy_bp=None))["G3"].status == "INCONCLUSIVE"

    assert _gate_map(_passing_metrics(gross_expectancy_ci_low_bp=50.0001))["G4"].status == "PASS"
    assert _gate_map(_passing_metrics(gross_expectancy_ci_low_bp=50.0))["G4"].status == "FAIL"
    assert (
        _gate_map(_passing_metrics(gross_expectancy_ci_low_bp=None))["G4"].status == "INCONCLUSIVE"
    )

    g5 = _gate_map(_passing_metrics(net_expectancy_r=0.0))
    assert g5["G5"].status == "FAIL"
    g5_low = _gate_map(_passing_metrics(net_expectancy_ci_low_r=0.0))
    assert g5_low["G5"].status == "FAIL"
    g5_missing = _gate_map(_passing_metrics(net_expectancy_ci_low_r=None))
    assert g5_missing["G5"].status == "INCONCLUSIVE"

    for overrides in (
        {"net_return_base": 0.0},
        {"net_return_base": -0.01},
        {"net_return_conservative": 0.0},
        {"net_return_conservative": -0.01},
        {"net_return_base": None},
        {"net_return_conservative": None},
    ):
        assert _gate_map(_passing_metrics(**overrides))["G6"].status in {
            "FAIL",
            "INCONCLUSIVE",
        }
    assert _gate_map(_passing_metrics(net_return_base=None))["G6"].status == "INCONCLUSIVE"

    assert _gate_map(_passing_metrics(max_drawdown=0.40))["G7"].status == "PASS"
    assert _gate_map(_passing_metrics(max_drawdown=0.400001))["G7"].status == "FAIL"
    assert _gate_map(_passing_metrics(max_drawdown=None))["G7"].status == "INCONCLUSIVE"

    assert _gate_map(_passing_metrics(risk_limits_ok=False))["G8"].status == "FAIL"
    assert _gate_map(_passing_metrics(risk_limits_ok=None))["G8"].status == "INCONCLUSIVE"

    assert (
        _gate_map(
            _passing_metrics(candidate_return=0.2, cash_return=0.0, exposure_matched_return=0.1)
        )["G9"].status
        == "PASS"
    )
    assert (
        _gate_map(
            _passing_metrics(candidate_return=0.2, cash_return=0.2, exposure_matched_return=0.1)
        )["G9"].status
        == "FAIL"
    )
    assert (
        _gate_map(
            _passing_metrics(candidate_return=0.2, cash_return=0.0, exposure_matched_return=0.2)
        )["G9"].status
        == "FAIL"
    )
    assert _gate_map(_passing_metrics(exposure_matched_return=None))["G9"].status == "INCONCLUSIVE"

    assert _gate_map(_passing_metrics())["G10"].status == "PASS"
    disagree = _gate_map(_passing_metrics(net_expectancy_ci_low_r=-0.1))
    assert disagree["G10"].status == "INCONCLUSIVE"
    sign_disagree = _gate_map(_passing_metrics(net_expectancy_r=-0.5))
    assert sign_disagree["G10"].status == "INCONCLUSIVE"
    missing_boot = _gate_map(_passing_metrics(portfolio_block_ci_low=None))
    assert missing_boot["G10"].status == "INCONCLUSIVE"

    assert _gate_map(_passing_metrics(top1_gross_win_share=0.50))["G11"].status == "PASS"
    assert _gate_map(_passing_metrics(top1_gross_win_share=0.500001))["G11"].status == "FAIL"
    assert _gate_map(_passing_metrics(top1_gross_win_share=None))["G11"].status == "INCONCLUSIVE"

    assert _gate_map(_passing_metrics(stability_pass=False))["G12"].status == "FAIL"
    assert _gate_map(_passing_metrics(stability_pass=None))["G12"].status == "INCONCLUSIVE"

    assert _gate_map(_passing_metrics(cost_monotonic=False))["G13"].status == "FAIL"
    assert _gate_map(_passing_metrics(cost_monotonic=None))["G13"].status == "INCONCLUSIVE"

    assert (
        _gate_map(_passing_metrics(accounting_and_timing_integrity_ok=False))["G14"].status
        == "FAIL"
    )
    assert (
        _gate_map(_passing_metrics(accounting_and_timing_integrity_ok=None))["G14"].status
        == "INCONCLUSIVE"
    )


def test_overall_decision_precedence() -> None:
    sample_short = _passing_metrics(trade_count=30)
    _gates, decision, reason = build_gate_table(sample_short, FROZEN_CONFIG)
    assert decision == "INCONCLUSIVE"
    assert "sample-size" in reason.lower() or "insufficient sample" in reason.lower()
    failed = _passing_metrics(max_drawdown=0.60)
    _gates, decision, _reason = build_gate_table(failed, FROZEN_CONFIG)
    assert decision == "FAIL"
    dependence = _passing_metrics(portfolio_block_ci_low=-0.0005)
    _gates, decision, _reason = build_gate_table(dependence, FROZEN_CONFIG)
    assert decision == "INCONCLUSIVE"
    integrity = _passing_metrics(accounting_and_timing_integrity_ok=False)
    _gates, decision, _reason = build_gate_table(integrity, FROZEN_CONFIG)
    assert decision == "FAIL"


def test_portfolio_bootstraps_report_primary_and_sensitivities() -> None:
    output = evaluate_candles(_candles(), period_label="synthetic")
    portfolio = output["statistics"]["portfolio_bootstraps"]
    assert portfolio["primary_block_days"] == 28
    assert portfolio["sensitivity_days"] == [14, 28, 56]
    assert set(portfolio["by_days"]) == {"14", "28", "56"}
    assert portfolio["daily_return_count"] == len(output["daily_equity_curve"]) - 1
    assert portfolio["by_days"]["28"] == portfolio["primary"]


def _artifact_with_period_label(output: dict[str, Any], label: str) -> dict[str, Any]:
    result = copy.deepcopy(output)
    result["period"]["label"] = label
    return result


def _freeze_period_artifact(output: dict[str, Any], *, label: str) -> dict[str, Any]:
    """Rebase a synthetic evaluation artifact onto a frozen authorized split.

    Keeps the evaluated bars/trades/events intact but aligns all timestamps and
    period metadata with the frozen Stage 3AP split boundaries so the artifact
    exercises the Stage 3AW artifact trust boundary as a valid fixture.
    """
    result = copy.deepcopy(output)
    start, end_exclusive = SPLITS[label]
    bars = {"development": 4380, "validation": 2190}[label]
    result["period"].update(
        {
            "label": label,
            "start": start.isoformat(),
            "end_exclusive": end_exclusive.isoformat(),
            "bars_processed": bars,
            "authorized_historical_period": True,
            "test_period_touched": False,
            "quarantine_touched": False,
        }
    )
    for trade in result["candidate"]["trades"]:
        signal_index = trade["signal_bar_index"]
        entry_index = trade["entry_bar_index"]
        exit_index = trade["exit_bar_index"]
        signal_time = start + H4 * (signal_index + 1)
        entry_time = start + H4 * entry_index
        exit_time = start + H4 * exit_index
        trade["signal_timestamp"] = signal_time.isoformat()
        trade["entry_execution_timestamp"] = entry_time.isoformat()
        if trade["exit_reason"] == "stop_loss":
            trade["exit_signal_timestamp"] = None
            trade["exit_execution_timestamp"] = exit_time.isoformat()
        elif trade["exit_reason"] == "end_of_data_liquidation":
            exit_time = start + H4 * (exit_index + 1)
            trade["exit_signal_timestamp"] = exit_time.isoformat()
            trade["exit_execution_timestamp"] = exit_time.isoformat()
        else:
            trade["exit_signal_timestamp"] = exit_time.isoformat()
            trade["exit_execution_timestamp"] = exit_time.isoformat()
    for index, row in enumerate(result["candidate"]["mark_to_market_curve"]):
        row["timestamp"] = (start + H4 * (index + 1)).isoformat()
    return result


def test_combine_period_results_offsets_validation_and_preserves_samples(
    target_candles: list[CandleData],
) -> None:
    dev_candles = target_candles
    val_start = dev_candles[-1].open_time + H4
    val_candles = _candles(val_start, gap_after_signal=True)
    dev_output = _freeze_period_artifact(
        evaluate_candles(dev_candles, period_label="synthetic"), label="development"
    )
    val_output = _freeze_period_artifact(
        evaluate_candles(val_candles, period_label="synthetic"), label="validation"
    )
    combined = combine_period_results(dev_output, val_output)
    assert combined["period"]["label"] == "development_validation"
    assert combined["period"]["start"] == dev_candles[0].open_time.isoformat()
    assert combined["period"]["end_exclusive"] == SPLITS["validation"][1].isoformat()
    assert combined["candidate"]["trade_count"] == 2
    assert combined["candidate"]["development_trade_count"] == 1
    assert combined["candidate"]["validation_trade_count"] == 1
    trades = combined["candidate"]["trades"]
    assert len(trades) == 2
    assert [trade["trade_id"] for trade in trades] == [1, 2]
    # The validation trade's bar indices are offset by the development bar count.
    for key in ("signal_bar_index", "entry_bar_index", "exit_bar_index"):
        assert (
            trades[1][key]
            == val_output["candidate"]["trades"][0][key] + dev_output["period"]["bars_processed"]
        )
    assert combined["source_period_decisions"] == {
        "development": dev_output["decision"],
        "validation": val_output["decision"],
    }
    assert combined["gap_stop_report"]["gap_through_stop_count"] == 1
    assert combined["ledger_audit"]["ok"] is True
    assert combined["ledger_audit"]["pooled_monetary_reconciles"] is True
    assert (
        combined["candidate"]["mark_to_market_curve"][-1]["equity"]
        == combined["candidate"]["final_equity"]
    )
    assert set(combined["benchmarks"]) >= {
        "cash",
        "buy_and_hold_full",
        "buy_and_hold_risk_matched",
        "buy_and_hold_exposure_matched",
    }
    assert combined["gates"][1]["observed_value"]["total_dev_val_trades"] == 2
    # Short combined sample is still INCONCLUSIVE, never PASS.
    assert combined["decision"] == "INCONCLUSIVE"
    assert combined["regime_analysis"]["by_calendar_half_year"]

    # Chronological boundary must be exact.
    broken = copy.deepcopy(val_output)
    broken["period"]["start"] = (val_candles[0].open_time + H4).isoformat()
    with pytest.raises(ValueError):
        combine_period_results(dev_output, broken)


def test_combine_period_results_rejects_wrong_labels_and_hashes(
    target_candles: list[CandleData],
) -> None:
    dev = _freeze_period_artifact(
        evaluate_candles(target_candles, period_label="synthetic"), label="development"
    )
    val = _freeze_period_artifact(
        evaluate_candles(_candles(target_candles[-1].open_time + H4), period_label="synthetic"),
        label="validation",
    )
    with pytest.raises(ValueError):
        combine_period_results(_artifact_with_period_label(dev, "validation"), val)
    bad_hash = copy.deepcopy(val)
    bad_hash["preregistration_sha256"] = "0" * 64
    with pytest.raises(ValueError):
        combine_period_results(dev, bad_hash)
    bad_config = copy.deepcopy(val)
    bad_config["config_hash"] = "0" * 64
    with pytest.raises(ValueError):
        combine_period_results(dev, bad_config)


def test_reproducibility_manifest_declares_no_historical_evaluation() -> None:
    manifest = reproducibility_manifest()
    assert manifest["stage"] == "3AS"
    assert manifest["frozen_specification"]["preregistration_sha256"] == PREREGISTRATION_SHA256
    assert manifest["candidate"]["stage3aq_implementation_commit"] == (
        "f99bff43bee7906aaae047034a1a2745553fd0a6"
    )
    assert manifest["candidate"]["stage3aq_audit_correction_commits"] == [
        "8d91f2fede5ffd4f8cbcb343e901e3bc882bdaba",
        "ed402ef0caf38aff981fa1af759eb1a71498a211",
    ]
    assert manifest["candidate"]["stage3ar_test_commits"] == [
        "b17f259c6c425593b17c781c70e756d81a043366",
        "fc5411fab792f340d7eaa1290f5717596a685907",
    ]
    assert manifest["candidate"]["stage3ar_audit_commit"] == (
        "b08516d5bfee9591f65fa395e4553abc65f514dc"
    )
    assert manifest["evaluation_config_hash"] == FROZEN_CONFIG_HASH
    assert manifest["dataset"]["expected_sha256"] == (
        "35455c60128b536cfb44bdad0228655659aee0a916deda4f0a3eb30ccc24d0aa"
    )
    assert manifest["dataset"]["expected_fingerprint"] == "eceb7971a62d7101"
    assert manifest["dataset"]["expected_total_bars"] == 12414
    assert manifest["dataset"]["metadata"]["ohlcv_rows_loaded"] is False
    assert manifest["authorization"] == {
        "historical_evaluation_authorized_in_stage3as": False,
        "test_period_access_implemented": False,
        "quarantine_access_implemented": False,
        "explicit_period_selection_required": True,
        "default_all_period_fallback_exists": False,
        "no_historical_performance_evaluation_performed": True,
    }
    assert manifest["runtime"]["workers"] == 1
    assert manifest["runtime"]["ram_target_gb"] <= 4
    assert manifest["runtime"]["ram_hard_limit_gb"] <= 6
    assert manifest["runtime"]["docker_build_required"] is False
    assert manifest["cost_scenarios_bp_per_side"] == FROZEN_COST_SCENARIOS
    hashes = manifest["source_sha256"]
    assert set(hashes) == set(source_hashes())
    for path in (
        "backend/app/services/backtest/stage3as/harness.py",
        "backend/app/services/backtest/stage3as/config.py",
        "backend/app/services/backtest/stage3as/data.py",
        "backend/app/services/backtest/stage3as/execution.py",
        "backend/app/services/backtest/stage3as/metrics.py",
        "backend/app/services/backtest/stage3as/gates.py",
        "backend/app/services/backtest/stage3as/__init__.py",
        "backend/tests/test_stage3as_harness.py",
        "docs/research/stage3ap/preregistration.json",
    ):
        assert hashlib.sha256(Path(path).read_bytes()).hexdigest() in hashes.values()


def test_harness_is_not_registered_in_production_registry() -> None:
    assert "btcusdt_4h_trend_pullback_continuation_v1" not in default_registry
    assert "stage3as_harness" not in default_registry


def test_no_default_all_period_entry_point_signature_requires_period() -> None:
    import inspect

    signature = inspect.signature(run_authorized_evaluation)
    parameter = signature.parameters["period"]
    assert parameter.default is inspect.Parameter.empty
    assert parameter.kind is inspect.Parameter.KEYWORD_ONLY
    two_period_sig = inspect.signature(stage3as.harness.run_authorized_development_and_validation)
    assert "period" not in two_period_sig.parameters
    source_text = Path("backend/app/services/backtest/stage3as/harness.py").read_text()
    assert "def run_all" not in source_text
