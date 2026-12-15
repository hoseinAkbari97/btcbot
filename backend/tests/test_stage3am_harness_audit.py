from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.schemas.market_data import CandleData
from app.services.backtest.baselines import STRATEGIES
from app.services.backtest.costs import BacktestCosts, apply_slippage
from app.services.backtest.stage3al.btcusdt_4h_donchian_55_20 import (
    DATASET_SHA256,
    STRATEGY_ID,
    TEST_END,
    TEST_START,
    Config,
    _atr,
    _lower,
    _upper,
    file_sha256,
    load_candles,
    run_backtest,
    summary,
)
from app.services.backtest.stage3al.harness import (
    AUTHORIZED_PERIODS,
    CANDIDATE_IMPLEMENTATION_COMMITS,
    COST_SCENARIOS,
    DEFAULT_DATASET_PATH,
    FORBIDDEN_PERIODS,
    HARNESS_VERSION,
    SOURCE_PATHS,
    SPLITS,
    HarnessConfig,
    assert_candles_authorized,
    assert_period_authorized,
    assert_range_authorized,
    benchmark_buy_and_hold,
    benchmark_cash,
    candidate_capital_utilization,
    cluster_bootstrap_ci,
    combine_authorized_period_results,
    costs_from_scenario,
    decision_from_metrics,
    evaluate_candles,
    fold_statistics,
    load_authorized_candles,
    max_drawdown,
    reproducibility_manifest,
    run_authorized_evaluation,
    source_hashes,
    stationary_block_bootstrap_ci,
    trade_statistics,
)

ROOT = Path(__file__).resolve().parents[2]
DATASET = ROOT / DEFAULT_DATASET_PATH
HARNESS_CONFIG = ROOT / SOURCE_PATHS["machine_config"]
TOL = Decimal("0.000001")


def _c(
    index: int,
    open_price: float,
    high: float,
    low: float,
    close: float,
    start: datetime,
) -> CandleData:
    open_time = start + timedelta(hours=4 * index)
    return CandleData(
        symbol="BTCUSDT",
        timeframe="4h",
        open_time=open_time,
        close_time=open_time + timedelta(hours=4),
        open=Decimal(str(open_price)),
        high=Decimal(str(high)),
        low=Decimal(str(low)),
        close=Decimal(str(close)),
        volume=Decimal("1"),
        is_closed=True,
    )


def _flat(
    count: int, price: float = 100.0, start: datetime | None = None
) -> list[CandleData]:
    start = start or datetime(2021, 1, 1, tzinfo=UTC)
    return [_c(i, price, price + 1, price - 1, price, start) for i in range(count)]


def _set(bar: CandleData, **changes: object) -> CandleData:
    values = bar.__dict__.copy()
    values.update(changes)
    return CandleData(**values)


def _costs(fee: str = "0", spread: str = "0", slip: str = "0") -> BacktestCosts:
    return BacktestCosts(
        fee_rate=Decimal(fee),
        spread_rate=Decimal(spread),
        slippage_rate=Decimal(slip),
        latency_bars=1,
    )


def _base_breakout(count: int = 80) -> list[CandleData]:
    candles = _flat(count, 100.0)
    for i in range(55):
        candles[i] = _set(candles[i], high=Decimal("101"), low=Decimal("99"))
    for i in range(36, 56):
        candles[i] = _set(
            candles[i],
            open=Decimal("100"),
            high=Decimal("101"),
            low=Decimal("96"),
            close=Decimal("100"),
        )
    candles[55] = _set(
        candles[55],
        open=Decimal("100"),
        high=Decimal("103"),
        low=Decimal("99"),
        close=Decimal("102"),
    )
    candles[56] = _set(
        candles[56],
        open=Decimal("100"),
        high=Decimal("101"),
        low=Decimal("95"),
        close=Decimal("100"),
    )
    for i in range(57, count):
        candles[i] = _set(
            candles[i], low=Decimal("95"), high=Decimal("101"), close=Decimal("100")
        )
    return candles


def _winning_candles() -> list[CandleData]:
    candles = _base_breakout()
    for i in range(57, 80):
        price = Decimal(100 + (i - 56))
        candles[i] = _set(
            candles[i],
            open=str(price - 1),
            high=str(price + 1),
            low=str(price - 2),
            close=str(price),
        )
    return candles


def _losing_candles() -> list[CandleData]:
    candles = _base_breakout()
    candles[57] = _set(
        candles[57],
        open=Decimal("70"),
        high=Decimal("71"),
        low=Decimal("69"),
        close=Decimal("70"),
    )
    return candles


