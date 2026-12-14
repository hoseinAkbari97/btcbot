"""Stage 3AH: frozen harness, data integrity and execution-timing guarantees.

The engine's own no-leakage tests live in ``test_backtest_engine.py``. This
module pins the properties the *Stage 3AH evaluation harness* adds on top of
it, because a regression here silently changes what "historical performance"
means even when the engine itself is unchanged:

* the frozen production configuration is what the DEMO bots run;
* the data-quality gate refuses a series that could corrupt accounting;
* warm-up rows are strictly before the evaluated period and no trade opens
  inside that prefix;
* a signal generated at a candle close is filled at the next open, after the
  configured spread and slippage — never at the signal candle's own close;
* a position held to the last bar is liquidated and counted, not dropped.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from conftest import make_candle

from app.schemas.market_data import CandleData, Timeframe
from app.services.backtest.data_quality import (
    DataQualityError,
    validate_candles,
)
from app.services.backtest.evaluation import (
    DEFAULT_PERIODS,
    DEMO_STRATEGY_PARAMETERS,
    PRODUCTION_STRATEGIES,
    STRATEGY_WARMUP_BARS,
    EvaluationPeriod,
    ExecutionAssumptions,
    cash_summary,
    ensure_production_strategies,
    period_window,
    run_buy_and_hold,
    run_production_strategy,
    strategy_snapshot,
    summarize_run,
)


def h1(open_index: int, *, open_price="100", high="101", low="99", close="100", volume="10"):
    return make_candle(
        open_index * 60,
        timeframe=Timeframe.H1,
        open_price=open_price,
        high=high,
        low=low,
        close=close,
        volume=volume,
    )


def flat_h1(count: int, *, start_index: int = 0) -> list[CandleData]:
    return [h1(start_index + i) for i in range(count)]


# -- frozen production configuration ---------------------------------------


def test_production_strategies_load_from_the_trading_registry() -> None:
    loaded = ensure_production_strategies()
    assert set(loaded) == set(DEMO_STRATEGY_PARAMETERS)
    for public, implementation in PRODUCTION_STRATEGIES.items():
        assert loaded[public].name == implementation


def test_strategy_snapshot_freezes_the_demo_parameters() -> None:
    snapshot = strategy_snapshot()
    for name, expected in DEMO_STRATEGY_PARAMETERS.items():
        assert snapshot[name]["parameters"] == expected
        assert snapshot[name]["source_sha256"]
        assert snapshot[name]["version"] == "1.0.0"
    # Mean reversion runs at its DEMO threshold, not the module default. If a
    # later edit collapses the two, the evaluated strategy would silently
    # change without any parameter being edited.
    assert snapshot["mean_reversion"]["parameters"]["threshold_pct"] == 1.5
    assert snapshot["mean_reversion"]["module_defaults"]["threshold_pct"] == 1.0


# -- data integrity --------------------------------------------------------


def test_clean_series_passes_and_counts_its_coverage() -> None:
    candles = flat_h1(48)
    report = validate_candles(
        candles,
        timeframe=Timeframe.H1,
        symbol="BTCUSDT",
        expected_start=candles[0].open_time,
        expected_end=candles[-1].open_time + timedelta(hours=1),
        raise_on_error=True,
    )
    assert report.is_clean
    assert report.fatal_issues == []
    assert report.bars == 48
    assert report.expected_bars == 48
    assert report.missing_bars == 0
    assert report.gaps == []


def test_missing_candles_are_reported_as_a_gap_not_dropped() -> None:
    candles = flat_h1(10) + flat_h1(10, start_index=12)  # two absent hours
    report = validate_candles(candles, timeframe=Timeframe.H1, symbol="BTCUSDT")
    assert report.is_clean, "a market gap is a warning, not an accounting error"
    assert report.missing_bars == 2
    assert len(report.gaps) == 1
    assert report.gaps[0].missing_bars == 2


def test_duplicate_timestamp_is_fatal() -> None:
    candles = flat_h1(4)
    candles.insert(2, candles[0])
    report = validate_candles(candles, timeframe=Timeframe.H1, symbol="BTCUSDT")
    assert not report.is_clean
    assert report.duplicate_rows == 1
    with pytest.raises(DataQualityError, match="duplicate"):
        validate_candles(
            candles,
            timeframe=Timeframe.H1,
            symbol="BTCUSDT",
            raise_on_error=True,
        )


def test_out_of_order_rows_are_fatal() -> None:
    candles = flat_h1(4)
    candles[1], candles[3] = candles[3], candles[1]
    report = validate_candles(candles, timeframe=Timeframe.H1, symbol="BTCUSDT")
    assert report.out_of_order >= 1
    assert not report.is_clean


def test_invalid_ohlc_relationships_are_fatal() -> None:
    candles = flat_h1(4)
    candles[2] = h1(2, open_price="100", high="90", low="110", close="100")
    report = validate_candles(candles, timeframe=Timeframe.H1, symbol="BTCUSDT")
    assert report.invalid_ohlc >= 1
    assert not report.is_clean


def test_naive_timestamps_are_fatal() -> None:
    candles = flat_h1(4)
    naive = candles[2]
    candles[2] = CandleData(
        symbol=naive.symbol,
        timeframe=naive.timeframe,
        open_time=naive.open_time.replace(tzinfo=None),
        close_time=naive.close_time.replace(tzinfo=None),
        open=naive.open,
        high=naive.high,
        low=naive.low,
        close=naive.close,
        volume=naive.volume,
        quote_volume=naive.quote_volume,
        trade_count=naive.trade_count,
        taker_buy_base_volume=naive.taker_buy_base_volume,
        taker_buy_quote_volume=naive.taker_buy_quote_volume,
        is_closed=True,
    )
    report = validate_candles(candles, timeframe=Timeframe.H1, symbol="BTCUSDT")
    assert report.naive_timestamps == 2
    assert not report.is_clean


def test_incomplete_candle_is_fatal() -> None:
    candles = flat_h1(4)
    last = candles[-1]
    candles[-1] = CandleData(
        symbol=last.symbol,
        timeframe=last.timeframe,
        open_time=last.open_time,
        close_time=last.close_time,
        open=last.open,
        high=last.high,
        low=last.low,
        close=last.close,
        volume=last.volume,
        quote_volume=last.quote_volume,
        trade_count=last.trade_count,
        taker_buy_base_volume=last.taker_buy_base_volume,
        taker_buy_quote_volume=last.taker_buy_quote_volume,
        is_closed=False,
    )
    report = validate_candles(candles, timeframe=Timeframe.H1, symbol="BTCUSDT")
    assert report.incomplete_bars == 1
    assert not report.is_clean


def test_zero_volume_is_a_warning_but_still_visible() -> None:
    candles = flat_h1(4)
    candles[1] = h1(1, volume="0")
    report = validate_candles(candles, timeframe=Timeframe.H1, symbol="BTCUSDT")
    assert report.is_clean
    assert report.zero_volume_bars == 1
    assert any(bar["reason"] == "zero_volume" for bar in report.suspect_bars)


# -- warm-up and period isolation ------------------------------------------


def test_period_window_supplies_exactly_the_declared_warmup() -> None:
    candles = flat_h1(60)
    period = EvaluationPeriod(
        "slice",
        candles[20].open_time,
        candles[50].open_time,
        "test",
    )
    window = period_window(candles, period, warmup_bars=STRATEGY_WARMUP_BARS)
    before = [c for c in window if c.open_time < period.start]
    inside = [c for c in window if period.start <= c.open_time < period.end]
    assert len(before) == STRATEGY_WARMUP_BARS
    assert len(inside) == 30
    assert window[-1].open_time < period.end


@pytest.mark.parametrize("strategy_name", list(PRODUCTION_STRATEGIES))
def test_no_trade_opens_inside_the_warmup_prefix(strategy_name: str) -> None:
    # A price path that makes every strategy want to trade: a long flat base,
    # a sharp dip below the mean (mean reversion), then a sustained rise
    # (Donchian breakout and fast/slow trend).
    prices = [100 if index <= 30 else 90 for index in range(32)]
    prices += [90 + (index - 32) * 3 for index in range(32, 80)]
    candles = [
        h1(
            index,
            open_price=str(price),
            high=str(price + 1),
            low=str(price - 1),
            close=str(price),
        )
        for index, price in enumerate(prices)
    ]
    period = EvaluationPeriod(
        "slice",
        candles[STRATEGY_WARMUP_BARS].open_time,
        candles[60].open_time,
        "test",
    )
    window = period_window(candles, period, warmup_bars=STRATEGY_WARMUP_BARS)
    run, _ = run_production_strategy(strategy_name, window, ExecutionAssumptions())
    assert run.trades, "the synthetic breakout must produce at least one trade"
    for trade in run.trades:
        assert trade.entry_time >= period.start
        assert trade.entry_time >= trade.signal_time


def test_warmup_window_never_reaches_into_a_later_candle() -> None:
    candles = flat_h1(40)
    period = EvaluationPeriod("slice", candles[10].open_time, candles[30].open_time, "test")
    window = period_window(candles, period, warmup_bars=5)
    assert all(c.open_time < period.end for c in window)
    assert window[-1].open_time == candles[29].open_time


# -- execution timing and costs --------------------------------------------


def test_stage3ah_entry_fills_at_next_open_with_costs_not_signal_close() -> None:
    candles = flat_h1(21)
    # Bar 21 closes far above the previous 20-bar Donchian high.
    candles.append(h1(21, open_price="100", high="110", low="99", close="110"))
    # Bar 22 opens at 112 and never trades through the 2% stop or 4% target.
    candles.append(h1(22, open_price="112", high="113", low="111", close="112.5"))

    run, counters = run_production_strategy(
        "donchian_breakout", candles, ExecutionAssumptions()
    )
    assert counters["actionable_signals"] >= 1
    assert len(run.trades) == 1
    trade = run.trades[0]
    assumptions = ExecutionAssumptions()

    assert trade.signal_time == candles[21].close_time
    assert trade.entry_time == candles[22].open_time
    assert trade.entry_time > trade.signal_time
    expected = Decimal("112") * (Decimal(1) + assumptions.costs.adverse_rate())
    assert trade.entry_price == expected.quantize(Decimal("0.000001"))
    assert trade.entry_price > Decimal("112")
    # The exit is also filled at a later reference, not the signal close.
    assert trade.exit_reason == "end_of_data"
    assert trade.exit_time == candles[-1].close_time


def test_buy_and_hold_liquidates_and_counts_its_final_position() -> None:
    candles = flat_h1(6)
    candles[-1] = h1(5, open_price="100", high="160", low="99", close="150")
    assumptions = ExecutionAssumptions()
    run = run_buy_and_hold(candles, assumptions, allocation_fraction=Decimal("1"))
    summary = summarize_run(run, assumptions=assumptions)

    assert summary["round_trip_trades"] == 1
    assert summary["filled_orders"] == 2
    assert summary["positions_liquidated_at_end"] == 1
    assert summary["open_positions_at_end"] == 0
    assert run.trades[0].exit_reason == "end_of_data"
    assert run.final_equity == run.equity_curve[-1].equity
    assert run.equity_curve[-1].unrealized == Decimal(0)


def test_cash_baseline_has_no_trades_and_no_costs() -> None:
    summary = cash_summary(ExecutionAssumptions())
    assert summary["trade_count"] == 0
    assert summary["net_return"] == 0.0
    assert summary["final_equity"] == float(ExecutionAssumptions().initial_capital)


def test_every_default_period_is_inside_the_development_interval() -> None:
    start = datetime(2021, 1, 1, tzinfo=UTC)
    end = datetime(2024, 7, 1, tzinfo=UTC)
    for period in DEFAULT_PERIODS:
        assert period.start >= start
        assert period.end <= end
        assert period.start < period.end
