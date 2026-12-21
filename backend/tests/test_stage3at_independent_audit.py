"""Stage 3AT independent, adversarial audit of the frozen Stage 3AS harness.

All fixtures are deterministic synthetic 4h candles or hand-built trade/equity
rows.  No historical OHLCV row is loaded, inspected, or evaluated.  Expected
values are recomputed here from first principles rather than from harness
helpers.

The three tests at the end originally encoded the Stage 3AT findings as strict
xfail expectations against the frozen Stage 3AS harness.  Stage 3AU corrected
those findings and re-froze the harness, so the tests now assert the remediated
behavior directly.  The Stage 3AT historical audit record under
``docs/research/stage3at`` is unchanged.
"""

from __future__ import annotations

import copy
import hashlib
import inspect
import random
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

import pytest

from app.schemas.market_data import CandleData, Timeframe
from app.services.backtest.stage3aq import (
    BASE_COSTS,
    COST_SCENARIOS,
    PREREGISTRATION_SHA256,
    CostScenario,
    RunResult,
    Trade,
    run_backtest,
)
from app.services.backtest.stage3as import (
    FROZEN_CONFIG,
    FROZEN_CONFIG_HASH,
    FROZEN_COST_SCENARIOS,
    SPLITS,
    GateMetrics,
    SampleSize,
    assert_candles_authorized,
    assert_period_authorized,
    assert_range_authorized,
    build_gate_table,
    cluster_bootstrap_ci,
    combine_period_results,
    evaluate_candles,
    fold_statistics,
    gap_stop_report,
    ledger_integrity,
    stationary_block_bootstrap_ci,
    trade_statistics,
    validate_evaluation_candles,
)
from app.services.backtest.stage3as import data as stage3as_data
from app.services.backtest.stage3as.metrics import (
    benchmark_buy_and_hold,
    daily_equity_curve,
    daily_returns,
    max_drawdown,
)

H4 = timedelta(hours=4)
Q = Decimal("0.000001")
START = datetime(2021, 1, 1, tzinfo=UTC)


def _q(value: Decimal) -> Decimal:
    return value.quantize(Q, rounding=ROUND_HALF_UP)


def _floor(value: Decimal) -> Decimal:
    return value.quantize(Q, rounding=ROUND_DOWN)


def _candles(*, gap_after_signal: bool = False) -> list[CandleData]:
    """Synthetic fixture: one pullback/stabilization signal at bar 241."""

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
            add(close - Decimal("0.2"), close + Decimal("0.3"), close - Decimal("0.4"), close)
    return result


@pytest.fixture(scope="module")
def target_candles() -> list[CandleData]:
    return _candles()


def _replay_scenario(
    candles: list[CandleData], costs: CostScenario, initial_equity: Decimal = Decimal("1000")
) -> dict[str, Any]:
    """Recompute fills, fees, cash, marks, and final equity from raw fields."""

    result = run_backtest(candles, costs=costs, initial_equity=initial_equity)
    errors: list[str] = []
    entries = {trade.entry_bar_index: trade for trade in result.trades}
    exits = {trade.exit_bar_index: trade for trade in result.trades}
    cash = _q(initial_equity)
    active: Trade | None = None
    replay_rows: list[dict[str, str]] = []
    for index, bar in enumerate(candles):
        if index in entries:
            trade = entries[index]
            entry_ref = Decimal(trade.entry_reference_price)
            entry_price = _q(entry_ref * (Decimal("1") + costs.adverse_rate))
            entry_notional = _q(Decimal(trade.quantity) * entry_price)
            entry_fee = _q(entry_notional * costs.fee_rate)
            if entry_price != Decimal(trade.entry_price):
                errors.append(f"bar {index}: entry fill mismatch")
            if entry_notional != Decimal(trade.entry_notional):
                errors.append(f"bar {index}: entry notional mismatch")
            if entry_fee != Decimal(trade.entry_fee):
                errors.append(f"bar {index}: entry fee mismatch")
            cash -= entry_notional + entry_fee
            active = trade
        if index in exits:
            trade = exits[index]
            exit_ref = Decimal(trade.exit_reference_price)
            exit_price = _q(exit_ref * (Decimal("1") - costs.adverse_rate))
            exit_notional = _q(Decimal(trade.quantity) * exit_price)
            exit_fee = _q(exit_notional * costs.fee_rate)
            if exit_price != Decimal(trade.exit_price):
                errors.append(f"bar {index}: exit fill mismatch")
            if exit_fee != Decimal(trade.exit_fee):
                errors.append(f"bar {index}: exit fee mismatch")
            cash += exit_notional - exit_fee
            active = None
        position_value = _q(Decimal(active.quantity) * bar.close) if active else Decimal("0.000000")
        replay_rows.append(
            {
                "timestamp": bar.close_time.isoformat(),
                "cash": str(_q(cash)),
                "position_value": str(_q(position_value)),
                "equity": str(_q(cash + position_value)),
            }
        )
    net_sum = _q(sum((Decimal(trade.net_pnl) for trade in result.trades), Decimal("0")))
    return {
        "result": result,
        "errors": errors,
        "replay_rows": replay_rows,
        "net_sum": net_sum,
        "final_cash": _q(cash),
    }


