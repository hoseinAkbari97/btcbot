"""Isolated Stage 3AL research backtest for btcusdt_4h_donchian_55_20_trend_v1.

Research-only. NOT registered in production strategy registries. NOT for DEMO/LIVE.
Implements Stage 3AJ v1.0.0 + v1.0.1 clarification amendment.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from decimal import ROUND_DOWN, Decimal
from pathlib import Path
from typing import Any

from app.schemas.market_data import CandleData
from app.services.backtest.costs import PRICE_QUANTUM, BacktestCosts, apply_slippage

STRATEGY_ID = "btcusdt_4h_donchian_55_20_trend_v1"
STRATEGY_VERSION = "1.0.1"
DATASET_SHA256 = "35455c60128b536cfb44bdad0228655659aee0a916deda4f0a3eb30ccc24d0aa"
DATASET_FINGERPRINT = "eceb7971a62d7101"
TEST_START = datetime(2024, 7, 1, tzinfo=UTC)
TEST_END = datetime(2026, 9, 1, tzinfo=UTC)


@dataclass(frozen=True)
class Config:
    entry_lookback_bars: int = 55
    exit_lookback_bars: int = 20
    atr_period_bars: int = 20
    stop_atr_multiple: Decimal = Decimal("2.0")
    target_risk_fraction: Decimal = Decimal("0.01")
    max_portfolio_exposure: Decimal = Decimal("0.50")
    max_open_positions: int = 1
    fill_latency_bars: int = 1
    min_notional_usdt: Decimal = Decimal("10")  # unverified placeholder
    quantity_step: Decimal = Decimal("0.000001")  # unverified placeholder
    allow_test_period: bool = False

    def validate(self) -> None:
        expected = (55, 20, 20, Decimal("2.0"), Decimal("0.01"), Decimal("0.50"), 1, 1)
        actual = (
            self.entry_lookback_bars,
            self.exit_lookback_bars,
            self.atr_period_bars,
            self.stop_atr_multiple,
            self.target_risk_fraction,
            self.max_portfolio_exposure,
            self.max_open_positions,
            self.fill_latency_bars,
        )
        if actual != expected:
            raise ValueError(f"frozen params mismatch: {actual} != {expected}")
        if self.quantity_step <= 0:
            raise ValueError("quantity_step must be positive")


@dataclass
class Trade:
    entry_time: str
    exit_time: str
    entry_bar_index: int
    exit_bar_index: int
    signal_bar_index: int
    entry_fill: str
    exit_fill: str
    exit_reason: str
    size: str
    notional: str
    target_risk_pct: str
    planned_risk_amount: str
    effective_risk_at_entry: str
    effective_risk_at_entry_pct: str
    effective_risk_after_costs_estimate: str
    stop_price: str
    stop_distance_price: str
    cap_binding: str
    gross_pnl: str
    net_pnl: str
    entry_fee: str
    exit_fee: str
    total_cost: str


@dataclass
class RunResult:
    strategy_id: str
    strategy_version: str
    dataset_sha256: str
    dataset_fingerprint: str
    config: dict[str, Any]
    trades: list[Trade]
    events: list[dict[str, Any]]
    final_equity: str
    initial_equity: str
    bars_processed: int
    start: str
    end: str
    test_period_touched: bool


def _q(v: Decimal) -> Decimal:
    return v.quantize(PRICE_QUANTUM)


def _floor_to_step(value: Decimal, step: Decimal) -> Decimal:
    return (value / step).to_integral_value(rounding=ROUND_DOWN) * step


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fingerprint(candles: list[CandleData]) -> str:
    d = hashlib.sha256()
    for c in candles:
        d.update(c.open_time.isoformat().encode())
        d.update(f"{c.open},{c.high},{c.low},{c.close},{c.volume}".encode())
    return d.hexdigest()[:16]


def load_candles(
    path: Path,
    *,
    expected_sha256: str = DATASET_SHA256,
    allow_test_period: bool = False,
    start: datetime | None = None,
    end_exclusive: datetime | None = None,
) -> list[CandleData]:
    actual = file_sha256(path)
    if actual != expected_sha256:
        raise ValueError(f"dataset sha256 mismatch: {actual}")
    rows = json.loads(path.read_text())
    candles: list[CandleData] = []
    for row in rows:
        ot = row["open_time"]
        if isinstance(ot, int | float):
            open_time = datetime.fromtimestamp(ot / 1000 if ot > 10**12 else ot, tz=UTC)
        else:
            open_time = datetime.fromisoformat(str(ot).replace("Z", "+00:00")).astimezone(UTC)
        close_time_raw = row.get("close_time")
        if close_time_raw is None:
            close_time = open_time + timedelta(hours=4)
        elif isinstance(close_time_raw, int | float):
            close_time = datetime.fromtimestamp(
                close_time_raw / 1000 if close_time_raw > 10**12 else close_time_raw, tz=UTC
            )
        else:
            close_time = datetime.fromisoformat(
                str(close_time_raw).replace("Z", "+00:00")
            ).astimezone(UTC)
        candles.append(
            CandleData(
                symbol=str(row.get("symbol", "BTCUSDT")),
                timeframe=str(row.get("timeframe", "4h")),
                open_time=open_time,
                close_time=close_time,
                open=Decimal(str(row["open"])),
                high=Decimal(str(row["high"])),
                low=Decimal(str(row["low"])),
                close=Decimal(str(row["close"])),
                volume=Decimal(str(row["volume"])),
                is_closed=bool(row.get("is_closed", True)),
            )
        )
    candles.sort(key=lambda c: c.open_time)
    if not candles:
        raise ValueError("empty dataset")
    if any(not c.is_closed for c in candles):
        raise ValueError("incomplete candle")
    for i in range(1, len(candles)):
        delta = (candles[i].open_time - candles[i - 1].open_time).total_seconds()
        if delta != 14400:
            raise ValueError(f"4h continuity broken at {i}")
        if candles[i].open_time == candles[i - 1].open_time:
            raise ValueError("duplicate timestamp")
    for c in candles:
        if (
            c.low > min(c.open, c.close)
            or c.high < max(c.open, c.close)
            or c.low < 0
            or c.volume < 0
        ):
            raise ValueError(f"invalid ohlc at {c.open_time.isoformat()}")
    full_fp = fingerprint(candles)
    if expected_sha256 == DATASET_SHA256 and full_fp != DATASET_FINGERPRINT:
        raise ValueError(f"fingerprint mismatch: {full_fp}")
    selected = candles
    if start is not None or end_exclusive is not None:
        s = start or candles[0].open_time
        e = end_exclusive or candles[-1].open_time + timedelta(seconds=1)
        selected = [c for c in candles if s <= c.open_time < e]
    if not allow_test_period and any(TEST_START <= c.open_time < TEST_END for c in selected):
        raise ValueError("test period touched but allow_test_period=False")
    return selected


def _atr(candles: list[CandleData], index: int, period: int) -> Decimal | None:
    if index < period:
        return None
    trs: list[Decimal] = []
    for i in range(index - period + 1, index + 1):
        prev = candles[i - 1].close
        c = candles[i]
        trs.append(max(c.high - c.low, abs(c.high - prev), abs(c.low - prev)))
    return sum(trs, Decimal("0")) / Decimal(period)


def _upper(candles: list[CandleData], index: int, lookback: int) -> Decimal | None:
    if index < lookback:
        return None
    return max(c.high for c in candles[index - lookback : index])


def _lower(candles: list[CandleData], index: int, lookback: int) -> Decimal | None:
    if index < lookback:
        return None
    return min(c.low for c in candles[index - lookback : index])


def run_backtest(
    candles: list[CandleData],
    *,
    costs: BacktestCosts,
    config: Config | None = None,
    initial_equity: Decimal = Decimal("1000"),
) -> RunResult:
    cfg = config or Config()
    cfg.validate()
    if not candles:
        raise ValueError("no candles")
    test_touched = any(TEST_START <= c.open_time < TEST_END for c in candles)
    if test_touched and not cfg.allow_test_period:
        raise ValueError("test period touched")

    cash = initial_equity
    position: dict[str, Any] | None = None
    pending_entry: dict[str, Any] | None = None
    pending_exit: dict[str, Any] | None = None
    trades: list[Trade] = []
    events: list[dict[str, Any]] = []

    def ev(name: str, **p: Any) -> None:
        events.append({"event": name, **p})

    def close_position(
        exit_time: str,
        exit_bar_index: int,
        exit_fill_raw: Decimal,
        reason: str,
    ) -> None:
        nonlocal cash, position
        assert position is not None
        exit_fill = apply_slippage(exit_fill_raw, "sell", costs)
        exit_fee = exit_fill * position["size"] * costs.fee_rate
        gross = (exit_fill - position["entry_fill"]) * position["size"]
        net = gross - position["entry_fee"] - exit_fee
        cash += position["size"] * exit_fill - exit_fee
        trades.append(
            Trade(
                entry_time=position["entry_time"],
                exit_time=exit_time,
                entry_bar_index=position["entry_bar_index"],
                exit_bar_index=exit_bar_index,
                signal_bar_index=position["signal_bar_index"],
                entry_fill=str(position["entry_fill"]),
                exit_fill=str(_q(exit_fill)),
                exit_reason=reason,
                size=str(position["size"]),
                notional=str(_q(position["size"] * position["entry_fill"])),
                target_risk_pct=str(cfg.target_risk_fraction),
                planned_risk_amount=str(position["planned_risk_amount"]),
                effective_risk_at_entry=str(position["effective_risk_at_entry"]),
                effective_risk_at_entry_pct=str(position["effective_risk_at_entry_pct"]),
                effective_risk_after_costs_estimate=str(position["effective_risk_after_costs_estimate"]),
                stop_price=str(position["stop_price"]),
                stop_distance_price=str(position["stop_distance_price"]),
                cap_binding=position["cap_binding"],
                gross_pnl=str(_q(gross)),
                net_pnl=str(_q(net)),
                entry_fee=str(_q(position["entry_fee"])),
                exit_fee=str(_q(exit_fee)),
                total_cost=str(_q(position["entry_fee"] + exit_fee)),
            )
        )
        ev("exit", bar=exit_bar_index, reason=reason, fill=str(_q(exit_fill)))
        position = None

    for i, bar in enumerate(candles):
        exited_this_bar = False
        # 1. Pending exit fills at open (channel exit signal from prior close).
        # Precedence: if stop is triggered at open (gap-through), stop wins.
        if pending_exit is not None:
            if position is not None:
                stop = position["stop_price"]
                if bar.open <= stop:
                    close_position(bar.open_time.isoformat(), i, bar.open, "stop_loss")
                else:
                    close_position(
                        bar.open_time.isoformat(),
                        i,
                        bar.open,
                        str(pending_exit["reason"]),
                    )
                exited_this_bar = True
            pending_exit = None

        # 2. Pending entry fills at open.
        if pending_entry is not None and position is None:
            size = pending_entry["size"]
            entry_fill = apply_slippage(bar.open, "buy", costs)
            notional = size * entry_fill
            entry_fee = notional * costs.fee_rate
            if size > 0 and (notional + entry_fee) <= cash:
                cash -= notional + entry_fee
                stop_distance = pending_entry["stop_distance_price"]
                stop_price = _q(entry_fill - stop_distance)
                effective_risk = size * stop_distance
                equity_signal = pending_entry["equity_at_signal"]
                eff_pct = (effective_risk / equity_signal) if equity_signal > 0 else Decimal("0")
                est_stop_exit = apply_slippage(stop_price, "sell", costs)
                est_exit_fee = est_stop_exit * size * costs.fee_rate
                eff_after = (notional + entry_fee) - (size * est_stop_exit - est_exit_fee)
                position = {
                    "entry_time": bar.open_time.isoformat(),
                    "entry_bar_index": i,
                    "signal_bar_index": pending_entry["signal_bar_index"],
                    "entry_fill": entry_fill,
                    "size": size,
                    "entry_fee": entry_fee,
                    "stop_price": stop_price,
                    "stop_distance_price": stop_distance,
                    "planned_risk_amount": pending_entry["planned_risk_amount"],
                    "effective_risk_at_entry": _q(effective_risk),
                    "effective_risk_at_entry_pct": _q(eff_pct),
                    "effective_risk_after_costs_estimate": _q(eff_after),
                    "cap_binding": pending_entry["cap_binding"],
                }
                ev("entry", bar=i, fill=str(_q(entry_fill)), size=str(size), stop=str(stop_price))
            else:
                ev("entry_skipped_cash", bar=i)
            pending_entry = None

        # 3. Intrabar stop (active on entry bar too). Precedence over channel exit.
        if position is not None and not exited_this_bar:
            stop = position["stop_price"]
            if bar.low <= stop:
                raw_exit = bar.open if bar.open <= stop else stop
                close_position(bar.open_time.isoformat(), i, raw_exit, "stop_loss")
                exited_this_bar = True

        # 4. End-of-data liquidation.
        if i == len(candles) - 1 and position is not None:
            close_position(bar.open_time.isoformat(), i, bar.close, "end_of_data_liquidation")
            exited_this_bar = True

        # 5. Signals at close (completed bar only). No signal on final bar.
        can_signal = i < len(candles) - 1
        if can_signal and position is not None and pending_exit is None:
            lo = _lower(candles, i, cfg.exit_lookback_bars)
            if lo is not None and bar.close < lo:
                pending_exit = {"reason": "channel_exit", "signal_bar_index": i}
                ev("exit_signal", bar=i, lower=str(lo))

        flat_ready = (
            can_signal
            and not exited_this_bar
            and position is None
            and pending_entry is None
            and pending_exit is None
        )
        if flat_ready:
            up = _upper(candles, i, cfg.entry_lookback_bars)
            atr = _atr(candles, i, cfg.atr_period_bars)
            if up is not None and atr is not None and atr > 0 and bar.close > up:
                equity = cash
                stop_distance = cfg.stop_atr_multiple * atr
                planned_risk = equity * cfg.target_risk_fraction
                raw_notional = planned_risk * bar.close / stop_distance
                max_exposure = equity * cfg.max_portfolio_exposure
                max_cash = cash / (Decimal("1") + costs.fee_rate)
                capped = min(raw_notional, max_exposure, max_cash)
                binding = "none"
                if capped == raw_notional:
                    binding = "none"
                elif capped == max_exposure and capped == max_cash:
                    binding = "exposure_and_cash_cap"
                elif capped == max_exposure:
                    binding = "exposure_cap"
                else:
                    binding = "cash_cap"
                expected_fill = bar.close * (
                    Decimal("1") + costs.spread_rate + costs.slippage_rate
                )
                size = (
                    _floor_to_step(capped / expected_fill, cfg.quantity_step)
                    if expected_fill > 0
                    else Decimal("0")
                )
                notional = size * expected_fill
                if size > 0 and notional >= cfg.min_notional_usdt:
                    pending_entry = {
                        "signal_bar_index": i,
                        "size": size,
                        "stop_distance_price": stop_distance,
                        "planned_risk_amount": _q(planned_risk),
                        "equity_at_signal": equity,
                        "cap_binding": binding,
                    }
                    ev("entry_signal", bar=i, upper=str(up), atr=str(atr), size=str(size))
                else:
                    ev("entry_skipped_size", bar=i, reason="min_notional_or_zero", cap=binding)

    final_equity = cash
    if position is not None:
        # defensive; should not happen
        final_equity = cash + position["size"] * candles[-1].close

    return RunResult(
        strategy_id=STRATEGY_ID,
        strategy_version=STRATEGY_VERSION,
        dataset_sha256=DATASET_SHA256,
        dataset_fingerprint=DATASET_FINGERPRINT,
        config={
            **{k: str(v) for k, v in asdict(cfg).items()},
            "fee_rate": str(costs.fee_rate),
            "spread_rate": str(costs.spread_rate),
            "slippage_rate": str(costs.slippage_rate),
            "latency_bars": costs.latency_bars,
        },
        trades=trades,
        events=events,
        final_equity=str(_q(final_equity)),
        initial_equity=str(_q(initial_equity)),
        bars_processed=len(candles),
        start=candles[0].open_time.isoformat(),
        end=candles[-1].open_time.isoformat(),
        test_period_touched=test_touched,
    )


def summary(result: RunResult) -> dict[str, Any]:
    net = sum((Decimal(t.net_pnl) for t in result.trades), Decimal("0"))
    gross = sum((Decimal(t.gross_pnl) for t in result.trades), Decimal("0"))
    costs_total = sum((Decimal(t.total_cost) for t in result.trades), Decimal("0"))
    return {
        "trades": len(result.trades),
        "gross_pnl": str(_q(gross)),
        "net_pnl": str(_q(net)),
        "total_cost": str(_q(costs_total)),
        "final_equity": result.final_equity,
        "test_period_touched": result.test_period_touched,
    }
