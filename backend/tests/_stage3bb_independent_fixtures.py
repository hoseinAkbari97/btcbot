"""Fresh Stage 3BB independent synthetic fixtures and reference calculations.

This module deliberately does not import any Stage 3BA test helper.  Every
candle is generated from closed-form synthetic arithmetic over the frozen
split timestamps and never from historical OHLCV data.  Production code is
used only to produce positive-control artifacts from those synthetic candles;
all expected accounting, mark-to-market, drawdown, and regime labels used by
the audit tests are reconstructed here with independent Decimal arithmetic.
"""

from __future__ import annotations

import copy
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from functools import lru_cache
from typing import Any

from app.schemas.market_data import CandleData, Timeframe
from app.services.backtest.stage3as.config import EXPECTED_PERIOD_BARS, SPLITS
from app.services.backtest.stage3as.harness import evaluate_candles

H4 = timedelta(hours=4)
Q = Decimal("0.000001")
ZERO = Decimal("0")
ONE = Decimal("1")
INITIAL_EQUITY = Decimal("1000")


def q6(value: Decimal) -> Decimal:
    return value.quantize(Q, rounding=ROUND_HALF_UP)


def make_synthetic_candles(
    *,
    start: datetime,
    bars: int,
    crash_bar: int | None = None,
    crash_divisor: int = 6,
    flat: bool = False,
) -> list[CandleData]:
    """Build deterministic BTCUSDT 4h candles from synthetic price paths.

    The default path alternates an uptrend with a pullback/stabilization
    pattern that generates deterministic long trades for the frozen candidate.
    ``crash_bar`` injects a synthetic gap-down open at that bar to exercise the
    gap-stop/loss path.  ``flat`` produces a no-trade control period.
    """
    candles: list[CandleData] = []
    price = Decimal("10000")
    for index in range(bars):
        open_time = start + H4 * index
        if flat:
            open_price = high = low = close = q6(price)
        else:
            if index < 230:
                price = price * Decimal("1.001")
                open_raw = price * Decimal("0.998")
                close_raw = price
                high_raw = close_raw * Decimal("1.002")
                low_raw = open_raw * Decimal("0.998")
            else:
                phase = (index - 230) % 30
                if phase < 22:
                    price = price * Decimal("1.002")
                    open_raw = price * Decimal("0.998")
                    close_raw = price
                    high_raw = close_raw * Decimal("1.002")
                    low_raw = open_raw * Decimal("0.998")
                elif phase == 22:
                    price = price * Decimal("1.04")
                    open_raw = price / Decimal("1.04")
                    close_raw = price
                    high_raw = close_raw * Decimal("1.001")
                    low_raw = open_raw
                elif phase == 23:
                    price = price * Decimal("0.955")
                    open_raw = price / Decimal("0.955")
                    close_raw = price
                    high_raw = open_raw
                    low_raw = close_raw * Decimal("0.999")
                elif phase == 24:
                    price = price * Decimal("1.005")
                    open_raw = price / Decimal("1.005")
                    close_raw = price
                    high_raw = close_raw
                    low_raw = open_raw
                else:
                    price = price * Decimal("1.003")
                    open_raw = price * Decimal("0.998")
                    close_raw = price
                    high_raw = close_raw * Decimal("1.001")
                    low_raw = open_raw
            open_price = q6(open_raw)
            close = q6(close_raw)
            high = q6(high_raw)
            low = q6(low_raw)
            if crash_bar is not None and index == crash_bar:
                # Preserve the synthetic close but open far below the stop so
                # the next bar liquidates through the gap at the open.
                open_price = q6(price / Decimal(crash_divisor))
                close = q6(price)
                high = max(open_price, close)
                low = min(open_price, close)
        candles.append(
            CandleData(
                symbol="BTCUSDT",
                timeframe=Timeframe.H4,
                open_time=open_time,
                close_time=open_time + H4,
                open=open_price,
                high=high,
                low=low,
                close=close,
                volume=Decimal("1"),
                is_closed=True,
            )
        )
    return candles


@lru_cache(maxsize=16)
def _cached_period(
    label: str,
    crash_bar: int | None,
    crash_divisor: int,
    flat: bool,
) -> tuple[tuple[CandleData, ...], dict[str, Any]]:
    start = SPLITS[label][0]
    bars = EXPECTED_PERIOD_BARS[label]
    candles = make_synthetic_candles(
        start=start,
        bars=bars,
        crash_bar=crash_bar,
        crash_divisor=crash_divisor,
        flat=flat,
    )
    artifact = evaluate_candles(candles, period_label=label)
    return tuple(candles), artifact


