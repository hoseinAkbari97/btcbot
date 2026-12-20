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


def _rising_pullback_series(
    prior_high: Decimal,
    *,
    entry_open: Decimal = Decimal("100"),
    entry_low: Decimal = Decimal("99.5"),
    n: int = 232,
) -> list[CandleData]:
    bars: list[CandleData] = []
    for i in range(n):
        close = Decimal("90") + Decimal("0.035") * i
        open_ = close - Decimal("0.02")
        high = close + Decimal("0.075")
        low = close - Decimal("0.075")
        if i == 220:
            high = prior_high
        if i == 229:
            open_, high, low, close = (
                Decimal("97.9"),
                Decimal("98.2"),
                Decimal("97.8"),
                Decimal("98.015"),
            )
        if i == 230:
            open_, high, low, close = entry_open, Decimal("101"), entry_low, Decimal("100.5")
        if i == 231:
            open_, high, low, close = (
                Decimal("100.5"),
                Decimal("100.8"),
                Decimal("100.0"),
                Decimal("100.4"),
            )
        open_time = START + H4 * i
        bars.append(
            CandleData(
                symbol="BTCUSDT",
                timeframe=Timeframe.H4,
                open_time=open_time,
                close_time=open_time + H4,
                open=open_,
                high=high,
                low=low,
                close=close,
                volume=Decimal("1"),
            )
        )
    return bars


def test_independent_prior_high_exact_window_and_uptrend_strictness() -> None:
    candles = _with_bar(_fixture(), 229, high=Decimal("999"))
    assert _prior_high(candles, 229) == Decimal("110")
    assert strategy.prior_high(candles, 229) == Decimal("110")

    # t-31 is outside the 30-bar lookback; t-30 is the oldest included bar.
    excluded = _with_bar(candles, 198, high=Decimal("200"))
    included = _with_bar(candles, 199, high=Decimal("220"))
    assert _prior_high(excluded, 229) == Decimal("110")
    assert strategy.prior_high(excluded, 229) == Decimal("110")
    assert _prior_high(included, 229) == Decimal("220")
    assert strategy.prior_high(included, 229) == Decimal("220")

    # SMA slope must be strictly positive even when close > SMA200.
    flat_tail = [_bar(i, close=Decimal("100")) for i in range(200)]
    flat_tail = [
        _bar(
            i,
            open_=Decimal("99.95"),
            high=Decimal("100.1"),
            low=Decimal("99.9"),
            close=Decimal("100"),
        )
        for i in range(200)
    ]
    last_bars = [
        _bar(
            200 + j,
            open_=Decimal("99.95"),
            high=Decimal("100.1"),
            low=Decimal("99.9"),
            close=Decimal("100"),
        )
        for j in range(28)
    ]
    tail_229 = _bar(
        229,
        open_=Decimal("100.5"),
        high=Decimal("101.1"),
        low=Decimal("99.8"),
        close=Decimal("101"),
    )
    tail_228 = _bar(
        228,
        open_=Decimal("98.9"),
        high=Decimal("99.1"),
        low=Decimal("98.8"),
        close=Decimal("99"),
    )
    slope_equal = flat_tail + last_bars + [tail_228, tail_229]
    assert _sma(slope_equal, 229) == Decimal("100")
    assert _sma(slope_equal, 199) == Decimal("100")
    assert slope_equal[229].close > _sma(slope_equal, 229)
    assert strategy.is_uptrend(slope_equal, 229) is False

    # close == SMA200 must fail even when the 30-bar slope is positive.
    close_equal = [
        _bar(
            i,
            open_=Decimal("99.95"),
            high=Decimal("100.1"),
            low=Decimal("99.9"),
            close=Decimal("99" if i < 30 else "100"),
        )
        for i in range(230)
    ]
    assert _sma(close_equal, 229) == Decimal("100")
    assert _sma(close_equal, 199) == Decimal("99.85")
    assert close_equal[229].close == _sma(close_equal, 229)
    assert strategy.is_uptrend(close_equal, 229) is False


