"""Independent Stage 3AR audit tests for the Stage 3AQ implementation.

These tests deliberately do not use the strategy's indicator helpers to build
their expected values. Indicators, fills, sizes, and accounting are recomputed
with independent loops and Decimal arithmetic from the frozen Stage 3AP rules.

Synthetic fixtures only. No historical dataset is loaded.
"""

from __future__ import annotations

import random
from datetime import UTC, datetime, timedelta, timezone
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal
from pathlib import Path

import pytest

from app.schemas.market_data import CandleData, Timeframe
from app.services.backtest.registry import default_registry
from app.services.backtest.stage3aq import btcusdt_4h_trend_pullback_continuation as strategy
from app.services.backtest.stage3aq.btcusdt_4h_trend_pullback_continuation import (
    BASE_COSTS,
    CONSERVATIVE_COSTS,
    OPTIMISTIC_COSTS,
    PREREGISTRATION_SHA256,
    STRATEGY_ID,
    entry_signal,
    is_pullback,
    is_stabilization,
    passes_minimum_target,
    run_backtest,
    validate_candles,
)

START = datetime(2021, 1, 1, tzinfo=UTC)
H4 = timedelta(hours=4)
Q = Decimal("0.000001")


def _q(value: Decimal) -> Decimal:
    return value.quantize(Q, rounding=ROUND_HALF_UP)


def _floor_to_step(value: Decimal) -> Decimal:
    return (value / Q).to_integral_value(rounding=ROUND_DOWN) * Q


def _bar(
    index: int,
    *,
    open_: Decimal | None = None,
    high: Decimal | None = None,
    low: Decimal | None = None,
    close: Decimal | None = None,
    symbol: str = "BTCUSDT",
    timeframe: Timeframe = Timeframe.H4,
    is_closed: bool = True,
    volume: Decimal = Decimal("1"),
    open_time: datetime | None = None,
    close_time: datetime | None = None,
) -> CandleData:
    centre = Decimal("100") + Decimal("0.01") * index
    open_time = open_time or START + H4 * index
    close_time = close_time or open_time + H4
    return CandleData(
        symbol=symbol,
        timeframe=timeframe,
        open_time=open_time,
        close_time=close_time,
        open=open_ if open_ is not None else centre - Decimal("0.05"),
        high=high if high is not None else centre + Decimal("0.10"),
        low=low if low is not None else centre - Decimal("0.10"),
        close=close if close is not None else centre,
        volume=volume,
        is_closed=is_closed,
    )


def _fixture(n: int = 320) -> list[CandleData]:
    candles = [_bar(i) for i in range(n)]
    # A prior-window high that is excluded from bar 229's own high.
    candles[220] = candles[220].model_copy(update={"high": Decimal("110")})
    # Pullback plus stabilization at the first eligible signal index.
    candles[229] = candles[229].model_copy(
        update={
            "open": Decimal("102.5"),
            "high": Decimal("103.5"),
            "low": Decimal("102.4"),
            "close": Decimal("103"),
        }
    )
    # Next-open entry bar.
    if n > 230:
        candles[230] = candles[230].model_copy(
            update={
                "open": Decimal("103.2"),
                "high": Decimal("103.5"),
                "low": Decimal("103.0"),
                "close": Decimal("103.3"),
            }
        )
    return candles


def _with_bar(candles: list[CandleData], index: int, **updates: object) -> list[CandleData]:
    result = list(candles)
    result[index] = result[index].model_copy(update=updates)
    return result


def _sma(candles: list[CandleData], index: int, period: int = 200) -> Decimal:
    window = candles[index - period + 1 : index + 1]
    return sum((bar.close for bar in window), Decimal("0")) / Decimal(period)


def _atr(candles: list[CandleData], index: int, period: int = 20) -> Decimal:
    ranges: list[Decimal] = []
    for cursor in range(index - period + 1, index + 1):
        bar = candles[cursor]
        previous_close = candles[cursor - 1].close
        ranges.append(
            max(
                bar.high - bar.low,
                abs(bar.high - previous_close),
                abs(bar.low - previous_close),
            )
        )
    return sum(ranges, Decimal("0")) / Decimal(period)


def _prior_high(candles: list[CandleData], index: int, lookback: int = 30) -> Decimal:
    return max(bar.high for bar in candles[index - lookback : index])


