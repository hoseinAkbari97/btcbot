from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app.schemas.market_data import CandleData, Timeframe
from app.services.backtest.registry import default_registry
from app.services.backtest.stage3aq.btcusdt_4h_trend_pullback_continuation import (
    BASE_COSTS,
    CONSERVATIVE_COSTS,
    OPTIMISTIC_COSTS,
    PREREGISTRATION_SHA256,
    STRATEGY_ID,
    STRATEGY_VERSION,
    CostScenario,
    atr,
    entry_signal,
    is_pullback,
    is_stabilization,
    is_uptrend,
    iter_trade_dicts,
    passes_minimum_target,
    prior_high,
    run_backtest,
    sma,
    validate_candles,
)

START = datetime(2021, 1, 1, tzinfo=UTC)
H4 = timedelta(hours=4)


def _bar(
    i: int,
    *,
    open_: str = "100",
    high: str = "101",
    low: str = "99",
    close: str = "100",
    symbol: str = "BTCUSDT",
    timeframe: Timeframe = Timeframe.H4,
    is_closed: bool = True,
    volume: str = "1",
) -> CandleData:
    open_time = START + H4 * i
    return CandleData(
        symbol=symbol,
        timeframe=timeframe,
        open_time=open_time,
        close_time=open_time + H4,
        open=Decimal(open_),
        high=Decimal(high),
        low=Decimal(low),
        close=Decimal(close),
        volume=Decimal(volume),
        is_closed=is_closed,
    )


def _replace(bar: CandleData, **updates: object) -> CandleData:
    return bar.model_copy(update=updates)


def _base_series(n: int = 320) -> list[CandleData]:
    """A deterministic rising series with a qualifying signal at bar 229."""

    candles: list[CandleData] = []
    for i in range(n):
        close = Decimal("99") + Decimal("0.005") * i
        candles.append(
            _bar(
                i,
                open_=str(close - Decimal("0.02")),
                high=str(close + Decimal("0.18")),
                low=str(close - Decimal("0.22")),
                close=str(close),
            )
        )
    # Prior-high spike inside the 30-bar window ending at bar 229.
    candles[220] = _replace(candles[220], high=Decimal("105"))
    # Qualifying pullback + stabilization.
    candles[229] = _replace(
        candles[229],
        open=Decimal("100.10"),
        high=Decimal("100.50"),
        low=Decimal("99.90"),
        close=Decimal("100.145"),
    )
    # Entry bar.
    if len(candles) > 230:
        candles[230] = _replace(
            candles[230],
            open=Decimal("100.20"),
            high=Decimal("100.60"),
            low=Decimal("99.80"),
            close=Decimal("100.30"),
        )
    return candles


def _set_bar(candles: list[CandleData], index: int, **updates: object) -> list[CandleData]:
    result = list(candles)
    result[index] = _replace(result[index], **updates)
    return result


def test_frozen_metadata_and_cost_scenarios() -> None:
    assert STRATEGY_ID == "btcusdt_4h_trend_pullback_continuation_v1"
    assert STRATEGY_VERSION == "1.0.0"
    assert PREREGISTRATION_SHA256 == (
        "a63a17f51c5ddd3c10c4380ba1fd61d13a2e03ba3a3358b5fdfc3922d995c484"
    )
    assert OPTIMISTIC_COSTS.round_trip_bp == Decimal("34")
    assert BASE_COSTS.round_trip_bp == Decimal("50")
    assert CONSERVATIVE_COSTS.round_trip_bp == Decimal("96")
    assert BASE_COSTS.fee_rate == Decimal("0.0013")
    assert BASE_COSTS.adverse_rate == Decimal("0.0012")


def test_strategy_is_not_registered_in_production_registry() -> None:
    assert STRATEGY_ID not in default_registry


def test_sma_and_atr_definitions() -> None:
    flat = [_bar(i, open_="100", high="110", low="90", close="100") for i in range(200)]
    assert sma(flat, 199) == Decimal("100")
    assert sma(flat, 198) is None

    atr_bars = [_bar(i, high="110", low="90", close="100") for i in range(21)]
    assert atr(atr_bars, 20) == Decimal("20")
    assert atr(atr_bars, 19) is None


def test_prior_high_excludes_current_bar() -> None:
    candles = _base_series()
    candles[229] = _replace(candles[229], high=Decimal("200"))
    assert prior_high(candles, 229) == Decimal("105")