def synthetic_period(
    label: str,
    *,
    crash_bar: int | None = None,
    crash_divisor: int = 6,
    flat: bool = False,
) -> tuple[list[CandleData], dict[str, Any]]:
    """Return detached synthetic candles and a positive-control artifact."""
    candles, artifact = _cached_period(label, crash_bar, crash_divisor, flat)
    return list(candles), copy.deepcopy(artifact)


def independent_curve_and_drawdown(
    candles: list[CandleData],
    trades: list[dict[str, Any]],
) -> dict[str, Any]:
    """Reconstruct the bar curve, final cash, and drawdown independently."""
    entries = {int(trade["entry_bar_index"]): trade for trade in trades}
    exits = {int(trade["exit_bar_index"]): trade for trade in trades}
    cash = INITIAL_EQUITY
    active: dict[str, Any] | None = None
    rows: list[dict[str, Any]] = []
    peak = INITIAL_EQUITY
    worst = ZERO
    for bar, candle in enumerate(candles):
        if bar in entries:
            trade = entries[bar]
            cash -= Decimal(trade["entry_notional"]) + Decimal(trade["entry_fee"])
            active = trade
        if bar in exits:
            trade = exits[bar]
            cash += q6(Decimal(trade["quantity"]) * Decimal(trade["exit_price"]))
            cash -= Decimal(trade["exit_fee"])
            active = None
        position_value = (
            q6(Decimal(active["quantity"]) * candle.close) if active is not None else ZERO
        )
        equity = q6(cash + position_value)
        if equity > peak:
            peak = equity
        if peak > ZERO:
            worst = max(worst, (peak - equity) / peak)
        rows.append(
            {
                "timestamp": candle.close_time.isoformat(),
                "cash": q6(cash),
                "position_value": position_value,
                "equity": equity,
            }
        )
    return {
        "rows": rows,
        "final_cash": q6(cash),
        "final_equity": q6(cash),
        "max_drawdown": float(worst),
        "open_position_rows": sum(1 for row in rows if row["position_value"] > ZERO),
    }


def independent_trade_identities(trade: dict[str, Any]) -> dict[str, Decimal]:
    """Recompute gross, net, fees, and total cost from trade fields."""
    entry_ref = Decimal(trade["entry_reference_price"])
    exit_ref = Decimal(trade["exit_reference_price"])
    quantity = Decimal(trade["quantity"])
    entry_notional = Decimal(trade["entry_notional"])
    entry_fee = Decimal(trade["entry_fee"])
    exit_notional = q6(quantity * Decimal(trade["exit_price"]))
    exit_fee = Decimal(trade["exit_fee"])
    gross = q6((exit_ref - entry_ref) * quantity)
    fees = q6(entry_fee + exit_fee)
    net = q6((exit_notional - exit_fee) - (entry_notional + entry_fee))
    total_cost = q6(
        Decimal(trade["spread_cost"])
        + Decimal(trade["slippage_cost"])
        + Decimal(trade["impact_cost"])
        + fees
    )
    return {
        "gross": gross,
        "fees": fees,
        "net": net,
        "total_cost": total_cost,
        "exit_notional": exit_notional,
    }


def independent_sma(candles: list[CandleData], index: int, period: int = 200) -> Decimal | None:
    if index < period - 1:
        return None
    window = candles[index - period + 1 : index + 1]
    return sum((bar.close for bar in window), ZERO) / Decimal(period)


def independent_atr(candles: list[CandleData], index: int, period: int = 20) -> Decimal | None:
    if index < period:
        return None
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
    return sum(ranges, ZERO) / Decimal(period)


def independent_regime_label(
    candles: list[CandleData], trade: dict[str, Any]
) -> tuple[str, str, str]:
    """Recompute trend, volatility, and combined context labels literally."""
    index = int(trade["signal_bar_index"])
    current_sma = independent_sma(candles, index)
    lagged_sma = independent_sma(candles, index - 30)
    if current_sma is None or current_sma <= ZERO or lagged_sma is None:
        trend = "unavailable"
    else:
        slope = (current_sma - lagged_sma) / current_sma
        trend = "strong_uptrend" if slope >= Decimal("0.01") else "mild_uptrend"
    atr20 = independent_atr(candles, index)
    close = candles[index].close
    if atr20 is None or close <= ZERO:
        volatility = "unavailable"
    else:
        volatility = "high_volatility" if atr20 / close >= Decimal("0.01") else "lower_volatility"
    return trend, volatility, f"{trend}|{volatility}"


def independent_half_year(trade: dict[str, Any]) -> str:
    stamp = datetime.fromisoformat(trade["entry_execution_timestamp"])
    return f"{stamp.year:04d}-H{1 if stamp.month <= 6 else 2}"