def _expected_entry_and_size(
    candles: list[CandleData], costs: Decimal = BASE_COSTS.adverse_rate
) -> tuple[Decimal, Decimal, Decimal, Decimal, Decimal]:
    signal_bar = 229
    entry_bar = 230
    entry_reference = candles[entry_bar].open
    entry_price = _q(entry_reference * (Decimal("1") + costs))
    stop_trigger = _q(entry_price - Decimal("2.0") * _atr(candles, signal_bar))
    stop_fill = _q(stop_trigger * (Decimal("1") - costs))
    risk_per_unit = entry_price - stop_fill
    equity = Decimal("1000")
    planned_risk = equity * Decimal("0.01")
    raw_size = planned_risk / risk_per_unit
    exposure_size = equity * Decimal("0.50") / entry_price
    cash_size = equity / (entry_price * (Decimal("1") + BASE_COSTS.fee_rate))
    size = _floor_to_step(min(raw_size, exposure_size, cash_size))
    return entry_price, stop_trigger, stop_fill, risk_per_unit, size


def test_independent_indicator_values_and_signal_time() -> None:
    candles = _fixture()
    assert _sma(candles, 229) == Decimal("101.29855")
    assert _sma(candles, 199) == Decimal("100.995")
    assert _atr(candles, 229) == Decimal("0.636")
    assert _prior_high(candles, 229) == Decimal("110")

    signal = entry_signal(candles, 229)
    assert signal is not None
    assert signal.signal_bar_index == 229
    assert signal.sma200 == Decimal("101.29855")
    assert signal.sma200_lag == Decimal("100.995")
    assert signal.atr20 == Decimal("0.636")
    assert signal.prior_high_30 == Decimal("110")
    assert signal.target_price == Decimal("110")
    assert signal.signal_close == Decimal("103")
    assert signal.signal_timestamp == candles[229].close_time.isoformat()
    assert entry_signal(candles, 228) is None


def test_independent_threshold_boundaries() -> None:
    prior_high = Decimal("110")
    exact_pullback = prior_high * Decimal("0.96")
    assert is_pullback(exact_pullback, prior_high) is True
    assert is_pullback(exact_pullback + Q, prior_high) is False

    assert is_stabilization(Decimal("100"), Decimal("100")) is False
    assert is_stabilization(Decimal("100") + Q, Decimal("100")) is True

    entry_price = Decimal("103.323840")
    exact_target = entry_price * Decimal("1.02")
    assert passes_minimum_target(exact_target, entry_price) is True
    assert passes_minimum_target(exact_target - Q, entry_price) is False


def test_independent_sizing_stop_and_entry_execution() -> None:
    candles = _fixture()
    expected_entry, expected_stop, expected_stop_fill, risk_per_unit, size = (
        _expected_entry_and_size(candles)
    )
    result = run_backtest(candles, costs=BASE_COSTS)
    trade = result.trades[0]

    assert trade.signal_bar_index == 229
    assert trade.entry_bar_index == 230
    assert trade.entry_reference_price == str(_q(candles[230].open))
    assert Decimal(trade.entry_price) == expected_entry
    assert Decimal(trade.quantity) == size
    assert Decimal(trade.entry_notional) == _q(size * expected_entry)
    assert Decimal(trade.initial_stop_trigger) == expected_stop
    assert Decimal(trade.initial_stop_fill) == expected_stop_fill
    assert Decimal(trade.initial_risk_amount) == _q(size * risk_per_unit)
    assert Decimal(trade.effective_risk_at_entry_pct) == _q(size * risk_per_unit / Decimal("1000"))
    assert Decimal(trade.planned_risk_amount) == Decimal("10")
    assert Decimal(trade.target_price) == Decimal("110")
    assert trade.signal_timestamp == candles[229].close_time.isoformat()
    assert trade.entry_execution_timestamp == candles[230].open_time.isoformat()
    assert trade.entry_execution_timestamp >= trade.signal_timestamp