def test_independent_entry_signal_exact_thresholds_in_full_series() -> None:
    base = _fixture(232)
    prior_high = Decimal("110")
    exact_pullback = prior_high * Decimal("0.96")

    at_boundary = _with_bar(
        base,
        229,
        open=exact_pullback - Decimal("0.5"),
        high=exact_pullback + Decimal("0.5"),
        low=exact_pullback - Decimal("1.0"),
        close=exact_pullback,
    )
    signal = entry_signal(at_boundary, 229)
    assert signal is not None
    assert signal.target_price == prior_high
    assert _prior_high(at_boundary, 229) == prior_high
    assert at_boundary[229].close <= Decimal("0.96") * _prior_high(at_boundary, 229)

    above_boundary = _with_bar(
        at_boundary,
        229,
        close=exact_pullback + Q,
        high=exact_pullback + Decimal("0.5") + Q,
        low=exact_pullback - Decimal("1.0"),
        open=exact_pullback - Decimal("0.5"),
    )
    assert entry_signal(above_boundary, 229) is None

    equal_stabilization = _with_bar(
        base,
        229,
        open=Decimal("102.0"),
        high=Decimal("102.5"),
        low=Decimal("101.8"),
        close=base[228].close,
    )
    assert equal_stabilization[229].close == equal_stabilization[228].close
    assert entry_signal(equal_stabilization, 229) is None

    above_stabilization = _with_bar(
        equal_stabilization,
        229,
        close=equal_stabilization[228].close + Q,
        high=Decimal("102.5"),
    )
    signal = entry_signal(above_stabilization, 229)
    assert signal is not None
    assert signal.signal_bar_index == 229


def test_independent_target_feasibility_boundary_and_nonpositive_stop() -> None:
    entry_open = Decimal("100")
    entry_price = _q(entry_open * (Decimal("1") + BASE_COSTS.adverse_rate))
    exact_target = entry_price * Decimal("1.02")
    assert exact_target == Decimal("102.122400")

    passing = run_backtest(
        _rising_pullback_series(exact_target, entry_open=entry_open),
        costs=BASE_COSTS,
    )
    assert len(passing.trades) == 1
    assert Decimal(passing.trades[0].entry_price) == entry_price
    assert Decimal(passing.trades[0].target_price) == exact_target

    failing = run_backtest(
        _rising_pullback_series(exact_target - Q, entry_open=entry_open),
        costs=BASE_COSTS,
    )
    assert failing.trades == ()
    assert any(
        event.get("event") == "entry_skipped" and event.get("reason") == "minimum_target_gross_move"
        for event in failing.events
    )

    nonpositive_stop = _with_bar(
        _fixture(),
        230,
        open=Decimal("1"),
        high=Decimal("1.2"),
        low=Decimal("0.9"),
        close=Decimal("1.1"),
    )
    result = run_backtest(nonpositive_stop, costs=BASE_COSTS)
    assert result.trades == ()
    assert any(
        event.get("event") == "entry_skipped" and event.get("reason") == "non_positive_stop"
        for event in result.events
    )