def test_warmup_boundary_and_signal() -> None:
    candles = _base_series()
    assert entry_signal(candles, 228) is None
    signal = entry_signal(candles, 229)
    assert signal is not None
    assert signal.signal_bar_index == 229
    assert signal.target_price == Decimal("105")


def test_trend_requires_positive_slope_and_close_above_sma() -> None:
    flat = [_bar(i) for i in range(231)]
    assert is_uptrend(flat, 229) is False
    candles = _base_series()
    assert is_uptrend(candles, 229) is True


def test_pullback_threshold_boundary() -> None:
    assert is_pullback(Decimal("96"), Decimal("100")) is True
    assert is_pullback(Decimal("96.000001"), Decimal("100")) is False


def test_stabilization_is_strict() -> None:
    assert is_stabilization(Decimal("100"), Decimal("100")) is False
    assert is_stabilization(Decimal("100.000001"), Decimal("100")) is True


def test_positive_trend_without_qualifying_pullback() -> None:
    candles = _set_bar(_base_series(), 229, close=Decimal("100.90"), high=Decimal("101"))
    assert is_uptrend(candles, 229) is True
    assert is_pullback(Decimal("100.90"), Decimal("105")) is False
    assert entry_signal(candles, 229) is None


def test_pullback_without_positive_trend() -> None:
    candles = [_bar(i, open_="100", high="100", low="99", close="100") for i in range(231)]
    candles[228] = _replace(
        candles[228],
        open=Decimal("95.90"),
        high=Decimal("96"),
        low=Decimal("95"),
        close=Decimal("95.90"),
    )
    candles[229] = _replace(
        candles[229],
        open=Decimal("95.95"),
        high=Decimal("96.50"),
        low=Decimal("95.50"),
        close=Decimal("96"),
    )
    assert is_pullback(Decimal("96"), Decimal("100")) is True
    assert is_uptrend(candles, 229) is False
    assert entry_signal(candles, 229) is None


def test_unconfirmed_stabilization_does_not_signal() -> None:
    candles = _set_bar(_base_series(), 229, close=Decimal("100.14"))
    assert is_uptrend(candles, 229) is True
    assert is_pullback(Decimal("100.14"), Decimal("105")) is True
    assert is_stabilization(Decimal("100.14"), Decimal("100.14")) is False
    assert entry_signal(candles, 229) is None


def test_minimum_target_boundary() -> None:
    entry = Decimal("100")
    assert passes_minimum_target(Decimal("102"), entry) is True
    assert passes_minimum_target(Decimal("101.999999"), entry) is False


def test_entry_timing_and_fill_price() -> None:
    candles = _set_bar(
        _base_series(),
        230,
        open=Decimal("101"),
        high=Decimal("101.50"),
        low=Decimal("100.00"),
    )
    result = run_backtest(candles, costs=BASE_COSTS)
    assert len(result.trades) == 1
    trade = result.trades[0]
    assert trade.signal_bar_index == 229
    assert trade.entry_bar_index == 230
    assert trade.entry_reference_price == "101.000000"
    assert trade.entry_price == str(
        (Decimal("101") * (Decimal("1") + BASE_COSTS.adverse_rate)).quantize(Decimal("0.000001"))
    )


def test_entry_skipped_when_remaining_target_move_below_two_percent() -> None:
    candles = _set_bar(
        _base_series(),
        230,
        open=Decimal("110"),
        high=Decimal("110.50"),
        low=Decimal("109.50"),
        close=Decimal("110"),
    )
    result = run_backtest(candles, costs=BASE_COSTS)
    assert not any(trade.signal_bar_index == 229 for trade in result.trades)
    assert any(
        event.get("event") == "entry_skipped" and event.get("reason") == "minimum_target_gross_move"
        for event in result.events
    )


def test_exact_target_close_triggers_next_open_exit() -> None:
    candles = _set_bar(
        _base_series(),
        235,
        open=Decimal("100.20"),
        high=Decimal("105.50"),
        low=Decimal("100.00"),
        close=Decimal("105"),
    )
    result = run_backtest(candles, costs=BASE_COSTS)
    trade = result.trades[0]
    assert trade.exit_reason == "target"
    assert trade.exit_bar_index == 236
    assert trade.exit_signal_timestamp is not None