def test_independent_accounting_reconciles_from_fills() -> None:
    candles = _fixture()
    for costs in (OPTIMISTIC_COSTS, BASE_COSTS, CONSERVATIVE_COSTS):
        result = run_backtest(candles, costs=costs)
        cash = Decimal(result.initial_equity)
        for trade in result.trades:
            quantity = Decimal(trade.quantity)
            entry_reference = Decimal(trade.entry_reference_price)
            entry_price = Decimal(trade.entry_price)
            exit_reference = Decimal(trade.exit_reference_price)
            exit_price = Decimal(trade.exit_price)

            entry_notional = _q(quantity * entry_price)
            entry_fee = _q(entry_notional * costs.fee_rate)
            exit_notional = _q(quantity * exit_price)
            exit_fee = _q(exit_notional * costs.fee_rate)
            expected_net = _q((exit_notional - exit_fee) - (entry_notional + entry_fee))
            expected_gross = _q((exit_reference - entry_reference) * quantity)

            assert entry_price == _q(entry_reference * (Decimal("1") + costs.adverse_rate))
            assert exit_price == _q(exit_reference * (Decimal("1") - costs.adverse_rate))
            assert Decimal(trade.entry_notional) == entry_notional
            assert Decimal(trade.entry_fee) == entry_fee
            assert Decimal(trade.exit_fee) == exit_fee
            assert Decimal(trade.fees) == _q(entry_fee + exit_fee)
            assert Decimal(trade.gross_pnl) == expected_gross
            assert Decimal(trade.net_pnl) == expected_net

            components = (
                Decimal(trade.spread_cost),
                Decimal(trade.slippage_cost),
                Decimal(trade.impact_cost),
            )
            assert all(component >= 0 for component in components)
            assert Decimal(trade.total_cost) == _q(
                Decimal(trade.fees) + sum(components, Decimal("0"))
            )
            assert Decimal(trade.net_pnl) == Decimal(trade.gross_pnl) - Decimal(trade.total_cost)
            cash = _q(cash + expected_net)

        assert cash == Decimal(result.final_equity)
        assert result.reconciliation_ok is True
        assert Decimal(result.final_equity) == Decimal(result.initial_equity) + Decimal(
            result.net_pnl_sum
        )


def test_independent_cost_scenario_mapping_and_non_negative_components() -> None:
    candles = _fixture()
    for costs, round_trip in (
        (OPTIMISTIC_COSTS, Decimal("34")),
        (BASE_COSTS, Decimal("50")),
        (CONSERVATIVE_COSTS, Decimal("96")),
    ):
        result = run_backtest(candles, costs=costs)
        assert result.cost_scenario["round_trip_bp"] == str(round_trip)
        for trade in result.trades:
            components = (
                Decimal(trade.spread_cost),
                Decimal(trade.slippage_cost),
                Decimal(trade.impact_cost),
            )
            assert all(component >= 0 for component in components)
            if costs.name == "optimistic":
                assert Decimal(trade.impact_cost) == 0


def test_independent_optimistic_impact_is_always_zero() -> None:
    rng = random.Random(20261216)
    for _ in range(25):
        candles = []
        close = Decimal("100")
        for index in range(340):
            close = max(
                Decimal("1"),
                close + Decimal(str(rng.uniform(-3.0, 3.4))),
            )
            open_ = close + Decimal(str(rng.uniform(-1.0, 1.0)))
            high = max(open_, close) + Decimal(str(rng.uniform(0.0, 4.0)))
            low = min(open_, close) - Decimal(str(rng.uniform(0.0, 4.0)))
            candles.append(
                _bar(
                    index,
                    open_=open_,
                    high=high,
                    low=max(low, Decimal("0.01")),
                    close=close,
                )
            )
        result = run_backtest(candles, costs=OPTIMISTIC_COSTS)
        for trade in result.trades:
            assert Decimal(trade.impact_cost) == 0
            assert Decimal(trade.total_cost) == (
                Decimal(trade.fees) + Decimal(trade.spread_cost) + Decimal(trade.slippage_cost)
            )


def test_independent_entry_bar_stop_and_gap_stop() -> None:
    candles = _fixture()
    _, stop, _, _, _ = _expected_entry_and_size(candles)

    entry_bar_stop = _with_bar(
        candles,
        230,
        low=stop - Decimal("0.01"),
        close=Decimal("103.3"),
    )
    result = run_backtest(entry_bar_stop, costs=BASE_COSTS)
    trade = result.trades[0]
    assert trade.exit_reason == "stop_loss"
    assert trade.exit_bar_index == 230
    assert Decimal(trade.exit_reference_price) == stop

    gap_open = stop - Decimal("1")
    gap_stop = _with_bar(
        candles,
        231,
        open=gap_open,
        high=gap_open + Decimal("0.05"),
        low=gap_open - Decimal("0.05"),
        close=gap_open,
    )
    result = run_backtest(gap_stop, costs=BASE_COSTS)
    trade = result.trades[0]
    assert trade.exit_reason == "stop_loss"
    assert trade.exit_bar_index == 231
    assert Decimal(trade.exit_reference_price) == _q(gap_open)
    assert Decimal(trade.exit_price) == _q(gap_open * (Decimal("1") - BASE_COSTS.adverse_rate))