def test_independent_sizing_caps_effective_risk_and_notional_boundary() -> None:
    candles = _fixture()

    def expected_sizing(series: list[CandleData], equity: Decimal) -> dict[str, Decimal]:
        entry_price = _q(series[230].open * (Decimal("1") + BASE_COSTS.adverse_rate))
        stop_trigger = _q(entry_price - Decimal("2.0") * _atr(series, 229))
        stop_fill = _q(stop_trigger * (Decimal("1") - BASE_COSTS.adverse_rate))
        risk_per_unit = entry_price - stop_fill
        planned_risk = equity * Decimal("0.01")
        raw_size = planned_risk / risk_per_unit
        exposure_size = equity * Decimal("0.50") / entry_price
        cash_size = equity / (entry_price * (Decimal("1") + BASE_COSTS.fee_rate))
        size = _floor_to_step(min(raw_size, exposure_size, cash_size))
        return {
            "entry_price": entry_price,
            "stop_trigger": stop_trigger,
            "stop_fill": stop_fill,
            "risk_per_unit": risk_per_unit,
            "planned_risk": planned_risk,
            "raw_size": raw_size,
            "exposure_size": exposure_size,
            "cash_size": cash_size,
            "size": size,
        }

    default = expected_sizing(candles, Decimal("1000"))
    result = run_backtest(candles, costs=BASE_COSTS)
    trade = result.trades[0]
    assert default["exposure_size"] < default["raw_size"] < default["cash_size"]
    assert Decimal(trade.quantity) == default["size"]
    assert Decimal(trade.entry_notional) == _q(default["size"] * default["entry_price"])
    assert Decimal(trade.entry_notional) <= Decimal("500")
    assert Decimal(trade.effective_risk_at_entry_pct) == _q(
        Decimal(trade.quantity) * default["risk_per_unit"] / Decimal("1000")
    )
    assert Decimal(trade.initial_risk_amount) <= default["planned_risk"]
    assert "exposure" in trade.cap_binding

    wide = list(candles)
    for index in [*range(210, 220), *range(221, 229)]:
        close = wide[index].close
        wide[index] = wide[index].model_copy(
            update={
                "high": close + Decimal("5"),
                "low": close - Decimal("5"),
            }
        )
    expected_risk = expected_sizing(wide, Decimal("1000"))
    risk_result = run_backtest(wide, costs=BASE_COSTS)
    risk_trade = risk_result.trades[0]
    assert expected_risk["raw_size"] < expected_risk["exposure_size"]
    assert Decimal(risk_trade.quantity) == expected_risk["size"]
    assert "risk" in risk_trade.cap_binding
    assert Decimal(risk_trade.effective_risk_at_entry_pct) <= Decimal("0.01")
    assert Decimal(risk_trade.entry_notional) < Decimal("500")

    # Exact minimum-notional boundary: size * E == 10 is allowed; below is skipped.
    isolated = list(candles)
    isolated[230] = _with_bar(
        isolated,
        230,
        open=Decimal("103.2"),
        high=Decimal("106.2"),
        low=Decimal("103.0"),
        close=Decimal("106"),
    )[230]
    for index in range(231, len(isolated)):
        isolated[index] = isolated[index].model_copy(
            update={
                "open": Decimal("105.8"),
                "high": Decimal("106.2"),
                "low": Decimal("105.7"),
                "close": Decimal("106"),
            }
        )
    entry_price = _q(Decimal("103.2") * (Decimal("1") + BASE_COSTS.adverse_rate))
    min_units = ((Decimal("10") / entry_price) / Q).to_integral_value(rounding="ROUND_CEILING")
    threshold_equity = Decimal("2") * entry_price * min_units * Q
    below_equity = _q(threshold_equity - Q)
    above_equity = _q(threshold_equity + Q)
    below_size = _floor_to_step(Decimal("0.50") * below_equity / entry_price)
    above_size = _floor_to_step(Decimal("0.50") * above_equity / entry_price)
    assert below_size * entry_price < Decimal("10")
    assert above_size * entry_price >= Decimal("10")

    skipped = run_backtest(isolated, costs=BASE_COSTS, initial_equity=below_equity)
    assert skipped.trades == ()
    assert any(
        event.get("event") == "entry_skipped" and event.get("reason") == "minimum_notional"
        for event in skipped.events
    )
    entered = run_backtest(isolated, costs=BASE_COSTS, initial_equity=above_equity)
    assert len(entered.trades) == 1
    assert entered.trades[0].entry_bar_index == 230
    assert Decimal(entered.trades[0].quantity) == above_size