def _multiple_trade_candles() -> list[CandleData]:
    candles = _base_breakout(140)
    candles[57] = _set(
        candles[57],
        open=Decimal("70"),
        high=Decimal("71"),
        low=Decimal("69"),
        close=Decimal("70"),
    )
    for i in range(58, 111):
        candles[i] = _set(
            candles[i],
            open=Decimal("100"),
            high=Decimal("101"),
            low=Decimal("96"),
            close=Decimal("100"),
        )
    candles[111] = _set(
        candles[111],
        open=Decimal("100"),
        high=Decimal("103"),
        low=Decimal("99"),
        close=Decimal("102"),
    )
    candles[112] = _set(
        candles[112],
        open=Decimal("100"),
        high=Decimal("101"),
        low=Decimal("95"),
        close=Decimal("100"),
    )
    candles[113] = _set(
        candles[113],
        open=Decimal("70"),
        high=Decimal("71"),
        low=Decimal("69"),
        close=Decimal("70"),
    )
    for i in range(114, 140):
        candles[i] = _set(
            candles[i],
            open=Decimal("100"),
            high=Decimal("101"),
            low=Decimal("96"),
            close=Decimal("100"),
        )
    return candles


def _pass_metrics() -> dict[str, object]:
    return {
        "trade_count": 20,
        "dev_val_trade_count": 30,
        "gross_expectancy_bp": 120.0,
        "gross_expectancy_ci_low_bp": 60.0,
        "net_expectancy_r": 0.4,
        "net_expectancy_ci_low_r": 0.1,
        "portfolio_net_ci_low": 0.01,
        "profit_concentration": 0.2,
        "top3_gross_win_share": 0.5,
        "ex_top3_gross_win_share": 0.5,
        "max_drawdown": 0.1,
        "stability_pass": True,
        "net_return_base": 0.1,
        "net_return_conservative": 0.05,
        "cost_monotonic": True,
        "benchmarks_favor_candidate": True,
        "risk_limits_ok": True,
        "block_cluster_agree": True,
    }


# Phase 1: production isolation, machine config, provenance.


def test_frozen_candidate_is_not_registered_in_production() -> None:
    import backend.strategies as strategies_pkg

    assert STRATEGY_ID not in STRATEGIES
    assert not hasattr(strategies_pkg, STRATEGY_ID)


def test_machine_config_matches_frozen_harness_contract() -> None:
    config = json.loads(HARNESS_CONFIG.read_text())
    assert config["stage"] == "3AM"
    assert config["version"] == HARNESS_VERSION
    assert config["status"] == "frozen_harness_spec"
    assert config["candidate"]["id"] == STRATEGY_ID
    assert config["candidate"]["frozen_implementation_commits"] == list(
        CANDIDATE_IMPLEMENTATION_COMMITS
    )
    assert config["evaluation_policy"]["test_period_access_implemented"] is False
    assert config["evaluation_policy"]["no_performance_evaluation_in_stage_3am"] is True
    assert config["splits"]["test_untouched"]["authorized_for_evaluation"] is False
    assert config["splits"]["quarantine_2024h1_stage3ah_test"][
        "authorized_for_evaluation"
    ] is False
    for name, expected in (("optimistic", 34), ("base", 50), ("conservative", 96)):
        assert (
            config["cost_scenarios_bp_per_side"][name]["round_trip"] == expected
        )
    assert config["statistics"]["trade_expectancy_ci"]["cluster"] == (
        "calendar quarter of entry"
    )
    assert config["statistics"]["portfolio_return_ci"]["block_days"] == 28
    assert config["statistics"]["portfolio_return_ci"]["sensitivity_days"] == [
        14,
        28,
        56,
    ]
    assert config["statistics"]["dev_val_trade_floor"] == 25
    assert config["runtime"] == {
        "workers": 1,
        "ram_target_gb": 4,
        "ram_hard_limit_gb": 6,
        "docker_build_required": False,
    }
    expected_hashes = source_hashes()
    expected_hashes.pop("machine_config")
    assert config["frozen_source_sha256"] == expected_hashes