def test_stop_is_entry_fill_minus_two_times_signal_atr() -> None:
    candles = _base_series()
    signal = entry_signal(candles, 229)
    assert signal is not None
    result = run_backtest(candles, costs=BASE_COSTS)
    trade = result.trades[0]
    expected = (Decimal(trade.entry_price) - Decimal("2.0") * signal.atr20).quantize(
        Decimal("0.000001")
    )
    assert Decimal(trade.initial_stop_trigger) == expected


def test_stop_equality_triggers_stop() -> None:
    baseline = run_backtest(_base_series(), costs=BASE_COSTS)
    stop = Decimal(baseline.trades[0].initial_stop_trigger)
    candles = _set_bar(
        _base_series(),
        235,
        open=Decimal("100.20"),
        high=Decimal("100.50"),
        low=stop,
        close=Decimal("100.00"),
    )
    result = run_backtest(candles, costs=BASE_COSTS)
    trade = result.trades[0]
    assert trade.exit_reason == "stop_loss"
    assert Decimal(trade.exit_reference_price) == stop


def test_stop_gap_through_fills_at_open() -> None:
    candles = _set_bar(
        _base_series(),
        235,
        open=Decimal("95"),
        high=Decimal("96"),
        low=Decimal("94"),
        close=Decimal("95.5"),
    )
    result = run_backtest(candles, costs=BASE_COSTS)
    trade = result.trades[0]
    assert trade.exit_reason == "stop_loss"
    assert trade.exit_reference_price == "95.000000"
    assert Decimal(trade.exit_price) < Decimal("95")


def test_stop_wins_when_stop_and_target_occur_on_same_bar() -> None:
    candles = _set_bar(
        _base_series(),
        235,
        open=Decimal("100.20"),
        high=Decimal("106.50"),
        low=Decimal("98"),
        close=Decimal("106"),
    )
    result = run_backtest(candles, costs=BASE_COSTS)
    trade = result.trades[0]
    assert trade.exit_reason == "stop_loss"
    assert Decimal(trade.exit_reference_price) < Decimal("106")


def test_gap_stop_wins_over_pending_target_exit() -> None:
    candles = _set_bar(
        _base_series(),
        235,
        open=Decimal("100.20"),
        high=Decimal("106.50"),
        low=Decimal("100.00"),
        close=Decimal("106"),
    )
    candles = _set_bar(
        candles,
        236,
        open=Decimal("90"),
        high=Decimal("91"),
        low=Decimal("89"),
        close=Decimal("90"),
    )
    result = run_backtest(candles, costs=BASE_COSTS)
    trade = result.trades[0]
    assert trade.exit_reason == "stop_loss"
    assert trade.exit_reference_price == "90.000000"


def test_trend_break_exit() -> None:
    candles = _set_bar(
        _base_series(),
        235,
        open=Decimal("100.20"),
        high=Decimal("100.50"),
        low=Decimal("99.20"),
        close=Decimal("99.50"),
    )
    result = run_backtest(candles, costs=BASE_COSTS)
    trade = result.trades[0]
    assert trade.exit_reason == "trend_break"
    assert trade.exit_bar_index == 236


def test_time_exit_boundary_at_sixty_bars() -> None:
    result = run_backtest(_base_series(), costs=BASE_COSTS)
    time_exits = [
        event
        for event in result.events
        if event.get("event") == "exit_scheduled" and event.get("reason") == "time_exit"
    ]
    assert time_exits
    assert all(event["bar"] != 289 for event in time_exits)
    assert time_exits[0]["bar"] == 290
    assert result.trades[0].exit_bar_index == 291
    assert result.trades[0].holding_bars == 61


def test_no_same_bar_reentry_after_stop() -> None:
    candles = _set_bar(
        _base_series(),
        235,
        open=Decimal("100.20"),
        high=Decimal("101"),
        low=Decimal("98"),
        close=Decimal("100.50"),
    )
    # The close itself would satisfy the entry conditions, but the stop exits
    # on this bar, so no new signal may be generated on the same bar.
    assert entry_signal(candles, 235) is not None
    result = run_backtest(candles, costs=BASE_COSTS)
    assert not any(
        event.get("event") == "entry_signal" and event.get("bar") == 235 for event in result.events
    )
    assert all(trade.entry_bar_index > 235 for trade in result.trades[1:])


