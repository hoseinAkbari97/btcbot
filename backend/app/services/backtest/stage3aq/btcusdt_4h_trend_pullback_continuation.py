"""Isolated Stage 3AQ implementation of btcusdt_4h_trend_pullback_continuation_v1.

Research-only. This module is not registered in any production strategy
registry, does not touch DEMO/LIVE state, and does not load historical data.

It implements the frozen Stage 3AP preregistration:
``docs/research/stage3ap/preregistration.json``
SHA-256 ``a63a17f51c5ddd3c10c4380ba1fd61d13a2e03ba3a3358b5fdfc3922d995c484``.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import timedelta
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal

from app.schemas.market_data import CandleData, Timeframe

STRATEGY_ID = "btcusdt_4h_trend_pullback_continuation_v1"
STRATEGY_VERSION = "1.0.0"
PREREGISTRATION_SHA256 = "a63a17f51c5ddd3c10c4380ba1fd61d13a2e03ba3a3358b5fdfc3922d995c484"

PRICE_QUANTUM = Decimal("0.000001")
QUANTITY_STEP = Decimal("0.000001")

SMA_PERIOD = 200
SMA_SLOPE_LAG = 30
ATR_PERIOD = 20
PRIOR_HIGH_LOOKBACK = 30
PULLBACK_FRACTION = Decimal("0.04")
STOP_ATR_MULTIPLE = Decimal("2.0")
MIN_TARGET_GROSS_MOVE = Decimal("0.02")
MAX_HOLDING_BARS = 60
PLANNED_RISK_FRACTION = Decimal("0.01")
MAX_EXPOSURE_FRACTION = Decimal("0.50")
MIN_NOTIONAL_USDT = Decimal("10.0")
WARMUP_BARS = 230
FILL_LATENCY_BARS = 1

BAR_INTERVAL = timedelta(hours=4)


def _q(value: Decimal) -> Decimal:
    return value.quantize(PRICE_QUANTUM, rounding=ROUND_HALF_UP)


def _floor_to_step(value: Decimal, step: Decimal) -> Decimal:
    return (value / step).to_integral_value(rounding=ROUND_DOWN) * step


def _finite(value: Decimal) -> bool:
    return value.is_finite()


@dataclass(frozen=True)
class CostScenario:
    """Per-side cost components in basis points."""

    name: str
    fee_bp: Decimal
    half_spread_bp: Decimal
    slippage_bp: Decimal
    impact_bp: Decimal

    def __post_init__(self) -> None:
        for field in ("fee_bp", "half_spread_bp", "slippage_bp", "impact_bp"):
            value = getattr(self, field)
            if not _finite(value) or value < 0:
                raise ValueError(f"{field} must be finite and non-negative")

    @property
    def fee_rate(self) -> Decimal:
        return self.fee_bp / Decimal("10000")

    @property
    def half_spread_rate(self) -> Decimal:
        return self.half_spread_bp / Decimal("10000")

    @property
    def slippage_rate(self) -> Decimal:
        return self.slippage_bp / Decimal("10000")

    @property
    def impact_rate(self) -> Decimal:
        return self.impact_bp / Decimal("10000")

    @property
    def adverse_rate(self) -> Decimal:
        return self.half_spread_rate + self.slippage_rate + self.impact_rate

    @property
    def per_side_bp(self) -> Decimal:
        return self.fee_bp + self.half_spread_bp + self.slippage_bp + self.impact_bp

    @property
    def round_trip_bp(self) -> Decimal:
        return self.per_side_bp * Decimal("2")


# Frozen Stage 3AP cost scenarios.
OPTIMISTIC_COSTS = CostScenario(
    name="optimistic",
    fee_bp=Decimal("13"),
    half_spread_bp=Decimal("2"),
    slippage_bp=Decimal("2"),
    impact_bp=Decimal("0"),
)
BASE_COSTS = CostScenario(
    name="base",
    fee_bp=Decimal("13"),
    half_spread_bp=Decimal("5"),
    slippage_bp=Decimal("5"),
    impact_bp=Decimal("2"),
)
CONSERVATIVE_COSTS = CostScenario(
    name="conservative",
    fee_bp=Decimal("13"),
    half_spread_bp=Decimal("15"),
    slippage_bp=Decimal("15"),
    impact_bp=Decimal("5"),
)
COST_SCENARIOS = {
    "optimistic": OPTIMISTIC_COSTS,
    "base": BASE_COSTS,
    "conservative": CONSERVATIVE_COSTS,
}

if (
    OPTIMISTIC_COSTS.round_trip_bp != Decimal("34")
    or BASE_COSTS.round_trip_bp != Decimal("50")
    or CONSERVATIVE_COSTS.round_trip_bp != Decimal("96")
):
    raise RuntimeError("frozen cost scenario mapping is inconsistent")


@dataclass(frozen=True)
class EntrySignal:
    signal_bar_index: int
    signal_timestamp: str
    signal_close: Decimal
    sma200: Decimal
    sma200_lag: Decimal
    atr20: Decimal
    prior_high_30: Decimal
    target_price: Decimal


@dataclass(frozen=True)
class Trade:
    trade_id: int
    signal_bar_index: int
    entry_bar_index: int
    exit_bar_index: int
    signal_timestamp: str
    entry_execution_timestamp: str
    exit_signal_timestamp: str | None
    exit_execution_timestamp: str
    entry_reference_price: str
    entry_price: str
    exit_reference_price: str
    exit_price: str
    quantity: str
    entry_notional: str
    initial_stop_trigger: str
    initial_stop_fill: str
    target_price: str
    planned_risk_amount: str
    initial_risk_amount: str
    effective_risk_at_entry_pct: str
    gross_pnl: str
    fees: str
    entry_fee: str
    exit_fee: str
    spread_cost: str
    slippage_cost: str
    impact_cost: str
    total_cost: str
    net_pnl: str
    realized_r: str
    holding_bars: int
    exit_reason: str
    cap_binding: str


@dataclass(frozen=True)
class RunResult:
    strategy_id: str
    strategy_version: str
    preregistration_sha256: str
    cost_scenario: dict[str, str]
    initial_equity: str
    final_equity: str
    net_pnl_sum: str
    reconciliation_ok: bool
    reconciliation_residual: str
    trades: tuple[Trade, ...]
    events: tuple[dict[str, object], ...]
    equity_curve: tuple[dict[str, str], ...]
    bars_processed: int
    start: str
    end: str


@dataclass
class _PendingEntry:
    signal: EntrySignal
    equity_at_signal: Decimal


@dataclass
class _PendingExit:
    reason: str
    signal_timestamp: str


@dataclass
class _OpenPosition:
    signal_bar_index: int
    entry_bar_index: int
    signal_timestamp: str
    entry_execution_timestamp: str
    entry_reference_price: Decimal
    entry_price: Decimal
    quantity: Decimal
    entry_notional: Decimal
    entry_fee: Decimal
    entry_spread: Decimal
    entry_slippage: Decimal
    entry_impact: Decimal
    stop_trigger: Decimal
    stop_fill: Decimal
    target_price: Decimal
    planned_risk_amount: Decimal
    initial_risk_amount: Decimal
    effective_risk_at_entry_pct: Decimal
    equity_at_signal: Decimal
    cap_binding: str


def _validate_candle(candle: CandleData, index: int) -> None:
    if candle.symbol.upper() != "BTCUSDT":
        raise ValueError(f"bar {index}: expected BTCUSDT, got {candle.symbol}")
    if candle.timeframe != Timeframe.H4:
        raise ValueError(f"bar {index}: expected 4h timeframe, got {candle.timeframe}")
    if not candle.is_closed:
        raise ValueError(f"bar {index}: candle is not closed")
    if candle.open_time.tzinfo is None or candle.open_time.utcoffset() != timedelta(0):
        raise ValueError(f"bar {index}: open_time must be UTC-aware")
    if (
        candle.open_time.minute != 0
        or candle.open_time.second != 0
        or candle.open_time.microsecond != 0
        or candle.open_time.hour % 4 != 0
    ):
        raise ValueError(f"bar {index}: open_time must align to the 4h UTC grid")
    if candle.close_time.tzinfo is None or candle.close_time.utcoffset() != timedelta(0):
        raise ValueError(f"bar {index}: close_time must be UTC-aware")
    if candle.close_time <= candle.open_time:
        raise ValueError(f"bar {index}: close_time must be after open_time")
    for field in ("open", "high", "low", "close", "volume"):
        value = getattr(candle, field)
        if not _finite(value):
            raise ValueError(f"bar {index}: {field} must be finite")
    if candle.open <= 0 or candle.high <= 0 or candle.low <= 0 or candle.close <= 0:
        raise ValueError(f"bar {index}: prices must be positive")
    if candle.volume < 0:
        raise ValueError(f"bar {index}: volume must be non-negative")
    if candle.low > min(candle.open, candle.close):
        raise ValueError(f"bar {index}: low is above open/close")
    if candle.high < max(candle.open, candle.close):
        raise ValueError(f"bar {index}: high is below open/close")
    if candle.high < candle.low:
        raise ValueError(f"bar {index}: high is below low")


def validate_candles(candles: Sequence[CandleData]) -> None:
    """Reject malformed, unordered, gapped, or short synthetic input."""

    if len(candles) < WARMUP_BARS + 1:
        raise ValueError(
            f"insufficient warm-up history: {len(candles)} bars, need at least {WARMUP_BARS + 1}"
        )
    for index, candle in enumerate(candles):
        _validate_candle(candle, index)
        if index == 0:
            continue
        previous = candles[index - 1]
        delta = candle.open_time - previous.open_time
        if delta == timedelta(0):
            raise ValueError(f"bar {index}: duplicate timestamp")
        if delta < timedelta(0):
            raise ValueError(f"bar {index}: timestamps are out of order")
        if delta != BAR_INTERVAL:
            raise ValueError(f"bar {index}: missing 4h bar, delta={delta}")
    for index, candle in enumerate(candles):
        expected_close = candle.open_time + BAR_INTERVAL
        if (
            candle.close_time < expected_close - timedelta(seconds=1)
            or candle.close_time > expected_close
        ):
            raise ValueError(f"bar {index}: close_time must be within one second of open_time + 4h")


def sma(candles: Sequence[CandleData], index: int, period: int = SMA_PERIOD) -> Decimal | None:
    if index < 0 or index + 1 < period or index >= len(candles):
        return None
    window = candles[index - period + 1 : index + 1]
    return sum((bar.close for bar in window), Decimal("0")) / Decimal(period)


def atr(candles: Sequence[CandleData], index: int, period: int = ATR_PERIOD) -> Decimal | None:
    if index < period or index >= len(candles):
        return None
    true_ranges: list[Decimal] = []
    for cursor in range(index - period + 1, index + 1):
        bar = candles[cursor]
        previous_close = candles[cursor - 1].close
        true_ranges.append(
            max(
                bar.high - bar.low,
                abs(bar.high - previous_close),
                abs(bar.low - previous_close),
            )
        )
    return sum(true_ranges, Decimal("0")) / Decimal(period)


def prior_high(
    candles: Sequence[CandleData], index: int, lookback: int = PRIOR_HIGH_LOOKBACK
) -> Decimal | None:
    if index < lookback or index >= len(candles):
        return None
    return max(bar.high for bar in candles[index - lookback : index])


def is_uptrend(candles: Sequence[CandleData], index: int) -> bool:
    current = sma(candles, index)
    lagged = sma(candles, index - SMA_SLOPE_LAG)
    if current is None or lagged is None:
        return False
    return candles[index].close > current and current > lagged


def is_pullback(close: Decimal, prior_high_30: Decimal) -> bool:
    return close <= (Decimal("1") - PULLBACK_FRACTION) * prior_high_30


def is_stabilization(close: Decimal, previous_close: Decimal) -> bool:
    return close > previous_close


def passes_minimum_target(target_price: Decimal, entry_price: Decimal) -> bool:
    return target_price >= entry_price * (Decimal("1") + MIN_TARGET_GROSS_MOVE)


def _split_adverse_cost(
    adverse: Decimal,
    reference_notional: Decimal,
    costs: CostScenario,
) -> tuple[Decimal, Decimal, Decimal]:
    """Split a realized adverse dollar amount into non-negative components.

    Components start from the frozen per-side rates applied to the reference
    notional. The six-decimal difference between that nominal sum and the
    realized adverse amount is then allocated without ever making a component
    negative. When the frozen impact rate is zero, impact stays exactly zero.
    """

    if costs.adverse_rate == 0:
        if adverse > 0:
            return _q(adverse), Decimal("0"), Decimal("0")
        return Decimal("0"), Decimal("0"), Decimal("0")

    components = {
        "spread": _q(reference_notional * costs.half_spread_rate),
        "slippage": _q(reference_notional * costs.slippage_rate),
        "impact": _q(reference_notional * costs.impact_rate),
    }
    residual = _q(adverse - sum(components.values(), Decimal("0")))
    order = ("spread", "slippage", "impact") if costs.impact_rate > 0 else ("spread", "slippage")
    for name in order:
        if residual == 0:
            break
        value = components[name]
        if residual > 0 or value + residual >= 0:
            components[name] = _q(value + residual)
            residual = Decimal("0")
        else:
            residual = _q(residual + value)
            components[name] = Decimal("0")
    if residual != 0:
        raise RuntimeError("unable to split adverse cost")
    return components["spread"], components["slippage"], components["impact"]


def entry_signal(candles: Sequence[CandleData], index: int) -> EntrySignal | None:
    """Evaluate the frozen signal at a completed bar index without lookahead."""

    if index < WARMUP_BARS - 1 or index >= len(candles):
        return None
    current_sma = sma(candles, index)
    lagged_sma = sma(candles, index - SMA_SLOPE_LAG)
    atr20 = atr(candles, index)
    high_30 = prior_high(candles, index)
    if current_sma is None or lagged_sma is None or atr20 is None or high_30 is None:
        return None
    bar = candles[index]
    if not (
        bar.close > current_sma
        and current_sma > lagged_sma
        and is_pullback(bar.close, high_30)
        and is_stabilization(bar.close, candles[index - 1].close)
    ):
        return None
    return EntrySignal(
        signal_bar_index=index,
        signal_timestamp=bar.close_time.isoformat(),
        signal_close=bar.close,
        sma200=current_sma,
        sma200_lag=lagged_sma,
        atr20=atr20,
        prior_high_30=high_30,
        target_price=high_30,
    )


def run_backtest(
    candles: Sequence[CandleData],
    *,
    costs: CostScenario = BASE_COSTS,
    initial_equity: Decimal = Decimal("1000"),
) -> RunResult:
    """Run the frozen strategy over synthetic or authorized candles.

    This function performs no data loading and no performance reporting. It
    returns an auditable trade ledger, accounting reconciliation and events.
    """

    validate_candles(candles)
    if not _finite(initial_equity) or initial_equity <= 0:
        raise ValueError("initial_equity must be finite and positive")

    cash = _q(initial_equity)
    equity_curve: list[dict[str, str]] = []
    events: list[dict[str, object]] = []
    trades: list[Trade] = []
    position: _OpenPosition | None = None
    pending_entry: _PendingEntry | None = None
    pending_exit: _PendingExit | None = None

    def emit(event: str, **values: object) -> None:
        events.append({"event": event, **values})

    def close_position(
        *,
        exit_bar_index: int,
        exit_execution_timestamp: str,
        exit_reference_price: Decimal,
        exit_reason: str,
        exit_signal_timestamp: str | None,
    ) -> None:
        nonlocal cash, position
        if position is None:
            raise RuntimeError("close_position called without a position")
        p = position
        exit_price = _q(exit_reference_price * (Decimal("1") - costs.adverse_rate))
        exit_notional = _q(p.quantity * exit_price)
        exit_fee = _q(exit_notional * costs.fee_rate)
        entry_fee = p.entry_fee
        fees = _q(entry_fee + exit_fee)

        gross = _q((exit_reference_price - p.entry_reference_price) * p.quantity)
        exit_reference_notional = p.quantity * exit_reference_price
        exit_adverse = exit_reference_notional - exit_notional
        exit_spread, exit_slippage, exit_impact = _split_adverse_cost(
            exit_adverse, exit_reference_notional, costs
        )
        spread = _q(p.entry_spread + exit_spread)
        slippage = _q(p.entry_slippage + exit_slippage)
        impact = _q(p.entry_impact + exit_impact)
        # Cash movement is the authoritative net. The six-decimal residual is
        # assigned to the first non-negative component so that no component is
        # ever negative and the ledger identity stays exact.
        cash += exit_notional - exit_fee
        net = _q((exit_notional - exit_fee) - (p.entry_notional + entry_fee))
        residual = _q(gross - fees - spread - slippage - impact - net)
        components = {"spread": spread, "slippage": slippage, "impact": impact}
        for name in ("spread", "slippage", "impact"):
            if residual == 0:
                break
            value = components[name]
            if residual > 0 or value + residual >= 0:
                components[name] = _q(value + residual)
                residual = Decimal("0")
            else:
                residual = _q(residual + value)
                components[name] = Decimal("0")
        if residual != 0:
            raise RuntimeError("unable to reconcile cost components")
        spread = components["spread"]
        slippage = components["slippage"]
        impact = components["impact"]

        total_cost = _q(fees + spread + slippage + impact)
        realized_r = _q(net / p.planned_risk_amount) if p.planned_risk_amount > 0 else Decimal("0")
        trades.append(
            Trade(
                trade_id=len(trades) + 1,
                signal_bar_index=p.signal_bar_index,
                entry_bar_index=p.entry_bar_index,
                exit_bar_index=exit_bar_index,
                signal_timestamp=p.signal_timestamp,
                entry_execution_timestamp=p.entry_execution_timestamp,
                exit_signal_timestamp=exit_signal_timestamp,
                exit_execution_timestamp=exit_execution_timestamp,
                entry_reference_price=str(_q(p.entry_reference_price)),
                entry_price=str(_q(p.entry_price)),
                exit_reference_price=str(_q(exit_reference_price)),
                exit_price=str(exit_price),
                quantity=str(p.quantity),
                entry_notional=str(p.entry_notional),
                initial_stop_trigger=str(_q(p.stop_trigger)),
                initial_stop_fill=str(_q(p.stop_fill)),
                target_price=str(_q(p.target_price)),
                planned_risk_amount=str(p.planned_risk_amount),
                initial_risk_amount=str(p.initial_risk_amount),
                effective_risk_at_entry_pct=str(p.effective_risk_at_entry_pct),
                gross_pnl=str(gross),
                fees=str(fees),
                entry_fee=str(entry_fee),
                exit_fee=str(exit_fee),
                spread_cost=str(spread),
                slippage_cost=str(slippage),
                impact_cost=str(impact),
                total_cost=str(total_cost),
                net_pnl=str(net),
                realized_r=str(realized_r),
                holding_bars=exit_bar_index - p.entry_bar_index,
                exit_reason=exit_reason,
                cap_binding=p.cap_binding,
            )
        )
        emit(
            "exit_filled",
            bar=exit_bar_index,
            reason=exit_reason,
            fill=str(exit_price),
            net_pnl=str(net),
        )
        position = None

    for i, bar in enumerate(candles):
        exited_this_bar = False

        # 1. Pending close-based exits fill at this bar's open. A gap through
        # the stop takes precedence over the scheduled exit.
        if pending_exit is not None:
            if position is not None:
                if bar.open <= position.stop_trigger:
                    close_position(
                        exit_bar_index=i,
                        exit_execution_timestamp=bar.open_time.isoformat(),
                        exit_reference_price=bar.open,
                        exit_reason="stop_loss",
                        exit_signal_timestamp=None,
                    )
                else:
                    close_position(
                        exit_bar_index=i,
                        exit_execution_timestamp=bar.open_time.isoformat(),
                        exit_reference_price=bar.open,
                        exit_reason=pending_exit.reason,
                        exit_signal_timestamp=pending_exit.signal_timestamp,
                    )
                exited_this_bar = True
            pending_exit = None

        # 2. Pending entry fills at this bar's open, using signal-bar ATR and
        # target. All execution checks are applied before any cash is spent.
        if pending_entry is not None and position is None:
            signal = pending_entry.signal
            raw_entry = bar.open
            entry_price = _q(raw_entry * (Decimal("1") + costs.adverse_rate))
            target_price = signal.target_price
            if not passes_minimum_target(target_price, entry_price):
                emit(
                    "entry_skipped",
                    bar=i,
                    reason="minimum_target_gross_move",
                    target=str(target_price),
                    entry=str(entry_price),
                )
            elif (stop_trigger := _q(entry_price - STOP_ATR_MULTIPLE * signal.atr20)) <= 0:
                emit("entry_skipped", bar=i, reason="non_positive_stop")
            else:
                stop_fill = _q(stop_trigger * (Decimal("1") - costs.adverse_rate))
                risk_per_unit = entry_price - stop_fill
                if risk_per_unit <= 0:
                    emit("entry_skipped", bar=i, reason="non_positive_risk")
                else:
                    planned_risk = pending_entry.equity_at_signal * PLANNED_RISK_FRACTION
                    raw_size = planned_risk / risk_per_unit
                    exposure_size = (
                        pending_entry.equity_at_signal * MAX_EXPOSURE_FRACTION
                    ) / entry_price
                    cash_size = cash / (entry_price * (Decimal("1") + costs.fee_rate))
                    candidates = {
                        "risk": raw_size,
                        "exposure": exposure_size,
                        "cash": cash_size,
                    }
                    minimum = min(candidates.values())
                    binding = "+".join(
                        sorted(name for name, value in candidates.items() if value == minimum)
                    )
                    quantity = _floor_to_step(minimum, QUANTITY_STEP)
                    entry_notional = _q(quantity * entry_price)
                    entry_fee = _q(entry_notional * costs.fee_rate)
                    if quantity <= 0 or quantity * entry_price < MIN_NOTIONAL_USDT:
                        emit(
                            "entry_skipped",
                            bar=i,
                            reason="minimum_notional",
                            quantity=str(quantity),
                            notional=str(entry_notional),
                        )
                    elif entry_notional + entry_fee > cash:
                        emit("entry_skipped", bar=i, reason="cash")
                    else:
                        entry_reference = raw_entry
                        entry_reference_notional = quantity * entry_reference
                        entry_adverse = entry_notional - entry_reference_notional
                        entry_spread, entry_slippage, entry_impact = _split_adverse_cost(
                            entry_adverse, entry_reference_notional, costs
                        )
                        risk_amount = quantity * risk_per_unit
                        initial_risk = _q(risk_amount)
                        effective_risk_pct = _q(risk_amount / pending_entry.equity_at_signal)
                        cash -= entry_notional + entry_fee
                        position = _OpenPosition(
                            signal_bar_index=signal.signal_bar_index,
                            entry_bar_index=i,
                            signal_timestamp=signal.signal_timestamp,
                            entry_execution_timestamp=bar.open_time.isoformat(),
                            entry_reference_price=entry_reference,
                            entry_price=entry_price,
                            quantity=quantity,
                            entry_notional=entry_notional,
                            entry_fee=entry_fee,
                            entry_spread=entry_spread,
                            entry_slippage=entry_slippage,
                            entry_impact=entry_impact,
                            stop_trigger=stop_trigger,
                            stop_fill=stop_fill,
                            target_price=target_price,
                            planned_risk_amount=planned_risk,
                            initial_risk_amount=initial_risk,
                            effective_risk_at_entry_pct=effective_risk_pct,
                            equity_at_signal=pending_entry.equity_at_signal,
                            cap_binding=binding,
                        )
                        emit(
                            "entry_filled",
                            bar=i,
                            entry_price=str(entry_price),
                            quantity=str(quantity),
                            stop=str(stop_trigger),
                            target=str(target_price),
                            cap_binding=binding,
                        )
            pending_entry = None

        # 3. Intrabar stop, active on the entry bar too.
        if position is not None and not exited_this_bar:
            if bar.low <= position.stop_trigger:
                raw_exit = bar.open if bar.open <= position.stop_trigger else position.stop_trigger
                close_position(
                    exit_bar_index=i,
                    exit_execution_timestamp=bar.open_time.isoformat(),
                    exit_reference_price=raw_exit,
                    exit_reason="stop_loss",
                    exit_signal_timestamp=None,
                )
                exited_this_bar = True

        # 4. End-of-data liquidation at the final bar close.
        if i == len(candles) - 1 and position is not None and not exited_this_bar:
            close_position(
                exit_bar_index=i,
                exit_execution_timestamp=bar.close_time.isoformat(),
                exit_reference_price=bar.close,
                exit_reason="end_of_data_liquidation",
                exit_signal_timestamp=bar.close_time.isoformat(),
            )
            exited_this_bar = True

        # 5. Close-based exit signals and new entry signals at completed close.
        if i < len(candles) - 1:
            if position is not None and pending_exit is None and not exited_this_bar:
                current_sma = sma(candles, i)
                if bar.close >= position.target_price:
                    pending_exit = _PendingExit(
                        reason="target", signal_timestamp=bar.close_time.isoformat()
                    )
                    emit("exit_scheduled", bar=i, reason="target")
                elif current_sma is not None and bar.close < current_sma:
                    pending_exit = _PendingExit(
                        reason="trend_break", signal_timestamp=bar.close_time.isoformat()
                    )
                    emit("exit_scheduled", bar=i, reason="trend_break")
                elif i - position.entry_bar_index >= MAX_HOLDING_BARS:
                    pending_exit = _PendingExit(
                        reason="time_exit", signal_timestamp=bar.close_time.isoformat()
                    )
                    emit("exit_scheduled", bar=i, reason="time_exit")

            if (
                position is None
                and pending_entry is None
                and pending_exit is None
                and not exited_this_bar
            ):
                new_signal = entry_signal(candles, i)
                if new_signal is not None:
                    pending_entry = _PendingEntry(signal=new_signal, equity_at_signal=cash)
                    emit(
                        "entry_signal",
                        bar=i,
                        close=str(bar.close),
                        atr=str(new_signal.atr20),
                        target=str(new_signal.target_price),
                    )

        equity = cash
        if position is not None:
            equity = cash + position.quantity * bar.close
        equity_curve.append(
            {
                "timestamp": bar.close_time.isoformat(),
                "cash": str(_q(cash)),
                "position_value": str(_q(equity - cash)),
                "equity": str(_q(equity)),
            }
        )

    net_pnl_sum = _q(sum((Decimal(trade.net_pnl) for trade in trades), Decimal("0")))
    final_equity = _q(cash)
    residual = _q(final_equity - (_q(initial_equity) + net_pnl_sum))
    return RunResult(
        strategy_id=STRATEGY_ID,
        strategy_version=STRATEGY_VERSION,
        preregistration_sha256=PREREGISTRATION_SHA256,
        cost_scenario={
            "name": costs.name,
            "fee_bp": str(costs.fee_bp),
            "half_spread_bp": str(costs.half_spread_bp),
            "slippage_bp": str(costs.slippage_bp),
            "impact_bp": str(costs.impact_bp),
            "round_trip_bp": str(costs.round_trip_bp),
        },
        initial_equity=str(_q(initial_equity)),
        final_equity=str(final_equity),
        net_pnl_sum=str(net_pnl_sum),
        reconciliation_ok=residual == 0,
        reconciliation_residual=str(residual),
        trades=tuple(trades),
        events=tuple(events),
        equity_curve=tuple(equity_curve),
        bars_processed=len(candles),
        start=candles[0].open_time.isoformat(),
        end=candles[-1].open_time.isoformat(),
    )


def iter_trade_dicts(result: RunResult) -> Iterable[dict[str, object]]:
    """Yield JSON-friendly trade ledger rows."""

    for trade in result.trades:
        yield {
            "trade_id": trade.trade_id,
            "signal_bar_index": trade.signal_bar_index,
            "entry_bar_index": trade.entry_bar_index,
            "exit_bar_index": trade.exit_bar_index,
            "signal_timestamp": trade.signal_timestamp,
            "entry_execution_timestamp": trade.entry_execution_timestamp,
            "exit_signal_timestamp": trade.exit_signal_timestamp,
            "exit_execution_timestamp": trade.exit_execution_timestamp,
            "entry_reference_price": trade.entry_reference_price,
            "entry_price": trade.entry_price,
            "exit_reference_price": trade.exit_reference_price,
            "exit_price": trade.exit_price,
            "quantity": trade.quantity,
            "entry_notional": trade.entry_notional,
            "initial_stop_trigger": trade.initial_stop_trigger,
            "initial_stop_fill": trade.initial_stop_fill,
            "target_price": trade.target_price,
            "planned_risk_amount": trade.planned_risk_amount,
            "initial_risk_amount": trade.initial_risk_amount,
            "effective_risk_at_entry_pct": trade.effective_risk_at_entry_pct,
            "gross_pnl": trade.gross_pnl,
            "fees": trade.fees,
            "entry_fee": trade.entry_fee,
            "exit_fee": trade.exit_fee,
            "spread_cost": trade.spread_cost,
            "slippage_cost": trade.slippage_cost,
            "impact_cost": trade.impact_cost,
            "total_cost": trade.total_cost,
            "net_pnl": trade.net_pnl,
            "realized_r": trade.realized_r,
            "holding_bars": trade.holding_bars,
            "exit_reason": trade.exit_reason,
            "cap_binding": trade.cap_binding,
        }