def test_reproducibility_manifest_has_required_provenance() -> None:
    manifest = reproducibility_manifest(HarnessConfig())
    assert manifest["harness_version"] == HARNESS_VERSION
    assert manifest["candidate"]["strategy_version"] == "1.0.1"
    assert manifest["candidate"]["implementation_commits"] == list(
        CANDIDATE_IMPLEMENTATION_COMMITS
    )
    assert manifest["dataset_sha256"] == DATASET_SHA256
    assert manifest["dataset_sha256_actual"] == DATASET_SHA256
    assert set(manifest["authorized_periods"]) == {"development", "validation"}
    assert set(manifest["forbidden_periods"]) == FORBIDDEN_PERIODS
    assert manifest["source_sha256"] == source_hashes()
    assert manifest["statistics"]["trade_cluster"] == "calendar quarter of entry"
    assert manifest["runtime"]["workers"] == 1
    assert manifest["test_period_access_implemented"] is False
    assert manifest["stage3am_historical_evaluation_performed"] is False


def test_harness_config_rejects_relaxed_limits() -> None:
    HarnessConfig().validate()
    with pytest.raises(ValueError, match="test-period"):
        HarnessConfig(
            candidate_config=Config(allow_test_period=True)  # type: ignore[arg-type]
        ).validate()
    with pytest.raises(ValueError, match="96 bp"):
        HarnessConfig(gross_edge_floor_bp=Decimal("50")).validate()
    with pytest.raises(ValueError, match="sample-size"):
        HarnessConfig(min_dev_val_trades_for_pass=10).validate()
    with pytest.raises(ValueError, match="single-worker"):
        HarnessConfig(workers=2).validate()
    with pytest.raises(ValueError, match="sensitivity"):
        HarnessConfig(block_sensitivity_days=(14, 56)).validate()


# Phase 2: no-lookahead and execution chronology.


def test_channels_exclude_current_bar() -> None:
    candles = _flat(56, 100.0)
    candles.append(_c(56, 100, 200, 99, 100, candles[0].open_time))
    assert _upper(candles, 55, 55) == Decimal("101")
    assert _lower(candles, 55, 20) == Decimal("99")


def test_atr20_is_simple_mean_and_ignores_future_bars() -> None:
    start = datetime(2021, 1, 1, tzinfo=UTC)
    candles = [_c(i, 100, 110, 90, 100, start) for i in range(21)]
    assert _atr(candles, 20, 20) == Decimal("20")
    candles.append(_c(21, 999, 9999, 1, 999, start))
    assert _atr(candles, 20, 20) == Decimal("20")


def test_mutating_future_bars_does_not_change_past_entry_decision() -> None:
    base_candles = _base_breakout()
    base = run_backtest(
        base_candles, costs=_costs(), config=Config(), initial_equity=Decimal("1000")
    )
    mutated = list(base_candles)
    for index in range(60, 80):
        mutated[index] = _set(
            mutated[index],
            open=Decimal("999"),
            high=Decimal("1005"),
            low=Decimal("1"),
            close=Decimal("999"),
        )
    changed = run_backtest(
        mutated, costs=_costs(), config=Config(), initial_equity=Decimal("1000")
    )
    assert len(base.trades) == len(changed.trades) == 1
    assert base.trades[0].signal_bar_index == changed.trades[0].signal_bar_index
    assert base.trades[0].entry_fill == changed.trades[0].entry_fill
    assert base.trades[0].stop_price == changed.trades[0].stop_price


def test_entry_fills_at_next_open_not_signal_close() -> None:
    candles = _flat(58, 100.0)
    for i in range(55):
        candles[i] = _set(candles[i], high=Decimal("101"))
    candles[55] = _set(
        candles[55], close=Decimal("102"), high=Decimal("106"), low=Decimal("99")
    )
    candles[56] = _set(
        candles[56], open=Decimal("110"), high=Decimal("111"), low=Decimal("90")
    )
    result = run_backtest(
        candles, costs=_costs(), config=Config(), initial_equity=Decimal("1000")
    )
    assert len(result.trades) == 1
    assert Decimal(result.trades[0].entry_fill) == Decimal("110")


def test_stop_is_fixed_at_entry_fill_minus_signal_atr_distance() -> None:
    result = run_backtest(
        _base_breakout(),
        costs=_costs(),
        config=Config(),
        initial_equity=Decimal("1000"),
    )
    trade = result.trades[0]
    distance = Decimal(trade.stop_distance_price)
    assert Decimal(trade.stop_price) == Decimal(trade.entry_fill) - distance


def test_gap_through_stop_fills_at_open() -> None:
    result = run_backtest(
        _losing_candles(),
        costs=_costs(),
        config=Config(),
        initial_equity=Decimal("1000"),
    )
    trade = result.trades[0]
    assert trade.exit_reason == "stop_loss"
    assert Decimal(trade.exit_fill) == Decimal("70")