def test_independent_target_timing_and_stop_precedence() -> None:
    candles = _fixture()
    _, stop, _, _, _ = _expected_entry_and_size(candles)

    target_close = _with_bar(
        candles,
        235,
        open=Decimal("103"),
        high=Decimal("110.5"),
        low=Decimal("103"),
        close=Decimal("110"),
    )
    target_close = _with_bar(
        target_close,
        236,
        open=Decimal("110.5"),
        high=Decimal("111"),
        low=Decimal("110"),
        close=Decimal("110.5"),
    )
    result = run_backtest(target_close, costs=BASE_COSTS)
    trade = result.trades[0]
    assert trade.exit_reason == "target"
    assert trade.exit_bar_index == 236
    assert trade.exit_signal_timestamp == target_close[235].close_time.isoformat()
    assert Decimal(trade.exit_reference_price) == Decimal("110.5")

    same_bar = _with_bar(
        candles,
        235,
        open=Decimal("103"),
        high=Decimal("111"),
        low=stop - Decimal("0.01"),
        close=Decimal("110.5"),
    )
    result = run_backtest(same_bar, costs=BASE_COSTS)
    trade = result.trades[0]
    assert trade.exit_reason == "stop_loss"
    assert trade.exit_bar_index == 235
    assert Decimal(trade.exit_reference_price) == stop

    intrabar_high = _with_bar(
        candles,
        235,
        open=Decimal("103"),
        high=Decimal("111"),
        low=Decimal("103"),
        close=Decimal("109"),
    )
    result = run_backtest(intrabar_high, costs=BASE_COSTS)
    assert result.trades[0].exit_reason == "time_exit"
    assert result.trades[0].exit_bar_index == 291


def test_independent_trend_break_exit_next_open() -> None:
    candles = _fixture()
    candles[220] = candles[220].model_copy(update={"high": Decimal("130")})
    # A large prior spike widens the stop enough that the stop sits below SMA200.
    result = run_backtest(candles, costs=BASE_COSTS)
    assert result.trades[0].exit_reason == "time_exit"
    assert Decimal(result.trades[0].initial_stop_trigger) < _sma(candles, 235)

    trend = _with_bar(
        candles,
        235,
        open=Decimal("101.2"),
        high=Decimal("101.5"),
        low=Decimal("100.5"),
        close=Decimal("101.0"),
    )
    result = run_backtest(trend, costs=BASE_COSTS)
    trade = result.trades[0]
    assert trade.exit_reason == "trend_break"
    assert trade.exit_bar_index == 236
    assert trade.exit_signal_timestamp == trend[235].close_time.isoformat()
    assert Decimal(trade.exit_reference_price) == trend[236].open


def test_independent_time_exit_boundary_and_end_of_data() -> None:
    result = run_backtest(_fixture(), costs=BASE_COSTS)
    time_exits = [
        event
        for event in result.events
        if event.get("event") == "exit_scheduled" and event.get("reason") == "time_exit"
    ]
    assert all(event["bar"] != 289 for event in time_exits)
    assert time_exits[0]["bar"] == 290
    assert result.trades[0].exit_bar_index == 291
    assert result.trades[0].holding_bars == 61

    short = run_backtest(_fixture(291), costs=BASE_COSTS)
    assert short.trades[0].exit_reason == "end_of_data_liquidation"
    assert short.trades[0].exit_bar_index == 290
    assert short.trades[0].exit_execution_timestamp == _fixture(291)[290].close_time.isoformat()


def test_independent_lookahead_mutation() -> None:
    candles = _fixture()
    signal_before = entry_signal(candles, 229)
    assert signal_before is not None

    mutated = list(candles)
    for index in range(231, len(mutated)):
        mutated[index] = mutated[index].model_copy(
            update={
                "open": Decimal("500"),
                "high": Decimal("501"),
                "low": Decimal("499"),
                "close": Decimal("500"),
            }
        )
    signal_after = entry_signal(mutated, 229)
    assert signal_after == signal_before

    baseline = run_backtest(candles, costs=BASE_COSTS).trades[0]
    changed = run_backtest(mutated, costs=BASE_COSTS).trades[0]
    for field in (
        "entry_bar_index",
        "entry_reference_price",
        "entry_price",
        "quantity",
        "initial_stop_trigger",
        "initial_stop_fill",
        "target_price",
    ):
        assert getattr(baseline, field) == getattr(changed, field)

    current_high_mutation = _with_bar(candles, 229, high=Decimal("999"))
    assert _prior_high(current_high_mutation, 229) == Decimal("110")
    mutated_signal = entry_signal(current_high_mutation, 229)
    assert mutated_signal is not None
    assert mutated_signal.target_price == Decimal("110")