def test_no_overlapping_positions_when_signal_recurs_while_open() -> None:
    candles = _set_bar(
        _base_series(),
        231,
        open=Decimal("100.30"),
        high=Decimal("100.70"),
        low=Decimal("99.90"),
        close=Decimal("100.50"),
    )
    assert entry_signal(candles, 231) is not None
    result = run_backtest(candles, costs=BASE_COSTS)
    assert len(result.trades) == 1
    assert sum(1 for event in result.events if event.get("event") == "entry_filled") == 1


def test_insufficient_warmup_is_rejected() -> None:
    with pytest.raises(ValueError, match="insufficient warm-up"):
        run_backtest(_base_series(230), costs=BASE_COSTS)


def test_missing_bar_is_rejected() -> None:
    candles = _base_series(232)
    del candles[100]
    with pytest.raises(ValueError, match="missing 4h bar"):
        validate_candles(candles)


def test_duplicate_and_out_of_order_timestamps_are_rejected() -> None:
    candles = _base_series()
    duplicate = list(candles)
    duplicate[100] = _replace(duplicate[100], open_time=candles[99].open_time)
    with pytest.raises(ValueError, match="duplicate timestamp"):
        validate_candles(duplicate)

    out_of_order = list(candles)
    out_of_order[100] = _replace(out_of_order[100], open_time=candles[99].open_time - H4)
    with pytest.raises(ValueError, match="out of order"):
        validate_candles(out_of_order)


def test_invalid_ohlc_is_rejected() -> None:
    candles = _base_series()
    candles[100] = _replace(candles[100], high=Decimal("90"))
    with pytest.raises(ValueError, match="high is below"):
        validate_candles(candles)


def test_non_utc_and_non_closed_and_wrong_symbol_are_rejected() -> None:
    candles = _base_series()
    non_closed = list(candles)
    non_closed[100] = _replace(non_closed[100], is_closed=False)
    with pytest.raises(ValueError, match="not closed"):
        validate_candles(non_closed)

    wrong_symbol = list(candles)
    wrong_symbol[100] = _replace(wrong_symbol[100], symbol="ETHUSDT")
    with pytest.raises(ValueError, match="expected BTCUSDT"):
        validate_candles(wrong_symbol)

    non_utc = list(candles)
    non_utc[100] = _replace(
        non_utc[100],
        open_time=candles[100].open_time.astimezone(
            datetime(2021, 1, 1, tzinfo=UTC).astimezone().tzinfo
        ),
    )
    with pytest.raises(ValueError, match="must be UTC-aware"):
        validate_candles(non_utc)


def test_position_sizing_risk_limit_and_exposure() -> None:
    result = run_backtest(_base_series(), costs=BASE_COSTS)
    trade = result.trades[0]
    assert Decimal(trade.entry_notional) <= Decimal("500")
    assert Decimal(trade.effective_risk_at_entry_pct) <= Decimal("0.01")
    assert "exposure" in trade.cap_binding


def test_risk_cap_binds_with_wide_bars() -> None:
    candles = _base_series()
    for i in range(210, 230):
        close = Decimal(candles[i].close)
        candles[i] = _replace(
            candles[i],
            high=close + Decimal("5"),
            low=close - Decimal("5"),
        )
    result = run_backtest(candles, costs=BASE_COSTS)
    trade = result.trades[0]
    assert "risk" in trade.cap_binding
    assert Decimal(trade.entry_notional) < Decimal("500")
    assert Decimal(trade.effective_risk_at_entry_pct) <= Decimal("0.01")


def test_exposure_cap_binds_with_narrow_atr() -> None:
    candles = _base_series()
    candles[199] = _replace(candles[199], high=Decimal("105"))
    for i in range(200, 230):
        close = Decimal(candles[i].close)
        candles[i] = _replace(
            candles[i],
            high=close + Decimal("0.05"),
            low=close - Decimal("0.05"),
        )
    candles[230] = _replace(
        candles[230],
        open=Decimal("100.30"),
        high=Decimal("100.50"),
        low=Decimal("100.25"),
        close=Decimal("100.40"),
    )
    result = run_backtest(candles, costs=BASE_COSTS)
    trade = result.trades[0]
    assert "exposure" in trade.cap_binding
    assert Decimal(trade.entry_notional) <= Decimal("500")
    assert Decimal(trade.effective_risk_at_entry_pct) < Decimal("0.01")


def test_fee_aware_entry_never_exceeds_cash() -> None:
    result = run_backtest(_base_series(), costs=BASE_COSTS)
    trade = result.trades[0]
    assert Decimal(trade.entry_notional) + Decimal(trade.entry_fee) <= Decimal("1000")
    assert Decimal(result.final_equity) >= 0