def test_intrabar_stop_precedes_pending_channel_exit() -> None:
    candles = _base_breakout()
    candles[57] = _set(
        candles[57],
        open=Decimal("95"),
        high=Decimal("96"),
        low=Decimal("94"),
        close=Decimal("94"),
    )
    candles[58] = _set(
        candles[58],
        open=Decimal("70"),
        high=Decimal("71"),
        low=Decimal("69"),
        close=Decimal("70"),
    )
    result = run_backtest(
        candles, costs=_costs(), config=Config(), initial_equity=Decimal("1000")
    )
    assert result.trades[0].exit_reason == "stop_loss"
    assert Decimal(result.trades[0].exit_fill) == Decimal("70")


def test_channel_exit_fills_at_next_eligible_open() -> None:
    candles = _base_breakout()
    candles[57] = _set(
        candles[57],
        open=Decimal("95"),
        high=Decimal("96"),
        low=Decimal("94"),
        close=Decimal("94"),
    )
    candles[58] = _set(
        candles[58],
        open=Decimal("93"),
        high=Decimal("94"),
        low=Decimal("92"),
        close=Decimal("93"),
    )
    result = run_backtest(
        candles, costs=_costs(), config=Config(), initial_equity=Decimal("1000")
    )
    trade = result.trades[0]
    assert trade.exit_reason == "channel_exit"
    assert trade.exit_bar_index == 58
    assert Decimal(trade.exit_fill) == Decimal("93")


def test_entry_bar_stop_and_no_same_bar_reentry() -> None:
    candles = _base_breakout()
    candles[56] = _set(
        candles[56],
        open=Decimal("100"),
        high=Decimal("100.5"),
        low=Decimal("80"),
        close=Decimal("95"),
    )
    result = run_backtest(
        candles, costs=_costs(), config=Config(), initial_equity=Decimal("1000")
    )
    assert len(result.trades) == 1
    assert result.trades[0].exit_reason == "stop_loss"
    assert result.trades[0].exit_bar_index == 56


def test_end_of_data_liquidation() -> None:
    result = run_backtest(
        _base_breakout(),
        costs=_costs(),
        config=Config(),
        initial_equity=Decimal("1000"),
    )
    assert result.trades[-1].exit_reason == "end_of_data_liquidation"


def test_fees_and_adverse_concession_applied_once_per_leg() -> None:
    candles = _base_breakout()
    candles[57] = _set(
        candles[57],
        open=Decimal("95"),
        high=Decimal("96"),
        low=Decimal("94"),
        close=Decimal("94"),
    )
    candles[58] = _set(
        candles[58],
        open=Decimal("93"),
        high=Decimal("94"),
        low=Decimal("92"),
        close=Decimal("93"),
    )
    costs = BacktestCosts(
        fee_rate=Decimal("0.001"),
        spread_rate=Decimal("0.001"),
        slippage_rate=Decimal("0"),
        latency_bars=1,
    )
    trade = run_backtest(
        candles, costs=costs, config=Config(), initial_equity=Decimal("1000")
    ).trades[0]
    entry_fill = apply_slippage(Decimal("100"), "buy", costs)
    exit_fill = apply_slippage(Decimal("93"), "sell", costs)
    assert Decimal(trade.entry_fill) == entry_fill
    assert Decimal(trade.exit_fill) == exit_fill
    size = Decimal(trade.size)
    expected_entry_fee = size * entry_fill * Decimal("0.001")
    expected_exit_fee = size * exit_fill * Decimal("0.001")
    assert abs(Decimal(trade.entry_fee) - expected_entry_fee) <= TOL
    assert abs(Decimal(trade.exit_fee) - expected_exit_fee) <= TOL
    expected_net = (
        size * (exit_fill - entry_fill) - expected_entry_fee - expected_exit_fee
    )
    assert abs(Decimal(trade.net_pnl) - expected_net) <= TOL


def test_accounting_reconciles_within_center_rounding_tolerance() -> None:
    candles = _base_breakout()
    candles[60] = _set(candles[60], low=Decimal("70"))
    result = run_backtest(
        candles,
        costs=_costs("0.01", "0.01", "0.01"),
        config=Config(),
        initial_equity=Decimal("1000"),
    )
    net_sum = sum((Decimal(t.net_pnl) for t in result.trades), Decimal("0"))
    assert abs(Decimal(result.final_equity) - Decimal("1000") - net_sum) <= TOL
    assert Decimal(result.final_equity) > 0