def test_independent_planned_risk_and_minimum_notional_boundary() -> None:
    candles = _fixture()
    result = run_backtest(candles, costs=BASE_COSTS, initial_equity=Decimal("1000.000001"))
    assert Decimal(result.trades[0].planned_risk_amount) == Decimal("10.00000001")

    too_small = run_backtest(candles, costs=BASE_COSTS, initial_equity=Decimal("20"))
    assert too_small.trades == ()
    assert any(
        event.get("event") == "entry_skipped" and event.get("reason") == "minimum_notional"
        for event in too_small.events
    )

    just_enough = run_backtest(candles, costs=BASE_COSTS, initial_equity=Decimal("20.001"))
    assert len(just_enough.trades) == 1
    assert Decimal(just_enough.trades[0].entry_notional) >= Decimal("10")


def test_independent_validation_edge_cases() -> None:
    candles = _fixture()
    with pytest.raises(ValueError, match="insufficient warm-up"):
        validate_candles([])
    with pytest.raises(ValueError, match="insufficient warm-up"):
        validate_candles([candles[0]])
    with pytest.raises(ValueError, match="insufficient warm-up"):
        validate_candles(_fixture(230))

    missing = list(candles)
    del missing[100]
    with pytest.raises(ValueError, match="missing 4h bar"):
        validate_candles(missing)

    duplicate = list(candles)
    duplicate[100] = duplicate[100].model_copy(update={"open_time": candles[99].open_time})
    with pytest.raises(ValueError, match="duplicate timestamp"):
        validate_candles(duplicate)

    out_of_order = list(candles)
    out_of_order[100] = out_of_order[100].model_copy(
        update={"open_time": candles[99].open_time - H4}
    )
    with pytest.raises(ValueError, match="out of order"):
        validate_candles(out_of_order)

    malformed_close = list(candles)
    malformed_close[100] = malformed_close[100].model_copy(
        update={"close_time": malformed_close[100].open_time + timedelta(minutes=5)}
    )
    with pytest.raises(ValueError, match="close_time must be within one second"):
        validate_candles(malformed_close)

    dataset_style = list(candles)
    dataset_style[100] = dataset_style[100].model_copy(
        update={"close_time": dataset_style[100].open_time + H4 - timedelta(milliseconds=1)}
    )
    validate_candles(dataset_style)

    shifted = [
        candle.model_copy(
            update={
                "open_time": candle.open_time + timedelta(minutes=30),
                "close_time": candle.close_time + timedelta(minutes=30),
            }
        )
        for candle in candles
    ]
    with pytest.raises(ValueError, match="align to the 4h UTC grid"):
        validate_candles(shifted)

    naive = list(candles)
    naive[100] = naive[100].model_copy(
        update={
            "open_time": candles[100].open_time.replace(tzinfo=None),
            "close_time": candles[100].close_time.replace(tzinfo=None),
        }
    )
    with pytest.raises(ValueError, match="must be UTC-aware"):
        validate_candles(naive)

    non_utc = list(candles)
    offset = timezone(timedelta(hours=1))
    non_utc[100] = non_utc[100].model_copy(
        update={
            "open_time": candles[100].open_time.astimezone(offset),
            "close_time": candles[100].close_time.astimezone(offset),
        }
    )
    with pytest.raises(ValueError, match="must be UTC-aware"):
        validate_candles(non_utc)


def test_independent_malformed_candle_values_are_rejected() -> None:
    candles = _fixture()

    cases = [
        ({"symbol": "ETHUSDT"}, "expected BTCUSDT"),
        ({"timeframe": Timeframe.H1}, "expected 4h timeframe"),
        ({"is_closed": False}, "not closed"),
        ({"open": Decimal("0")}, "prices must be positive"),
        ({"close": Decimal("-1")}, "prices must be positive"),
        ({"volume": Decimal("-1")}, "volume must be non-negative"),
        ({"high": Decimal("90")}, "high is below"),
        ({"low": Decimal("101")}, "low is above"),
    ]
    for updates, message in cases:
        broken = list(candles)
        broken[100] = broken[100].model_copy(update=updates)
        with pytest.raises(ValueError, match=message):
            validate_candles(broken)


def test_independent_isolation_and_source_dependencies() -> None:
    assert STRATEGY_ID == "btcusdt_4h_trend_pullback_continuation_v1"
    assert PREREGISTRATION_SHA256 == (
        "a63a17f51c5ddd3c10c4380ba1fd61d13a2e03ba3a3358b5fdfc3922d995c484"
    )
    assert STRATEGY_ID not in default_registry

    source_path = Path(strategy.__file__)
    source = source_path.read_text().lower()
    for forbidden in ("stage3al", "donchian", "sqlalchemy", "requests", "httpx", "aiohttp"):
        assert forbidden not in source