def test_minimum_notional_skips_entry() -> None:
    result = run_backtest(_base_series(), costs=BASE_COSTS, initial_equity=Decimal("5"))
    assert result.trades == ()
    assert any(
        event.get("event") == "entry_skipped" and event.get("reason") == "minimum_notional"
        for event in result.events
    )


def test_end_of_data_liquidation() -> None:
    candles = _base_series(232)
    result = run_backtest(candles, costs=BASE_COSTS)
    trade = result.trades[0]
    assert trade.exit_reason == "end_of_data_liquidation"
    assert trade.exit_bar_index == 231


def test_trade_ledger_reconciliation_and_cost_components() -> None:
    result = run_backtest(_base_series(), costs=BASE_COSTS)
    trade = result.trades[0]
    gross = Decimal(trade.gross_pnl)
    fees = Decimal(trade.fees)
    spread = Decimal(trade.spread_cost)
    slippage = Decimal(trade.slippage_cost)
    impact = Decimal(trade.impact_cost)
    total_cost = Decimal(trade.total_cost)
    net = Decimal(trade.net_pnl)
    assert fees == Decimal(trade.entry_fee) + Decimal(trade.exit_fee)
    assert total_cost == fees + spread + slippage + impact
    assert net == gross - total_cost
    assert result.reconciliation_ok
    assert Decimal(result.final_equity) == Decimal(result.initial_equity) + Decimal(
        result.net_pnl_sum
    )
    assert len(list(iter_trade_dicts(result))) == 1


def test_cost_scenarios_preserve_component_mapping() -> None:
    for scenario, expected in (
        (OPTIMISTIC_COSTS, Decimal("34")),
        (BASE_COSTS, Decimal("50")),
        (CONSERVATIVE_COSTS, Decimal("96")),
    ):
        assert scenario.round_trip_bp == expected
        assert scenario.adverse_rate == (
            scenario.half_spread_rate + scenario.slippage_rate + scenario.impact_rate
        )


def test_custom_cost_scenario_is_represented_not_silently_replaced() -> None:
    custom = CostScenario(
        name="synthetic",
        fee_bp=Decimal("1"),
        half_spread_bp=Decimal("2"),
        slippage_bp=Decimal("3"),
        impact_bp=Decimal("4"),
    )
    result = run_backtest(_base_series(), costs=custom)
    assert result.cost_scenario["name"] == "synthetic"
    assert result.cost_scenario["round_trip_bp"] == "20"


def test_deterministic_results_across_repeated_runs() -> None:
    first = run_backtest(_base_series(), costs=BASE_COSTS)
    second = run_backtest(_base_series(), costs=BASE_COSTS)
    assert first.trades == second.trades
    assert first.events == second.events
    assert first.final_equity == second.final_equity
    assert first.equity_curve == second.equity_curve


def test_future_mutation_does_not_change_completed_signal_or_earlier_trade() -> None:
    candles = _set_bar(
        _base_series(),
        235,
        open=Decimal("100.20"),
        high=Decimal("105.50"),
        low=Decimal("100.00"),
        close=Decimal("105"),
    )
    signal_before = entry_signal(candles, 229)
    assert signal_before is not None

    mutated = list(candles)
    for i in range(240, len(mutated)):
        mutated[i] = _replace(
            mutated[i],
            open=Decimal("500"),
            high=Decimal("501"),
            low=Decimal("499"),
            close=Decimal("500"),
        )
    signal_after = entry_signal(mutated, 229)
    assert signal_after == signal_before

    baseline = run_backtest(candles, costs=BASE_COSTS)
    changed = run_backtest(mutated, costs=BASE_COSTS)
    assert baseline.trades[0].entry_bar_index == changed.trades[0].entry_bar_index
    assert baseline.trades[0].entry_price == changed.trades[0].entry_price
    assert baseline.trades[0].exit_bar_index == changed.trades[0].exit_bar_index


def test_equity_curve_starts_and_ends_at_accounting_boundaries() -> None:
    result = run_backtest(_base_series(), costs=BASE_COSTS)
    assert Decimal(result.equity_curve[0]["equity"]) == Decimal(result.initial_equity)
    assert Decimal(result.equity_curve[-1]["equity"]) == Decimal(result.final_equity)