def test_cost_scenarios_preserve_34_50_96_bp_round_trip() -> None:
    for name, expected in (("optimistic", 34), ("base", 50), ("conservative", 96)):
        costs = costs_from_scenario(name)
        round_trip = (
            costs.fee_rate * 2 + (costs.spread_rate + costs.slippage_rate) * 2
        ) * Decimal("10000")
        assert round_trip == expected
        assert COST_SCENARIOS[name]["round_trip_bp"] == expected


def test_exposure_cap_binds_and_effective_risk_is_below_target() -> None:
    candles = _flat(58, 100.0)
    for i in range(55):
        candles[i] = _set(candles[i], high=Decimal("100.2"), low=Decimal("99.8"))
    for i in range(36, 56):
        candles[i] = _set(
            candles[i],
            high=Decimal("100.2"),
            low=Decimal("99.8"),
            close=Decimal("100"),
            open=Decimal("100"),
        )
    candles[55] = _set(
        candles[55],
        close=Decimal("100.3"),
        high=Decimal("100.4"),
        low=Decimal("99.8"),
        open=Decimal("100"),
    )
    for i in (56, 57):
        candles[i] = _set(
            candles[i],
            open=Decimal("100"),
            high=Decimal("100.2"),
            low=Decimal("99.8"),
            close=Decimal("100"),
        )
    trade = run_backtest(
        candles, costs=_costs(), config=Config(), initial_equity=Decimal("1000")
    ).trades[0]
    assert trade.cap_binding in {
        "exposure_cap",
        "cash_cap",
        "exposure_and_cash_cap",
    }
    assert Decimal(trade.notional) <= Decimal("500")
    assert Decimal(trade.effective_risk_at_entry_pct) < Decimal("0.01")


def test_insufficient_cash_and_min_notional_reject_small_orders() -> None:
    tiny = run_backtest(
        _base_breakout(),
        costs=_costs(),
        config=Config(),
        initial_equity=Decimal("1"),
    )
    assert len(tiny.trades) == 0
    skipped = run_backtest(
        _base_breakout(),
        costs=_costs(),
        config=Config(min_notional_usdt=Decimal("1000000")),
        initial_equity=Decimal("1000"),
    )
    assert len(skipped.trades) == 0


def test_multiple_trades_are_non_overlapping() -> None:
    result = run_backtest(
        _multiple_trade_candles(),
        costs=_costs(),
        config=Config(),
        initial_equity=Decimal("1000"),
    )
    assert len(result.trades) == 2
    assert all(trade.exit_reason == "stop_loss" for trade in result.trades)
    assert result.trades[0].exit_bar_index < result.trades[1].entry_bar_index


# Phase 3: data integrity and split isolation.


def test_dataset_hash_and_fingerprint_contract() -> None:
    assert file_sha256(DATASET) == DATASET_SHA256
    candles = load_candles(
        DATASET,
        allow_test_period=False,
        start=datetime(2021, 1, 1, tzinfo=UTC),
        end_exclusive=datetime(2021, 1, 2, tzinfo=UTC),
    )
    assert len(candles) == 6
    assert all(candle.is_closed for candle in candles)


def test_split_boundaries_are_explicit_and_non_overlapping() -> None:
    assert SPLITS["development"] == (
        datetime(2021, 1, 1, tzinfo=UTC),
        datetime(2023, 1, 1, tzinfo=UTC),
    )
    assert SPLITS["validation"][0] == SPLITS["development"][1]
    assert SPLITS["quarantine_2024h1_stage3ah_test"][0] == SPLITS["validation"][1]
    assert SPLITS["test_untouched"] == (TEST_START, TEST_END)
    assert AUTHORIZED_PERIODS == {"development", "validation"}
    assert FORBIDDEN_PERIODS == {
        "quarantine_2024h1_stage3ah_test",
        "test_untouched",
    }


def test_exact_dev_validation_slices_load_without_test_period() -> None:
    dev = load_authorized_candles(period="development")
    val = load_authorized_candles(period="validation")
    assert dev[0].open_time == datetime(2021, 1, 1, tzinfo=UTC)
    assert dev[-1].open_time == datetime(2022, 12, 31, 20, tzinfo=UTC)
    assert val[0].open_time == datetime(2023, 1, 1, tzinfo=UTC)
    assert val[-1].open_time == datetime(2023, 12, 31, 20, tzinfo=UTC)
    assert not any(TEST_START <= c.open_time < TEST_END for c in [*dev, *val])