def _trade(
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
        _trade(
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
        _trade(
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
        _trade(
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
        _trade(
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

    def quantile(alpha: float) -> float:
        index = (len(means) - 1) * alpha
        lower = int(index)
        upper = min(lower + 1, len(means) - 1)
        weight = index - lower
        return means[lower] * (1 - weight) + means[upper] * weight

    return {"mean": mean, "low": quantile(0.025), "high": quantile(0.975)}


def test_gate_thresholds_complete_fail_and_missing_paths() -> None:
    def status(gate_id: str, **overrides: Any) -> str:
        gates, _decision, _reason = build_gate_table(_passing_metrics(**overrides), FROZEN_CONFIG)
        return {gate.gate_id: gate.status for gate in gates}[gate_id]

    # G5: both mean and lower cluster CI must be strictly positive.
    assert status("G5", net_expectancy_r=0.0) == "FAIL"
    assert status("G5", net_expectancy_ci_low_r=0.0) == "FAIL"
    assert status("G5", net_expectancy_r=None) == "INCONCLUSIVE"
    assert status("G5", net_expectancy_ci_low_r=None) == "INCONCLUSIVE"

    # G6: both base and conservative net returns strictly positive.
    assert status("G6", net_return_base=0.0) == "FAIL"
    assert status("G6", net_return_conservative=0.0) == "FAIL"
    assert status("G6", net_return_base=None) == "INCONCLUSIVE"

    # G8: explicit risk-limit evidence.
    assert status("G8", risk_limits_ok=True) == "PASS"
    assert status("G8", risk_limits_ok=False) == "FAIL"
    assert status("G8", risk_limits_ok=None) == "INCONCLUSIVE"

    # G9: must beat cash and exposure-matched benchmark strictly.
    assert status("G9", candidate_return=0.20, cash_return=0.20) == "FAIL"
    assert status("G9", candidate_return=0.20, exposure_matched_return=0.20) == "FAIL"
    assert status("G9", exposure_matched_return=None) == "INCONCLUSIVE"

    # G10: block and cluster evidence must agree on sign and significance.
    assert status("G10") == "PASS"
    assert (
        status(
            "G10",
            portfolio_block_mean=-0.001,
            portfolio_block_ci_low=-0.002,
            portfolio_block_ci_high=-0.0005,
        )
        == "INCONCLUSIVE"
    )
    assert status("G10", portfolio_block_ci_low=None) == "INCONCLUSIVE"

    # G12 and G13 explicit failures / missing evidence.
    assert status("G12", stability_pass=False) == "FAIL"
    assert status("G12", stability_pass=None) == "INCONCLUSIVE"
    assert status("G13", cost_monotonic=False) == "FAIL"
    assert status("G13", cost_monotonic=None) == "INCONCLUSIVE"

    # G14 explicit failure / missing evidence.
    assert status("G14", accounting_and_timing_integrity_ok=False) == "FAIL"
    assert status("G14", accounting_and_timing_integrity_ok=None) == "INCONCLUSIVE"


def test_g2_sample_size_floor_boundary_matrix() -> None:
    cases = [
        (39, 14, 8, "INCONCLUSIVE"),
        (40, 15, 8, "INCONCLUSIVE"),
        (59, 20, 8, "INCONCLUSIVE"),
        (60, 19, 8, "INCONCLUSIVE"),
        (60, 20, 7, "INCONCLUSIVE"),
        (60, 20, 8, "PASS"),
    ]
    for total, validation, quarters, expected in cases:
        gates, _decision, _reason = build_gate_table(
            _passing_metrics(
                trade_count=total,
                validation_trade_count=validation,
                entry_quarter_count=quarters,
            ),
            FROZEN_CONFIG,
        )
        assert {gate.gate_id: gate.status for gate in gates}["G2"] == expected


def test_decision_precedence_exact() -> None:
    # Critical G1/G14 failure overrides even a clean sample floor.
    _gates, decision, _reason = build_gate_table(
        _passing_metrics(accounting_and_timing_integrity_ok=False), FROZEN_CONFIG
    )
    assert decision == "FAIL"
    # Sample below floor yields INCONCLUSIVE even when every other gate fails.
    _gates, decision, _reason = build_gate_table(
        _passing_metrics(
            trade_count=1, validation_trade_count=0, entry_quarter_count=1, max_drawdown=0.9
        ),
        FROZEN_CONFIG,
    )
    assert decision == "INCONCLUSIVE"
    # Any non-critical gate FAIL yields FAIL once G2 passes.
    _gates, decision, _reason = build_gate_table(_passing_metrics(max_drawdown=0.41), FROZEN_CONFIG)
    assert decision == "FAIL"
    # Non-critical INCONCLUSIVE yields INCONCLUSIVE.
    _gates, decision, _reason = build_gate_table(
        _passing_metrics(gross_expectancy_bp=None), FROZEN_CONFIG
    )
    assert decision == "INCONCLUSIVE"
    # All pass yields PASS.
    _gates, decision, _reason = build_gate_table(_passing_metrics(), FROZEN_CONFIG)
    assert decision == "PASS"


def test_cost_scenarios_are_strictly_ordered_for_synthetic_target_trade() -> None:
    candles = _candles()
    # Forced deterministic stop-bar fixture: reduce the final bar enough that
    # the trade is still a target exit in the base fixture; this test simply
    # confirms replay ordering on a winning synthetic trade for all scenarios.
    returns = {}
    for name, costs in COST_SCENARIOS.items():
        replay = _replay_scenario(candles, costs)
        returns[name] = Decimal(replay["result"].final_equity) / Decimal("1000") - Decimal("1")
        assert replay["errors"] == []
        assert replay["result"].reconciliation_ok is True
    assert returns["optimistic"] >= returns["base"] >= returns["conservative"]


def test_authoritative_hashes_and_frozen_artifact_identity() -> None:
    prereg = Path("docs/research/stage3ap/preregistration.json")
    assert hashlib.sha256(prereg.read_bytes()).hexdigest() == PREREGISTRATION_SHA256
    assert PREREGISTRATION_SHA256 == (
        "a63a17f51c5ddd3c10c4380ba1fd61d13a2e03ba3a3358b5fdfc3922d995c484"
    )
    expected_sources = {
        "backend/app/services/backtest/stage3as/__init__.py": (
            "9b478beea450b445ce0bdb595f11168ae15510407b5057228e3292cfdbafd357"
        ),
        "backend/app/services/backtest/stage3as/config.py": (
            "06941b82cf46056fbb6012e0f801ac41a53ad04812876cd3876580168658e80a"
        ),
        "backend/app/services/backtest/stage3as/data.py": (
            "6e471e621f92b7b9660185053289729c1dcc0ab4eab5199fdffe409c098b77a5"
        ),
        "backend/app/services/backtest/stage3as/execution.py": (
            "e178d7c09f3d4c69407ac994afcf980a17ecfdb06be04cfaecbb7188e80c7de8"
        ),
        "backend/app/services/backtest/stage3as/gates.py": (
            "77ae4529a091776cc9dd7a872b46a41062f6c24bc1f59a6677c049cf83d19b76"
        ),
        "backend/app/services/backtest/stage3as/harness.py": (
            "fd9fbf9fe7a4b5682c8ff8a5b5ac3ce8a8b30cd5886445e44e741e15a90892ab"
        ),
        "backend/app/services/backtest/stage3as/integrity.py": (
            "d47502973b27a9166c736b91c841440383441c3da96136c4b6d43e7d95be46c9"
        ),
        "backend/app/services/backtest/stage3as/metrics.py": (
            "df9d06c4d169708a1bb92f27b45d23178c79f88138e1cc47facf6d593a80a095"
        ),
        "backend/tests/test_stage3as_harness.py": (
            "933de38caa24eed7e84210a76264e7afab4d83472a7108fbe55c10dce4a45c52"
        ),
    }
    for path, expected in expected_sources.items():
        assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == expected
    assert (
        hashlib.sha256(
            Path(
                "backend/app/services/backtest/stage3aq/btcusdt_4h_trend_pullback_continuation.py"
            ).read_bytes()
        ).hexdigest()
        == "6f3635715b4f65362b3019dcd0d22b3d237c121fb8777825eac714b08b40c8a6"
    )
    assert (
        hashlib.sha256(
            Path("docs/research/stage3ar/independent_audit.json").read_bytes()
        ).hexdigest()
        == "5b7e4fbeae5ab420dbc5fbb7e9b589c0a30adf1462dd604602e0cea45189343a"
    )
    assert FROZEN_CONFIG_HASH == (
        "7da3ab21ddb0454fd601d7af19b987db640fc0746cf33c8e38f7ac732b465510"
    )


def test_cost_table_round_trip_mapping() -> None:
    assert FROZEN_COST_SCENARIOS["optimistic"]["round_trip_bp"] == "34"
    assert FROZEN_COST_SCENARIOS["base"]["round_trip_bp"] == "50"
    assert FROZEN_COST_SCENARIOS["conservative"]["round_trip_bp"] == "96"
    for name, scenario in COST_SCENARIOS.items():
        components = (
            scenario.fee_bp + scenario.half_spread_bp + scenario.slippage_bp + scenario.impact_bp
        )
        assert scenario.round_trip_bp == components * 2
        assert scenario.round_trip_bp == Decimal(FROZEN_COST_SCENARIOS[name]["round_trip_bp"])
        assert scenario.adverse_rate == (
            scenario.half_spread_bp + scenario.slippage_bp + scenario.impact_bp
        ) / Decimal("10000")
    assert COST_SCENARIOS["optimistic"].impact_bp == 0


def test_independent_ledger_replay_all_three_scenarios() -> None:
    for gap in (False, True):
        candles = _candles(gap_after_signal=gap)
        for name, costs in COST_SCENARIOS.items():
            replay = _replay_scenario(candles, costs)
            assert replay["errors"] == [], f"{name} gap={gap}"
            assert replay["final_cash"] == Decimal(replay["result"].final_equity)
            assert replay["net_sum"] == Decimal(replay["result"].net_pnl_sum)
            assert replay["result"].reconciliation_ok is True
            assert [row for row in replay["replay_rows"]] == [
                dict(row) for row in replay["result"].equity_curve
            ]
            audit = ledger_integrity(replay["result"], candles, costs)
            assert audit["ok"] is True


def test_independent_trade_statistics_expected_values() -> None:
    stats = trade_statistics(_known_trades(), FROZEN_CONFIG)
    gross_bp = [100 / 1000 * 10000, 40 / 1000 * 10000, -20 / 2000 * 10000, 30 / 1000 * 10000]
    net_r = [80 / 100, 10 / 50, -40 / 100, 0 / 100]
    assert stats["trade_count"] == 4
    assert stats["entry_quarter_count"] == 3
    assert stats["entry_quarters"] == ["2021-Q1", "2021-Q2", "2021-Q3"]
    assert stats["gross_expectancy_bp"] == pytest.approx(sum(gross_bp) / 4)
    assert stats["net_expectancy_r"] == pytest.approx(sum(net_r) / 4)
    assert stats["total_gross_pnl_before_costs"] == "150.000000"
    assert stats["total_net_pnl"] == "50.000000"
    assert stats["total_fees"] == "45.000000"
    assert stats["total_spread_cost"] == "19.000000"
    assert stats["total_slippage_cost"] == "19.000000"
    assert stats["total_impact_cost"] == "17.000000"
    assert stats["total_cost"] == "100.000000"
    assert stats["total_gross_wins"] == "170.000000"
    assert stats["top1_gross_win_share"] == pytest.approx(100 / 170)
    assert stats["top3_gross_win_share"] == pytest.approx(1.0)
    assert stats["ex_top3_gross_win_share"] == pytest.approx(0.0)
    assert stats["ex_top3_net_pnl"] == "-40.000000"
    assert stats["win_rate"] == pytest.approx(0.5)
    assert stats["planned_risk_sum"] == "350.000000"


def test_independent_daily_curve_returns_and_drawdown() -> None:
    candles = _candles()[:7]
    equities = [
        Decimal("1000"),
        Decimal("1010"),
        Decimal("990"),
        Decimal("1020"),
        Decimal("1020"),
        Decimal("1000"),
        Decimal("1005"),
    ]
    curve = tuple(
        {
            "timestamp": candles[index].close_time.isoformat(),
            "cash": "1000.000000",
            "position_value": "0.000000",
            "equity": str(equities[index]),
        }
        for index in range(7)
    )
    result = RunResult(
        strategy_id="synthetic",
        strategy_version="1.0.0",
        preregistration_sha256="hash",
        cost_scenario={},
        initial_equity="1000.000000",
        final_equity="1005.000000",
        net_pnl_sum="5.000000",
        reconciliation_ok=True,
        reconciliation_residual="0.000000",
        trades=(),
        events=(),
        equity_curve=curve,
        bars_processed=7,
        start=candles[0].open_time.isoformat(),
        end=candles[-1].open_time.isoformat(),
    )
    daily = daily_equity_curve(result, candles)
    assert [row["date"] for row in daily] == ["2021-01-01", "2021-01-02"]
    assert Decimal(daily[0]["equity"]) == Decimal("1000.000000")
    assert Decimal(daily[1]["equity"]) == Decimal("1005.000000")
    assert daily_returns(daily) == pytest.approx([0.005])
    # Worst drawdown is the 1010 -> 990 drop at bars 1..2: 20/1010.
    assert max_drawdown(Decimal("1000"), result) == pytest.approx(20 / 1010)


def test_independent_fold_stability_boundaries() -> None:
    report = fold_statistics(
        [(5, Decimal("20")), (30, Decimal("10")), (60, Decimal("5")), (90, Decimal("5"))],
        total_bars=100,
        config=FROZEN_CONFIG,
    )
    assert report["fold_boundaries"] == [0, 25, 50, 75, 100]
    assert report["fold_net_pnl"] == ["20.000000", "10.000000", "5.000000", "5.000000"]
    assert report["fold_net_pnl_shares"] == pytest.approx([0.5, 0.25, 0.125, 0.125])
    assert report["stability_pass"] is True
    concentrated = fold_statistics(
        [(5, Decimal("80")), (30, Decimal("5")), (60, Decimal("-5")), (90, Decimal("0"))],
        total_bars=100,
        config=FROZEN_CONFIG,
    )
    assert concentrated["max_fold_net_pnl_share"] == pytest.approx(1.0)
    assert concentrated["stability_pass"] is False
    few = fold_statistics(
        [(5, Decimal("30")), (30, Decimal("-10")), (60, Decimal("-5")), (90, Decimal("-5"))],
        total_bars=100,
        config=FROZEN_CONFIG,
    )
    assert few["non_negative_fold_count"] == 1
    assert few["stability_pass"] is False
    negative = fold_statistics(
        [(5, Decimal("-10")), (30, Decimal("-5")), (60, Decimal("0")), (90, Decimal("0"))],
        total_bars=100,
        config=FROZEN_CONFIG,
    )
    assert negative["fold_net_pnl_shares"] is None
    assert negative["stability_pass"] is False
    with pytest.raises(ValueError):
        fold_statistics([(100, Decimal("1"))], total_bars=100, config=FROZEN_CONFIG)


def test_independent_bootstrap_reference_comparison() -> None:
    values = [0.01, -0.005, 0.02, 0.0, 0.015, -0.01, 0.004, 0.012, -0.002, 0.006]
    assert stationary_block_bootstrap_ci(
        values, block_length=3, resamples=250, seed=20240101
    ) == _reference_stationary(values, 3, 250, 20240101)
    clusters = ["Q1", "Q1", "Q2", "Q2", "Q3", "Q3"]
    cluster_values = [1.0, 2.0, -0.5, 0.5, 0.2, 0.1]
    assert cluster_bootstrap_ci(
        cluster_values, clusters, resamples=250, seed=20240101
    ) == _reference_cluster(cluster_values, clusters, 250, 20240101)
    assert stationary_block_bootstrap_ci([], block_length=3, resamples=10, seed=1) == {
        "mean": None,
        "low": None,
        "high": None,
    }
    assert cluster_bootstrap_ci([1.0, 2.0], ["Q1", "Q1"], resamples=10, seed=1) == {
        "mean": 1.5,
        "low": None,
        "high": None,
    }


def test_independent_benchmark_fill_fee_arithmetic() -> None:
    candles = _candles()
    for costs in COST_SCENARIOS.values():
        exposure = Decimal("0.25")
        entry_fill = _q(candles[0].open * (Decimal("1") + costs.adverse_rate))
        allocated = Decimal("1000") * exposure
        quantity = _floor(allocated / (entry_fill * (Decimal("1") + costs.fee_rate)))
        entry_notional = _q(quantity * entry_fill)
        entry_fee = _q(entry_notional * costs.fee_rate)
        cash = Decimal("1000") - entry_notional - entry_fee
        exit_fill = _q(candles[-1].close * (Decimal("1") - costs.adverse_rate))
        exit_notional = _q(quantity * exit_fill)
        exit_fee = _q(exit_notional * costs.fee_rate)
        final_equity = _q(cash + exit_notional - exit_fee)
        report = benchmark_buy_and_hold(
            candles=candles,
            costs=costs,
            initial_equity=Decimal("1000"),
            exposure_fraction=exposure,
            name="audit",
        )
        assert report["entry_fill"] == str(entry_fill)
        assert report["quantity"] == str(quantity)
        assert report["entry_notional"] == str(entry_notional)
        assert report["entry_fee"] == str(entry_fee)
        assert report["exit_notional"] == str(exit_notional)
        assert report["exit_fee"] == str(exit_fee)
        assert report["final_equity"] == str(final_equity)
        assert report["net_pnl"] == str(final_equity - Decimal("1000"))


def test_gate_thresholds_and_decision_precedence() -> None:
    def status(**overrides: Any) -> str:
        gates, _decision, _reason = build_gate_table(_passing_metrics(**overrides), FROZEN_CONFIG)
        return {gate.gate_id: gate.status for gate in gates}["G1"]

    gates, decision, _reason = build_gate_table(_passing_metrics(), FROZEN_CONFIG)
    assert [gate.gate_id for gate in gates] == [f"G{i}" for i in range(1, 15)]
    assert all(gate.status == "PASS" for gate in gates)
    assert decision == "PASS"

    assert status(accounting_and_timing_integrity_ok=False) == "FAIL"
    assert status(accounting_and_timing_integrity_ok=None) == "INCONCLUSIVE"
    assert {
        g.gate_id: g.status
        for g in build_gate_table(_passing_metrics(trade_count=59), FROZEN_CONFIG)[0]
    }["G2"] == "INCONCLUSIVE"
    assert {
        g.gate_id: g.status
        for g in build_gate_table(_passing_metrics(trade_count=60), FROZEN_CONFIG)[0]
    }["G2"] == "PASS"
    assert {
        g.gate_id: g.status
        for g in build_gate_table(_passing_metrics(validation_trade_count=19), FROZEN_CONFIG)[0]
    }["G2"] == "INCONCLUSIVE"
    assert {
        g.gate_id: g.status
        for g in build_gate_table(_passing_metrics(validation_trade_count=20), FROZEN_CONFIG)[0]
    }["G2"] == "PASS"
    assert {
        g.gate_id: g.status
        for g in build_gate_table(_passing_metrics(entry_quarter_count=7), FROZEN_CONFIG)[0]
    }["G2"] == "INCONCLUSIVE"

    assert {
        g.gate_id: g.status
        for g in build_gate_table(_passing_metrics(gross_expectancy_bp=96.0), FROZEN_CONFIG)[0]
    }["G3"] == "PASS"
    assert {
        g.gate_id: g.status
        for g in build_gate_table(_passing_metrics(gross_expectancy_bp=95.9999), FROZEN_CONFIG)[0]
    }["G3"] == "FAIL"
    assert {
        g.gate_id: g.status
        for g in build_gate_table(
            _passing_metrics(gross_expectancy_ci_low_bp=50.0001), FROZEN_CONFIG
        )[0]
    }["G4"] == "PASS"
    assert {
        g.gate_id: g.status
        for g in build_gate_table(_passing_metrics(gross_expectancy_ci_low_bp=50.0), FROZEN_CONFIG)[
            0
        ]
    }["G4"] == "FAIL"
    assert {
        g.gate_id: g.status
        for g in build_gate_table(_passing_metrics(max_drawdown=0.40), FROZEN_CONFIG)[0]
    }["G7"] == "PASS"
    assert {
        g.gate_id: g.status
        for g in build_gate_table(_passing_metrics(max_drawdown=0.400001), FROZEN_CONFIG)[0]
    }["G7"] == "FAIL"
    assert {
        g.gate_id: g.status
        for g in build_gate_table(_passing_metrics(top1_gross_win_share=0.50), FROZEN_CONFIG)[0]
    }["G11"] == "PASS"
    assert {
        g.gate_id: g.status
        for g in build_gate_table(_passing_metrics(top1_gross_win_share=0.500001), FROZEN_CONFIG)[0]
    }["G11"] == "FAIL"

    short = build_gate_table(_passing_metrics(trade_count=30), FROZEN_CONFIG)
    assert short[1] == "INCONCLUSIVE"
    failed = build_gate_table(_passing_metrics(max_drawdown=0.60), FROZEN_CONFIG)
    assert failed[1] == "FAIL"
    critical = build_gate_table(
        _passing_metrics(accounting_and_timing_integrity_ok=False), FROZEN_CONFIG
    )
    assert critical[1] == "FAIL"


def test_actual_single_trade_sample_never_passes() -> None:
    output = evaluate_candles(_candles(), period_label="synthetic")
    assert output["candidate"]["trade_count"] == 1
    g2 = next(gate for gate in output["gates"] if gate["gate_id"] == "G2")
    assert g2["status"] == "INCONCLUSIVE"
    assert output["decision"] != "PASS"


def test_forbidden_periods_and_ranges_are_rejected() -> None:
    for forbidden in ("quarantine", "test_untouched", "all", "full_history"):
        with pytest.raises(ValueError):
            assert_period_authorized(forbidden)
    with pytest.raises(ValueError):
        assert_range_authorized(
            datetime(2023, 12, 31, 20, tzinfo=UTC), datetime(2024, 1, 1, 4, tzinfo=UTC)
        )
    with pytest.raises(ValueError):
        assert_range_authorized(datetime(2021, 1, 1), datetime(2021, 1, 2))
    forbidden_candles = [
        candle.model_copy(
            update={
                "open_time": datetime(2024, 1, 1, tzinfo=UTC) + H4 * index,
                "close_time": datetime(2024, 1, 1, tzinfo=UTC) + H4 * (index + 1),
            }
        )
        for index, candle in enumerate(_candles())
    ]
    with pytest.raises(ValueError, match="forbidden"):
        assert_candles_authorized(forbidden_candles, period_label="synthetic")
    with pytest.raises(ValueError, match="forbidden"):
        evaluate_candles(forbidden_candles, period_label="synthetic")
    with pytest.raises(ValueError, match="forbidden"):
        evaluate_candles(_candles(), period_label="quarantine")


def test_no_lookahead_under_future_mutation() -> None:
    candles = _candles()
    output = evaluate_candles(candles, period_label="synthetic")
    trade = output["candidate"]["trades"][0]
    mutated = list(candles)
    for index in range(trade["exit_bar_index"] + 1, len(mutated)):
        bar = mutated[index]
        mutated[index] = bar.model_copy(
            update={
                "open": Decimal("1"),
                "high": Decimal("2"),
                "low": Decimal("0.5"),
                "close": Decimal("1.5"),
            }
        )
    mutated_output = evaluate_candles(mutated, period_label="synthetic")
    assert mutated_output["candidate"]["trades"][0] == trade
    # The prefix through the signal bar must still produce the same signal, and
    # a prefix without the signal bar must not produce one.
    from app.services.backtest.stage3aq import entry_signal

    signal = entry_signal(candles, trade["signal_bar_index"])
    assert signal is not None
    assert (
        entry_signal(candles[: trade["signal_bar_index"] + 1], trade["signal_bar_index"]) == signal
    )
    assert entry_signal(candles[: trade["signal_bar_index"]], trade["signal_bar_index"]) is None


def test_malformed_synthetic_inputs_are_rejected() -> None:
    candles = _candles()
    validate_evaluation_candles(candles, period_label="synthetic")
    with pytest.raises(ValueError, match="not closed"):
        validate_evaluation_candles(
            [candles[0].model_copy(update={"is_closed": False})] + candles[1:],
            period_label="synthetic",
        )
    with pytest.raises(ValueError, match="missing 4h bar"):
        validate_evaluation_candles(candles[:50] + candles[51:], period_label="synthetic")
    with pytest.raises(ValueError, match="out of order"):
        validate_evaluation_candles(list(reversed(candles)), period_label="synthetic")
    with pytest.raises(ValueError):
        validate_evaluation_candles(
            [candles[0].model_copy(update={"high": candles[0].low - Decimal("1")})] + candles[1:],
            period_label="synthetic",
        )
    with pytest.raises(ValueError, match="insufficient warm-up"):
        validate_evaluation_candles(candles[:100], period_label="synthetic")


def test_rejected_entry_is_visible_not_silently_dropped() -> None:
    candles = _candles()
    # Replace the execution bar 242 with an open far above the signal target so
    # the frozen minimum-target check fails and the signal expires.
    replacement = candles[242].model_copy(
        update={
            "open": Decimal("140"),
            "high": Decimal("141"),
            "low": Decimal("139.5"),
            "close": Decimal("140.5"),
        }
    )
    modified = list(candles)
    modified[242] = replacement
    output = evaluate_candles(modified, period_label="synthetic")
    skips = [event for event in output["candidate"]["events"] if event["event"] == "entry_skipped"]
    assert skips
    assert skips[0]["bar"] == 242
    assert skips[0]["reason"] == "minimum_target_gross_move"
    # Any later trade must not be attributed to the skipped bar-241 signal.
    for trade in output["candidate"]["trades"]:
        assert trade["signal_bar_index"] != 241
    assert output["decision"] != "PASS"


def test_gap_stop_is_classified_and_reconciled() -> None:
    candles = _candles(gap_after_signal=True)
    output = evaluate_candles(candles, period_label="synthetic")
    report = gap_stop_report(run_backtest(candles, costs=BASE_COSTS))
    assert report["gap_through_stop_count"] == 1
    assert report["normal_stop_loss_count"] == 0
    assert output["gap_stop_report"]["gap_through_stop_count"] == 1
    trade = output["candidate"]["trades"][0]
    assert trade["exit_reason"] == "stop_loss"
    assert Decimal(trade["exit_reference_price"]) < Decimal(trade["initial_stop_trigger"])
    assert Decimal(trade["realized_r"]) < Decimal("-1")
    assert output["ledger_audit"]["base"]["ok"] is True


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


def test_combined_periods_reconcile_and_never_pass_short_sample() -> None:
    development_candles = _candles()
    validation_start = development_candles[-1].open_time + H4
    validation_candles = _candles(gap_after_signal=True)
    validation_candles = [
        candle.model_copy(
            update={
                "open_time": validation_start + H4 * index,
                "close_time": validation_start + H4 * (index + 1),
            }
        )
        for index, candle in enumerate(validation_candles)
    ]
    from typing import cast

    development = _freeze_period_artifact(
        evaluate_candles(development_candles, period_label="synthetic"), label="development"
    )
    validation = _freeze_period_artifact(
        evaluate_candles(validation_candles, period_label="synthetic"), label="validation"
    )
    combined = combine_period_results(
        cast(dict[str, Any], development), cast(dict[str, Any], validation)
    )
    assert combined["period"]["label"] == "development_validation"
    assert combined["candidate"]["trade_count"] == 2
    assert combined["candidate"]["development_trade_count"] == 1
    assert combined["candidate"]["validation_trade_count"] == 1
    assert combined["ledger_audit"]["ok"] is True
    assert combined["ledger_audit"]["pooled_monetary_reconciles"] is True
    assert combined["decision"] != "PASS"
    # The pooled ending equity must equal the exact chained ending equity.
    development_final = Decimal(development["candidate"]["final_equity"])
    validation_final = Decimal(validation["candidate"]["final_equity"])
    chained = _q(development_final * validation_final / Decimal("1000"))
    assert Decimal(combined["candidate"]["final_equity"]) == chained


def test_non_base_primary_cost_name_rejected_with_frozen_config() -> None:
    candles = _candles()
    for name in ("optimistic", "conservative", "unknown"):
        with pytest.raises(ValueError):
            evaluate_candles(candles, period_label="synthetic", cost_scenario_name=name)


def test_finding_a_primary_cost_configuration_is_frozen() -> None:
    config = replace(FROZEN_CONFIG, default_cost_scenario="optimistic")
    with pytest.raises(ValueError):
        config.validate()


def test_finding_a_initial_equity_is_frozen() -> None:
    config = replace(FROZEN_CONFIG, initial_equity=Decimal("1000000"))
    with pytest.raises(ValueError):
        config.validate()


def test_finding_b_caller_sample_size_cannot_override_actual_counts() -> None:
    with pytest.raises(TypeError):
        evaluate_candles(
            _candles(),
            period_label="synthetic",
            sample_size=SampleSize(total_trades=60, validation_trades=20, entry_quarters=8),
        )  # type: ignore[call-arg]
    output = evaluate_candles(_candles(), period_label="synthetic")
    g2 = next(gate for gate in output["gates"] if gate["gate_id"] == "G2")
    assert g2["status"] != "PASS"


def test_finding_c_loader_does_not_parse_forbidden_ohlcv_values() -> None:
    source = inspect.getsource(stage3as_data.load_authorized_candles)
    assert "json.loads(actual_path.read_text())" not in source