def test_independent_multi_trade_intermediate_accounting_and_state_reset() -> None:
    candles = _fixture(620)
    candles[340] = candles[340].model_copy(
        update={
            "open": Decimal("103.35"),
            "high": Decimal("110"),
            "low": Decimal("103.3"),
            "close": Decimal("103.4"),
        }
    )
    candles[350] = candles[350].model_copy(
        update={
            "open": Decimal("103.4"),
            "high": Decimal("104.0"),
            "low": Decimal("103.35"),
            "close": Decimal("103.51"),
        }
    )
    candles[351] = candles[351].model_copy(
        update={
            "open": Decimal("103.6"),
            "high": Decimal("103.8"),
            "low": Decimal("103.5"),
            "close": Decimal("103.7"),
        }
    )
    candles[355] = candles[355].model_copy(
        update={
            "open": Decimal("103.55"),
            "high": Decimal("110.5"),
            "low": Decimal("103.5"),
            "close": Decimal("110"),
        }
    )
    candles[356] = candles[356].model_copy(
        update={
            "open": Decimal("110.2"),
            "high": Decimal("110.8"),
            "low": Decimal("110.0"),
            "close": Decimal("110.4"),
        }
    )
    candles[440] = candles[440].model_copy(
        update={
            "open": Decimal("104.35"),
            "high": Decimal("112"),
            "low": Decimal("104.3"),
            "close": Decimal("104.4"),
        }
    )
    candles[450] = candles[450].model_copy(
        update={
            "open": Decimal("104.5"),
            "high": Decimal("105"),
            "low": Decimal("104.45"),
            "close": Decimal("104.55"),
        }
    )
    candles[451] = candles[451].model_copy(
        update={
            "open": Decimal("104.6"),
            "high": Decimal("104.8"),
            "low": Decimal("104.5"),
            "close": Decimal("104.7"),
        }
    )

    result = run_backtest(candles, costs=BASE_COSTS)
    assert len(result.trades) >= 3
    previous_exit = -1
    running_cash = Decimal(result.initial_equity)
    for trade in result.trades:
        assert trade.entry_bar_index > trade.signal_bar_index
        assert trade.exit_bar_index >= trade.entry_bar_index
        assert trade.entry_bar_index > previous_exit
        if previous_exit >= 0:
            assert trade.signal_bar_index > previous_exit
        previous_exit = trade.exit_bar_index

        quantity = Decimal(trade.quantity)
        entry_notional = _q(quantity * Decimal(trade.entry_price))
        exit_notional = _q(quantity * Decimal(trade.exit_price))
        entry_fee = _q(entry_notional * BASE_COSTS.fee_rate)
        exit_fee = _q(exit_notional * BASE_COSTS.fee_rate)
        expected_net = _q((exit_notional - exit_fee) - (entry_notional + entry_fee))
        assert Decimal(trade.entry_notional) == entry_notional
        assert Decimal(trade.entry_fee) == entry_fee
        assert Decimal(trade.exit_fee) == exit_fee
        assert Decimal(trade.net_pnl) == expected_net
        assert Decimal(trade.net_pnl) == Decimal(trade.gross_pnl) - Decimal(trade.total_cost)

        before_entry = Decimal(result.equity_curve[trade.entry_bar_index - 1]["cash"])
        at_entry = Decimal(result.equity_curve[trade.entry_bar_index]["cash"])
        assert at_entry == before_entry - entry_notional - entry_fee
        before_exit = Decimal(result.equity_curve[trade.exit_bar_index - 1]["cash"])
        at_exit = Decimal(result.equity_curve[trade.exit_bar_index]["cash"])
        assert at_exit == before_exit + exit_notional - exit_fee
        assert Decimal(result.equity_curve[trade.exit_bar_index]["position_value"]) == Decimal("0")
        running_cash = at_exit
    assert running_cash == Decimal(result.final_equity)
    assert result.reconciliation_ok is True