def test_period_guard_rejects_test_and_quarantine_before_loading() -> None:
    for period in FORBIDDEN_PERIODS:
        with pytest.raises(ValueError, match="forbidden"):
            assert_period_authorized(period)
        with pytest.raises(ValueError, match="forbidden"):
            load_authorized_candles(period=period)
        with pytest.raises(ValueError, match="forbidden"):
            run_authorized_evaluation(period=period)


def test_range_guard_rejects_overlap_and_accepts_exclusive_boundary() -> None:
    with pytest.raises(ValueError, match="quarantine"):
        assert_range_authorized(
            datetime(2024, 6, 30, tzinfo=UTC), datetime(2024, 7, 1, 1, tzinfo=UTC)
        )
    with pytest.raises(ValueError, match="quarantine"):
        assert_range_authorized(
            datetime(2024, 2, 1, tzinfo=UTC), datetime(2024, 3, 1, tzinfo=UTC)
        )
    with pytest.raises(ValueError, match="forbidden period test_untouched"):
        assert_range_authorized(
            datetime(2024, 7, 1, tzinfo=UTC), datetime(2024, 7, 1, 4, tzinfo=UTC)
        )
    assert_range_authorized(
        datetime(2023, 12, 31, tzinfo=UTC), datetime(2024, 1, 1, tzinfo=UTC)
    )
    with pytest.raises(ValueError, match="outside authorized"):
        assert_range_authorized(
            datetime(2020, 12, 31, tzinfo=UTC), datetime(2021, 1, 2, tzinfo=UTC)
        )


def test_historical_loader_requires_the_pinned_dataset() -> None:
    with pytest.raises(ValueError, match="pinned dataset path"):
        load_authorized_candles(
            period="development",
            config=HarnessConfig(dataset_path="backend/data/datasets/other.json"),
        )


def test_direct_loader_cannot_read_test_period_without_explicit_flag() -> None:
    with pytest.raises(ValueError, match="test period touched"):
        load_candles(
            DATASET,
            start=TEST_START,
            end_exclusive=datetime(2024, 7, 2, tzinfo=UTC),
        )


# Phase 4/5: benchmarks, statistics, and gate mechanics.


def test_benchmark_accounting_reconciles_before_costs() -> None:
    candles = _flat(24, 100.0)
    for i in range(12, 24):
        candles[i] = _set(
            candles[i],
            open=Decimal("110"),
            high=Decimal("111"),
            low=Decimal("109"),
            close=Decimal("110"),
        )
    benchmark = benchmark_buy_and_hold(
        candles=candles,
        costs=costs_from_scenario("base"),
        initial_equity=Decimal("1000"),
        exposure_fraction=Decimal("0.5"),
        name="buy_and_hold_risk_matched",
    )
    gross = Decimal(benchmark["gross_pnl"])
    cost = Decimal(benchmark["cost_total"])
    assert abs(Decimal(benchmark["final_equity"]) - Decimal("1000") - gross + cost) <= TOL
    assert benchmark["exposure_fraction"] == 0.5
    cash = benchmark_cash(initial_equity=Decimal("1000"), candles=candles)
    assert cash["final_equity"] == "1000.000000"
    assert cash["total_return"] == 0.0


def test_risk_matched_benchmark_uses_candidate_utilization() -> None:
    result = run_backtest(
        _base_breakout(),
        costs=_costs(),
        config=Config(),
        initial_equity=Decimal("1000"),
    )
    assert Decimal("0") <= candidate_capital_utilization(result) <= Decimal("1")


def test_bootstrap_methods_are_deterministic_and_ci_brackets_mean() -> None:
    values = [0.01, -0.02, 0.03, 0.0, 0.015, -0.005]
    first = stationary_block_bootstrap_ci(
        values, block_length=12, resamples=50, seed=20240101
    )
    second = stationary_block_bootstrap_ci(
        values, block_length=12, resamples=50, seed=20240101
    )
    assert first == second
    assert first["low"] <= first["mean"] <= first["high"]
    clusters = ["2021-Q1", "2021-Q1", "2021-Q2", "2021-Q3", "2021-Q3", "2021-Q4"]
    third = cluster_bootstrap_ci(values, clusters, resamples=50, seed=20240101)
    fourth = cluster_bootstrap_ci(values, clusters, resamples=50, seed=20240101)
    assert third == fourth
    assert third["low"] <= third["mean"] <= third["high"]


def test_trade_statistics_reconstruct_before_cost_gross() -> None:
    candles = _base_breakout()
    costs = costs_from_scenario("base")
    result = run_backtest(
        candles, costs=costs, config=Config(), initial_equity=Decimal("1000")
    )
    stats = trade_statistics(
        result, config=HarnessConfig(), candles=candles, costs=costs
    )
    gross = Decimal(stats["total_gross_pnl_before_costs"])
    total_cost = Decimal(stats["total_cost"])
    fees = Decimal(stats["total_fee_cost"])
    adverse = Decimal(stats["total_adverse_cost"])
    net = Decimal(stats["total_cost"]) * 0 + sum(
        (Decimal(t.net_pnl) for t in result.trades), Decimal("0")
    )
    assert total_cost == fees + adverse
    assert abs(gross - total_cost - net) <= TOL
    assert adverse > 0
    assert stats["trade_count"] == 1


def test_profit_concentration_reports_top3_and_ex_top3() -> None:
    trades = [
        SimpleNamespace(
            entry_time="2021-01-10T00:00:00+00:00",
            gross_pnl="100.000000",
            net_pnl="90.000000",
            notional="500.000000",
            planned_risk_amount="10.00000000",
            total_cost="1.000000",
        ),
        SimpleNamespace(
            entry_time="2021-03-10T00:00:00+00:00",
            gross_pnl="1.000000",
            net_pnl="0.900000",
            notional="500.000000",
            planned_risk_amount="10.00000000",
            total_cost="1.000000",
        ),
    ]
    stats = trade_statistics(
        SimpleNamespace(trades=trades), config=HarnessConfig()  # type: ignore[arg-type]
    )
    assert stats["profit_concentration"] == pytest.approx(100 / 101)
    assert stats["top3_gross_win_share"] == pytest.approx(1.0)
    assert stats["ex_top3_gross_win_share"] == pytest.approx(0.0)


def test_drawdown_includes_initial_equity_and_liquidation_state() -> None:
    curve = [
        {"time": "2021-01-01T00:00:00+00:00", "equity": "100.000000"},
        {"time": "2021-01-02T00:00:00+00:00", "equity": "120.000000"},
        {"time": "2021-01-03T00:00:00+00:00", "equity": "60.000000"},
    ]
    assert max_drawdown(curve) == pytest.approx(0.5)


def test_fold_stability_counts_positive_folds_and_concentration() -> None:
    candles = _flat(100, 100.0)
    result = SimpleNamespace(  # type: ignore[arg-type]
        trades=[
            SimpleNamespace(exit_bar_index=10, net_pnl="10.000000"),
            SimpleNamespace(exit_bar_index=35, net_pnl="2.000000"),
            SimpleNamespace(exit_bar_index=60, net_pnl="-1.000000"),
            SimpleNamespace(exit_bar_index=85, net_pnl="-1.000000"),
        ]
    )
    folds = fold_statistics(result, candles, config=HarnessConfig())
    assert folds["fold_count"] == 4
    assert folds["positive_fold_count"] == 2
    assert folds["max_fold_net_pnl_share"] == pytest.approx(1.0)
    assert folds["stability_pass"] is False


def test_decision_rejects_missing_small_sample_and_weak_evidence() -> None:
    metrics = _pass_metrics()
    assert decision_from_metrics(metrics) == "PASS"
    incomplete = {**metrics, "gross_expectancy_ci_low_bp": None}
    assert decision_from_metrics(incomplete) == "INCONCLUSIVE"
    small = {**metrics, "trade_count": 1}
    assert decision_from_metrics(small) == "INCONCLUSIVE"
    low_dev_val = {**metrics, "dev_val_trade_count": 24}
    assert decision_from_metrics(low_dev_val) == "INCONCLUSIVE"
    exact_ci_floor = {**metrics, "gross_expectancy_ci_low_bp": 50.0}
    assert decision_from_metrics(exact_ci_floor) == "FAIL"
    weak = {**metrics, "net_expectancy_ci_low_r": 0.0}
    assert decision_from_metrics(weak) == "FAIL"
    unstable = {**metrics, "stability_pass": False}
    assert decision_from_metrics(unstable) == "FAIL"
    disagreement = {**metrics, "block_cluster_agree": False}
    assert decision_from_metrics(disagreement) == "INCONCLUSIVE"


# Phase 6/7/8: structured runner and synthetic end-to-end cases.