def test_independent_gap_loss_visible_and_no_same_bar_reentry_after_stop() -> None:
    candles = _fixture()
    _, stop, _, _, _ = _expected_entry_and_size(candles)
    gap_open = stop - Decimal("5")
    gapped = _with_bar(
        candles,
        231,
        open=gap_open,
        high=gap_open + Decimal("0.1"),
        low=gap_open - Decimal("0.1"),
        close=gap_open,
    )
    result = run_backtest(gapped, costs=BASE_COSTS)
    trade = result.trades[0]
    assert trade.exit_reason == "stop_loss"
    assert trade.exit_bar_index == 231
    assert Decimal(trade.exit_reference_price) < Decimal(trade.initial_stop_trigger)
    assert Decimal(trade.initial_stop_trigger) == stop
    assert -Decimal(trade.net_pnl) > Decimal(trade.initial_risk_amount)
    assert Decimal(trade.realized_r) < Decimal("-1")

    stopped_on_235 = _with_bar(
        candles,
        235,
        open=Decimal("102.4"),
        high=Decimal("103.0"),
        low=stop - Decimal("0.1"),
        close=Decimal("102.5"),
    )
    assert entry_signal(stopped_on_235, 235) is not None
    reentry = run_backtest(stopped_on_235, costs=BASE_COSTS)
    assert reentry.trades[0].exit_reason == "stop_loss"
    assert reentry.trades[0].exit_bar_index == 235
    assert not any(
        event.get("event") == "entry_signal" and event.get("bar") == 235 for event in reentry.events
    )
    assert len(reentry.trades) >= 2
    assert reentry.trades[1].signal_bar_index > 235
    assert reentry.trades[1].entry_bar_index > 235


def test_independent_cost_component_rates_within_rounding_tolerance() -> None:
    candles = _fixture()
    for costs in (OPTIMISTIC_COSTS, BASE_COSTS, CONSERVATIVE_COSTS):
        result = run_backtest(candles, costs=costs)
        trade = result.trades[0]
        quantity = Decimal(trade.quantity)
        entry_reference = Decimal(trade.entry_reference_price)
        exit_reference = Decimal(trade.exit_reference_price)
        reference_notional = quantity * (entry_reference + exit_reference)
        spread = Decimal(trade.spread_cost)
        slippage = Decimal(trade.slippage_cost)
        impact = Decimal(trade.impact_cost)
        assert abs(spread - reference_notional * costs.half_spread_rate) <= Decimal("0.000005")
        assert abs(slippage - reference_notional * costs.slippage_rate) <= Decimal("0.000005")
        assert abs(impact - reference_notional * costs.impact_rate) <= Decimal("0.000005")
        assert impact >= 0 and spread >= 0 and slippage >= 0
        if costs.impact_rate == 0:
            assert impact == 0
        entry_fee = Decimal(trade.entry_fee)
        exit_fee = Decimal(trade.exit_fee)
        assert entry_fee == _q(Decimal(trade.entry_notional) * costs.fee_rate)
        exit_notional = _q(quantity * Decimal(trade.exit_price))
        assert exit_fee == _q(exit_notional * costs.fee_rate)


def test_independent_future_mutation_preserves_completed_trade_and_curve() -> None:
    base = _with_bar(
        _fixture(),
        235,
        open=Decimal("103"),
        high=Decimal("110.5"),
        low=Decimal("103"),
        close=Decimal("110"),
    )
    base = _with_bar(
        base,
        236,
        open=Decimal("110.5"),
        high=Decimal("111"),
        low=Decimal("110"),
        close=Decimal("110.5"),
    )
    baseline = run_backtest(base, costs=BASE_COSTS)
    trade_before = baseline.trades[0]
    assert trade_before.exit_reason == "target"
    assert trade_before.exit_bar_index == 236

    mutated = list(base)
    for index in range(237, len(mutated)):
        mutated[index] = mutated[index].model_copy(
            update={
                "open": Decimal("20"),
                "high": Decimal("21"),
                "low": Decimal("19"),
                "close": Decimal("20"),
            }
        )
    changed = run_backtest(mutated, costs=BASE_COSTS)
    assert changed.trades[0] == trade_before
    assert changed.equity_curve[:237] == baseline.equity_curve[:237]