def test_evaluate_candles_output_is_deterministic_and_complete() -> None:
    output = evaluate_candles(
        _winning_candles(),
        config=HarnessConfig(),
        cost_scenario="base",
        period_label="synthetic",
    )
    again = evaluate_candles(
        _winning_candles(),
        config=HarnessConfig(),
        cost_scenario="base",
        period_label="synthetic",
    )
    assert output == again
    assert output["strategy_id"] == STRATEGY_ID
    assert output["candidate_implementation_commits"] == list(
        CANDIDATE_IMPLEMENTATION_COMMITS
    )
    assert output["period"]["test_period_touched"] is False
    assert output["statistics"]["bootstrap_seed"] == 20240101
    assert set(output["statistics"]["portfolio_block_bootstrap_days"]) == {"14", "28", "56"}
    assert set(output["benchmarks"]) == {
        "cash",
        "buy_and_hold_full",
        "buy_and_hold_risk_matched",
    }
    assert output["decision"] in {"PASS", "FAIL", "INCONCLUSIVE"}
    assert output["decision"] == "INCONCLUSIVE"


def test_evaluate_candles_rejects_forbidden_labels_and_dates() -> None:
    with pytest.raises(ValueError, match="forbidden"):
        evaluate_candles(
            _base_breakout(), period_label="test_untouched", config=HarnessConfig()
        )
    test_candles = _flat(4, 100.0, TEST_START)
    with pytest.raises(ValueError, match="forbidden period test_untouched"):
        assert_candles_authorized(test_candles, period_label="synthetic")
    with pytest.raises(ValueError, match="forbidden period test_untouched"):
        evaluate_candles(test_candles, config=HarnessConfig())


def test_zero_trade_synthetic_run_is_inconclusive() -> None:
    output = evaluate_candles(
        _flat(120, 100.0), config=HarnessConfig(), period_label="synthetic"
    )
    assert output["candidate"]["summary"]["trades"] == 0
    assert output["statistics"]["trade"]["gross_expectancy_bp"] is None
    assert output["statistics"]["folds"]["stability_pass"] is False
    assert output["decision"] == "INCONCLUSIVE"


def test_small_positive_sample_cannot_pass_gate() -> None:
    output = evaluate_candles(
        _winning_candles(), config=HarnessConfig(), period_label="synthetic"
    )
    assert output["candidate"]["summary"]["trades"] == 1
    assert Decimal(output["candidate"]["summary"]["net_pnl"]) > 0
    assert output["decision"] == "INCONCLUSIVE"


def test_high_cost_losing_trade_keeps_accounting_consistent() -> None:
    output = evaluate_candles(
        _losing_candles(),
        config=HarnessConfig(),
        cost_scenario="conservative",
        period_label="synthetic",
    )
    assert output["candidate"]["summary"]["trades"] == 1
    assert Decimal(output["candidate"]["summary"]["net_pnl"]) < 0
    net_sum = sum(
        (Decimal(trade["net_pnl"]) for trade in output["candidate"]["trades"]),
        Decimal("0"),
    )
    assert abs(Decimal(output["candidate"]["final_equity"]) - Decimal("1000") - net_sum) <= TOL
    assert output["statistics"]["cost_monotonic"] is True


def test_combining_dev_val_outputs_supplies_g2_sample_count() -> None:
    dev = evaluate_candles(
        _base_breakout(), config=HarnessConfig(), period_label="development"
    )
    val = evaluate_candles(
        _base_breakout(), config=HarnessConfig(), period_label="validation"
    )
    assert dev["gate"]["dev_val_trade_count"] is None
    assert dev["decision"] == "INCONCLUSIVE"
    combined = combine_authorized_period_results(dev, val)
    assert combined["period"]["label"] == "development_validation"
    assert combined["gate"]["dev_val_trade_count"] == 2
    assert combined["decision"] == "INCONCLUSIVE"
    with pytest.raises(ValueError, match="only development/validation"):
        combine_authorized_period_results(dev, dev | {"period": {"label": "test_untouched"}})


def test_summary_is_deterministic_for_synthetic_run() -> None:
    candles = _base_breakout()
    costs = _costs("0.0013", "0.0006", "0.0006")
    first = run_backtest(
        candles, costs=costs, config=Config(), initial_equity=Decimal("1000")
    )
    second = run_backtest(
        candles, costs=costs, config=Config(), initial_equity=Decimal("1000")
    )
    assert summary(first) == summary(second)
    assert [t.__dict__ for t in first.trades] == [t.__dict__ for t in second.trades]
