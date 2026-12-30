"""Fresh, independent deterministic synthetic artifact fixtures for Stage 3AZ.

This module was written from the frozen Stage 3AP/3AS formulas for the Stage
3AZ adversarial re-audit.  It deliberately does not import the Stage 3AY test
fixture helper and never reads market data.  Every trade, event, curve,
benchmark, ledger, gap, and regime row is constructed here from explicit
Decimal arithmetic so audit tests can also use it for independent expected
values.
"""

from __future__ import annotations

import copy
import hashlib
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal
from itertools import pairwise
from typing import Any

from _stage3ba_candle_helpers import candles_for_artifact

from app.services.backtest.stage3aq import COST_SCENARIOS, CostScenario, Trade
from app.services.backtest.stage3as.config import (
    AUTHORIZED_PERIODS,
    COST_ORDER,
    EXPECTED_PERIOD_BARS,
    FROZEN_CONFIG,
    FROZEN_CONFIG_HASH,
    FROZEN_COST_SCENARIOS,
    SPLITS,
    artifact_config_dict,
)
from app.services.backtest.stage3as.metrics import regime_analysis

H4 = timedelta(hours=4)
ONE = Decimal("1")
ZERO = Decimal("0")
QUANTUM = Decimal("0.000001")
INITIAL = Decimal("1000")
SCHEMA = "stage3ba-scenario-evidence-v2"


def q(value: Decimal) -> Decimal:
    return value.quantize(QUANTUM, rounding=ROUND_HALF_UP)


def floor_step(value: Decimal) -> Decimal:
    return (value / QUANTUM).to_integral_value(rounding=ROUND_DOWN) * QUANTUM


def dstr(value: object) -> str:
    return str(q(Decimal(str(value))))


def canonical_decimal(value: object) -> str:
    decimal = Decimal(str(value))
    if decimal == ZERO:
        return "0"
    return format(decimal.normalize(), "f")


def market_digest(closes: Sequence[str]) -> str:
    digest = hashlib.sha256()
    digest.update(b"stage3ba-candle-closes-v1\n")
    for close in closes:
        digest.update(close.encode("ascii"))
        digest.update(b"\n")
    return digest.hexdigest()


@dataclass(frozen=True)
class TradeSpec:
    entry_index: int
    exit_index: int
    entry_ref: str = "250.000000"
    exit_ref: str = "260.000000"
    atr: str = "2.500000"
    close: str = "248.000000"
    target: str = "257.000000"
    exit_reason: str = "target"


def _componentize(
    *,
    entry_ref: Decimal,
    exit_ref: Decimal,
    quantity: Decimal,
    entry_notional: Decimal,
    entry_fee: Decimal,
    exit_notional: Decimal,
    exit_fee: Decimal,
    costs: CostScenario,
) -> tuple[Decimal, Decimal, Decimal, Decimal, Decimal, Decimal]:
    gross = q((exit_ref - entry_ref) * quantity)
    fees = q(entry_fee + exit_fee)
    net = q((exit_notional - exit_fee) - (entry_notional + entry_fee))
    ref_notional = quantity * (entry_ref + exit_ref)
    spread = q(ref_notional * costs.half_spread_rate)
    slippage = q(ref_notional * costs.slippage_rate)
    impact = q(ref_notional * costs.impact_rate)
    residual = q(gross - fees - spread - slippage - impact - net)
    values = {"spread": spread, "slippage": slippage, "impact": impact}
    for key in ("spread", "slippage", "impact"):
        if residual == ZERO:
            break
        value = values[key]
        if residual > ZERO or value + residual >= ZERO:
            values[key] = q(value + residual)
            residual = ZERO
        else:
            residual = q(residual + value)
            values[key] = ZERO
    if residual != ZERO:
        raise AssertionError("fixture component reconciliation failed")
    total_cost = q(fees + values["spread"] + values["slippage"] + values["impact"])
    return (
        gross,
        fees,
        net,
        values["spread"],
        values["slippage"],
        values["impact"],
        total_cost,
    )


def _build_scenario(
    *,
    name: str,
    specs: Sequence[TradeSpec],
    window_start: datetime,
    bars: int,
    candle_closes: Sequence[str],
) -> tuple[dict[str, Any], dict[str, Any], Decimal]:
    costs = COST_SCENARIOS[name]
    cash = INITIAL
    trades: list[dict[str, Any]] = []
    events: list[dict[str, Any]] = []
    flows: dict[int, list[tuple[str, Decimal]]] = {}

    ordered = sorted(specs, key=lambda spec: spec.entry_index)
    for previous, current in pairwise(ordered):
        if current.entry_index <= previous.exit_index:
            raise AssertionError("fixture trades must not overlap")
    if ordered and ordered[0].entry_index < 1:
        raise AssertionError("fixture entry must have a prior signal bar")
    if ordered and ordered[-1].exit_index >= bars:
        raise AssertionError("fixture exit lies outside period")

    for trade_id, spec in enumerate(ordered, start=1):
        if spec.exit_index < spec.entry_index:
            raise AssertionError("fixture exit precedes entry")
        signal_index = spec.entry_index - 1
        entry_ref = Decimal(spec.entry_ref)
        exit_ref = Decimal(spec.exit_ref)
        atr = Decimal(spec.atr)
        close = Decimal(spec.close)
        target = Decimal(spec.target)
        if min(entry_ref, exit_ref, atr, close, target) <= ZERO:
            raise AssertionError("fixture values must be positive")
        entry_price = q(entry_ref * (ONE + costs.adverse_rate))
        exit_price = q(exit_ref * (ONE - costs.adverse_rate))
        stop_trigger = q(entry_price - Decimal("2") * atr)
        stop_fill = q(stop_trigger * (ONE - costs.adverse_rate))
        if stop_trigger <= ZERO or stop_fill <= ZERO:
            raise AssertionError("fixture stop must be positive")
        if target < q(entry_price * Decimal("1.02")):
            raise AssertionError("fixture target below minimum move")
        if spec.exit_reason == "stop_loss":
            if exit_ref > stop_trigger:
                raise AssertionError("fixture stop exit must not exceed trigger")
        elif exit_ref <= stop_trigger:
            raise AssertionError("fixture non-stop exit must exceed trigger")

        risk_unit = entry_price - stop_fill
        if risk_unit <= ZERO or cash <= ZERO:
            raise AssertionError("fixture risk/cash invalid")
        planned = cash * Decimal("0.01")
        candidates = {
            "risk": planned / risk_unit,
            "exposure": cash * Decimal("0.50") / entry_price,
            "cash": cash / (entry_price * (ONE + costs.fee_rate)),
        }
        minimum = min(candidates.values())
        binding = "+".join(sorted(key for key, value in candidates.items() if value == minimum))
        quantity = floor_step(minimum)
        entry_notional = q(quantity * entry_price)
        entry_fee = q(entry_notional * costs.fee_rate)
        exit_notional = q(quantity * exit_price)
        exit_fee = q(exit_notional * costs.fee_rate)
        if quantity <= ZERO or entry_notional < Decimal("10") - QUANTUM:
            raise AssertionError("fixture quantity/notional too small")

        gross, fees, net, spread, slippage, impact, total_cost = _componentize(
            entry_ref=entry_ref,
            exit_ref=exit_ref,
            quantity=quantity,
            entry_notional=entry_notional,
            entry_fee=entry_fee,
            exit_notional=exit_notional,
            exit_fee=exit_fee,
            costs=costs,
        )
        realized_r = q(net / planned)
        risk_amount = quantity * (entry_price - stop_fill)
        initial_risk = q(risk_amount)
        effective_risk = q(risk_amount / cash)
        signal_ts = (window_start + H4 * spec.entry_index).isoformat()
        if spec.exit_reason == "end_of_data_liquidation":
            exit_ts = (window_start + H4 * (spec.exit_index + 1)).isoformat()
            exit_signal_ts: str | None = exit_ts
        elif spec.exit_reason == "stop_loss":
            exit_ts = (window_start + H4 * spec.exit_index).isoformat()
            exit_signal_ts = None
        else:
            exit_ts = (window_start + H4 * spec.exit_index).isoformat()
            exit_signal_ts = exit_ts
        trade = {
            "trade_id": trade_id,
            "signal_bar_index": signal_index,
            "entry_bar_index": spec.entry_index,
            "exit_bar_index": spec.exit_index,
            "signal_timestamp": signal_ts,
            "entry_execution_timestamp": signal_ts,
            "exit_signal_timestamp": exit_signal_ts,
            "exit_execution_timestamp": exit_ts,
            "entry_reference_price": str(q(entry_ref)),
            "entry_price": str(entry_price),
            "exit_reference_price": str(q(exit_ref)),
            "exit_price": str(exit_price),
            "quantity": str(quantity),
            "entry_notional": str(entry_notional),
            "initial_stop_trigger": str(stop_trigger),
            "initial_stop_fill": str(stop_fill),
            "target_price": str(q(target)),
            "planned_risk_amount": str(planned),
            "initial_risk_amount": str(initial_risk),
            "effective_risk_at_entry_pct": str(effective_risk),
            "gross_pnl": str(gross),
            "fees": str(fees),
            "entry_fee": str(entry_fee),
            "exit_fee": str(exit_fee),
            "spread_cost": str(spread),
            "slippage_cost": str(slippage),
            "impact_cost": str(impact),
            "total_cost": str(total_cost),
            "net_pnl": str(net),
            "realized_r": str(realized_r),
            "holding_bars": spec.exit_index - spec.entry_index,
            "exit_reason": spec.exit_reason,
            "cap_binding": binding,
        }
        trades.append(trade)
        flows.setdefault(spec.entry_index, []).append(("entry", entry_notional + entry_fee))
        flows.setdefault(spec.exit_index, []).append(("exit", exit_notional - exit_fee))

        events.append(
            {
                "event": "entry_signal",
                "bar": signal_index,
                "close": str(q(close)),
                "atr": str(q(atr)),
                "target": str(q(target)),
            }
        )
        events.append(
            {
                "event": "entry_filled",
                "bar": spec.entry_index,
                "entry_price": str(entry_price),
                "quantity": str(quantity),
                "stop": str(stop_trigger),
                "target": str(q(target)),
                "cap_binding": binding,
            }
        )
        if spec.exit_reason in {"target", "trend_break", "time_exit"}:
            events.append(
                {
                    "event": "exit_scheduled",
                    "bar": spec.exit_index - 1,
                    "reason": spec.exit_reason,
                }
            )
        events.append(
            {
                "event": "exit_filled",
                "bar": spec.exit_index,
                "reason": spec.exit_reason,
                "fill": str(exit_price),
                "net_pnl": str(net),
            }
        )
        cash = q(cash - (entry_notional + entry_fee) + exit_notional - exit_fee)

    # Replay ledger and mark-to-market curve independently.
    entries = {spec.entry_index: trade for spec, trade in zip(ordered, trades, strict=True)}
    exits = {spec.exit_index: trade for spec, trade in zip(ordered, trades, strict=True)}
    replay_cash = INITIAL
    active: dict[str, Any] | None = None
    curve: list[dict[str, str]] = []
    for bar in range(bars):
        if bar in entries:
            if active is not None:
                raise AssertionError("fixture overlapping entry")
            active = entries[bar]
            replay_cash -= Decimal(active["entry_notional"]) + Decimal(active["entry_fee"])
        if bar in exits:
            trade = exits[bar]
            if active is not trade:
                raise AssertionError("fixture exit mismatch")
            replay_cash += q(Decimal(trade["quantity"]) * Decimal(trade["exit_price"]))
            replay_cash -= Decimal(trade["exit_fee"])
            active = None
        cash_row = q(replay_cash)
        if active is None:
            position = ZERO
        else:
            position = q(Decimal(active["quantity"]) * Decimal(candle_closes[bar]))
        equity = q(cash_row + position)
        curve.append(
            {
                "timestamp": (window_start + H4 * (bar + 1)).isoformat(),
                "cash": str(cash_row),
                "position_value": str(position),
                "equity": str(equity),
            }
        )
    if active is not None:
        raise AssertionError("fixture ended with an open position")
    final_equity = q(replay_cash)
    net_sum = q(sum((Decimal(trade["net_pnl"]) for trade in trades), ZERO))
    if q(INITIAL + net_sum) != final_equity:
        raise AssertionError("fixture final equity does not reconcile")
    if q(Decimal(curve[-1]["cash"])) != final_equity:
        raise AssertionError("fixture final cash does not reconcile")

    fractions = [
        (Decimal(row["position_value"]) / Decimal(row["equity"]))
        if Decimal(row["equity"]) > ZERO
        else ZERO
        for row in curve
    ]
    average = sum(fractions, ZERO) / Decimal(len(fractions))
    maximum = max(fractions)
    entry_fractions = [
        Decimal(t["entry_notional"]) / (Decimal(t["planned_risk_amount"]) / Decimal("0.01"))
        for t in trades
    ]
    deployed = sum(
        (
            Decimal(t["entry_notional"])
            * Decimal(max(1, t["exit_bar_index"] - t["entry_bar_index"] + 1))
            for t in trades
        ),
        ZERO,
    )
    utilization = min(ONE, deployed / (INITIAL * Decimal(bars)))
    exposure = {
        "average_exposure_fraction": average,
        "max_equity_exposure_fraction": maximum,
        "max_entry_notional_fraction": max(entry_fractions) if entry_fractions else ZERO,
        "bar_weighted_capital_utilization": utilization,
    }
    scenario = {
        "cost_scenario": name,
        "initial_equity": str(q(INITIAL)),
        "final_equity": str(final_equity),
        "net_pnl_sum": str(net_sum),
        "reconciliation_ok": True,
        "reconciliation_residual": str(q(ZERO)),
        "bars_processed": bars,
        "trades": trades,
        "events": events,
        "mark_to_market_curve": curve,
    }
    meta = {"exposure": exposure, "initial": q(INITIAL), "final": final_equity}
    return scenario, meta, final_equity


def summary_row(trades: Sequence[dict[str, Any]]) -> dict[str, Any]:
    count = len(trades)
    gross = sum((Decimal(t["gross_pnl"]) for t in trades), ZERO)
    net = sum((Decimal(t["net_pnl"]) for t in trades), ZERO)
    cost = sum((Decimal(t["total_cost"]) for t in trades), ZERO)
    planned = sum((Decimal(t["planned_risk_amount"]) for t in trades), ZERO)
    notional = sum((Decimal(t["entry_notional"]) for t in trades), ZERO)
    wins = sum((1 for t in trades if Decimal(t["net_pnl"]) > ZERO), 0)
    return {
        "trade_count": count,
        "gross_pnl_before_costs": str(q(gross)),
        "net_pnl": str(q(net)),
        "total_cost": str(q(cost)),
        "gross_expectancy_bp": (
            float(gross / notional * Decimal("10000")) if notional > ZERO else None
        ),
        "net_expectancy_r": float(net / planned) if planned > ZERO else None,
        "win_rate": wins / count if count else None,
        "entry_notional_sum": str(q(notional)),
        "planned_risk_sum": str(q(planned)),
        "win_count": wins,
    }


def full_trade_report(trades: Sequence[dict[str, Any]]) -> dict[str, Any]:
    count = len(trades)
    quarters = sorted(
        {
            f"{datetime.fromisoformat(t['entry_execution_timestamp']).year:04d}-"
            f"Q{(datetime.fromisoformat(t['entry_execution_timestamp']).month - 1) // 3 + 1}"
            for t in trades
        }
    )
    gross_bp: list[float] = []
    net_r: list[float] = []
    gross_wins: list[tuple[Decimal, int]] = []
    total_gross = total_net = total_fees = total_spread = ZERO
    total_slippage = total_impact = total_cost = total_planned = ZERO
    wins = 0
    for trade in trades:
        gross = Decimal(trade["gross_pnl"])
        net = Decimal(trade["net_pnl"])
        notional = Decimal(trade["entry_notional"])
        planned = Decimal(trade["planned_risk_amount"])
        total_gross += gross
        total_net += net
        total_fees += Decimal(trade["fees"])
        total_spread += Decimal(trade["spread_cost"])
        total_slippage += Decimal(trade["slippage_cost"])
        total_impact += Decimal(trade["impact_cost"])
        total_cost += Decimal(trade["total_cost"])
        total_planned += planned
        if net > ZERO:
            wins += 1
        if gross > ZERO:
            gross_wins.append((gross, int(trade["trade_id"])))
        gross_bp.append(float(gross / notional * Decimal("10000")))
        net_r.append(float(net / planned))
    ranked = sorted(gross_wins, key=lambda item: (-item[0], item[1]))
    total_wins = sum((value for value, _ in gross_wins), ZERO)
    top1 = top3 = ex_top3 = None
    if total_wins > ZERO:
        top1 = float(ranked[0][0] / total_wins)
        top3_total = sum((value for value, _ in ranked[:3]), ZERO)
        top3 = float(top3_total / total_wins)
        ex_top3 = float((total_wins - top3_total) / total_wins)
    top3_ids = [trade_id for _, trade_id in ranked[:3]]
    top3_set = set(top3_ids)
    ex_top3_net = q(
        sum(
            (Decimal(t["net_pnl"]) for t in trades if int(t["trade_id"]) not in top3_set),
            ZERO,
        )
    )
    return {
        "trade_count": count,
        "entry_quarter_count": len(quarters),
        "entry_quarters": quarters,
        "gross_expectancy_bp": sum(gross_bp) / len(gross_bp) if gross_bp else None,
        "gross_expectancy_ci_low_bp": None,
        "gross_expectancy_ci_high_bp": None,
        "net_expectancy_r": sum(net_r) / len(net_r) if net_r else None,
        "net_expectancy_ci_low_r": None,
        "net_expectancy_ci_high_r": None,
        "top1_gross_win_share": top1,
        "top3_gross_win_share": top3,
        "ex_top3_gross_win_share": ex_top3,
        "top1_gross_win_trade_id": ranked[0][1] if ranked else None,
        "top3_gross_win_trade_ids": top3_ids,
        "total_gross_wins": str(q(total_wins)),
        "ex_top3_net_pnl": str(ex_top3_net),
        "win_rate": wins / count if count else None,
        "total_net_pnl": str(q(total_net)),
        "total_gross_pnl_before_costs": str(q(total_gross)),
        "total_fees": str(q(total_fees)),
        "total_spread_cost": str(q(total_spread)),
        "total_slippage_cost": str(q(total_slippage)),
        "total_impact_cost": str(q(total_impact)),
        "total_cost": str(q(total_cost)),
        "planned_risk_sum": str(q(total_planned)),
    }


def fold_report(trades: Sequence[dict[str, Any]], *, bars: int) -> dict[str, Any]:
    count = FROZEN_CONFIG.stability_folds
    boundaries = [bars * index // count for index in range(count + 1)]
    by_fold = [ZERO for _ in range(count)]
    for trade in trades:
        exit_index = int(trade["exit_bar_index"])
        fold = count - 1
        for index in range(count):
            if boundaries[index] <= exit_index < boundaries[index + 1]:
                fold = index
                break
        by_fold[fold] += Decimal(trade["net_pnl"])
    total = sum(by_fold, ZERO)
    shares: list[float] | None = None
    max_share: float | None = None
    if total > ZERO:
        shares = [float(value / total) for value in by_fold]
        max_share = max(shares)
    non_negative = sum((1 for value in by_fold if value >= ZERO), 0)
    stability = (
        total > ZERO
        and non_negative >= FROZEN_CONFIG.min_non_negative_folds
        and max_share is not None
        and max_share <= float(FROZEN_CONFIG.max_fold_net_pnl_share)
    )
    return {
        "fold_count": count,
        "fold_boundaries": boundaries,
        "fold_net_pnl": [str(q(value)) for value in by_fold],
        "total_net_pnl": str(q(total)),
        "fold_net_pnl_shares": shares,
        "non_negative_fold_count": non_negative,
        "max_fold_net_pnl_share": max_share,
        "stability_pass": stability,
    }


def daily_curve(base_curve: Sequence[dict[str, str]]) -> list[dict[str, str]]:
    by_day: dict[str, dict[str, str]] = {}
    for row in base_curve:
        stamp = datetime.fromisoformat(row["timestamp"])
        day = (stamp - H4).date().isoformat()
        by_day[day] = {
            "date": day,
            "cash": row["cash"],
            "position_value": row["position_value"],
            "equity": row["equity"],
        }
    return [by_day[key] for key in sorted(by_day)]


def portfolio_section(daily: Sequence[dict[str, str]]) -> dict[str, Any]:
    daily_count = max(0, len(daily) - 1)
    zero_row = {"mean": 0.0, "low": 0.0, "high": 0.0}
    return {
        "primary_block_days": FROZEN_CONFIG.block_days,
        "sensitivity_days": list(FROZEN_CONFIG.block_sensitivity_days),
        "primary": copy.deepcopy(zero_row),
        "by_days": {
            str(day): copy.deepcopy(zero_row) for day in FROZEN_CONFIG.block_sensitivity_days
        },
        "daily_return_count": daily_count,
    }


def _half_year(ts: str) -> str:
    stamp = datetime.fromisoformat(ts)
    return f"{stamp.year:04d}-H{1 if stamp.month <= 6 else 2}"


def gap_report(trades: Sequence[dict[str, Any]]) -> dict[str, Any]:
    gaps = [
        t
        for t in trades
        if t["exit_reason"] == "stop_loss"
        and Decimal(t["exit_reference_price"]) < Decimal(t["initial_stop_trigger"])
    ]
    normal = [t for t in trades if t["exit_reason"] == "stop_loss" and t not in gaps]

    def net_sum(rows: Sequence[dict[str, Any]]) -> Decimal:
        return q(sum((Decimal(t["net_pnl"]) for t in rows), ZERO))

    excess = q(
        sum(
            (
                max(
                    ZERO,
                    -Decimal(t["net_pnl"]) - Decimal(t["initial_risk_amount"]),
                )
                for t in gaps
            ),
            ZERO,
        )
    )
    gap_r = [Decimal(t["realized_r"]) for t in gaps]
    return {
        "gap_through_stop_count": len(gaps),
        "gap_through_stop_trade_ids": [t["trade_id"] for t in gaps],
        "gap_through_stop_net_pnl": str(net_sum(gaps)),
        "gap_through_stop_loss_beyond_initial_risk": str(excess),
        "gap_through_stop_mean_realized_r": (
            float(sum(gap_r, ZERO) / Decimal(len(gap_r))) if gap_r else None
        ),
        "gap_through_stop_worst_realized_r": float(min(gap_r)) if gap_r else None,
        "normal_stop_loss_count": len(normal),
        "normal_stop_loss_trade_ids": [t["trade_id"] for t in normal],
        "normal_stop_loss_net_pnl": str(net_sum(normal)),
        "all_stop_loss_count": len(gaps) + len(normal),
        "classification_rule": (
            "stop_loss with exit_reference_price < initial_stop_trigger is a "
            "gap-through stop; all other stop_loss exits are normal stops"
        ),
    }


def regime_report(trades: Sequence[dict[str, Any]]) -> dict[str, Any]:
    half: dict[str, list[dict[str, Any]]] = {}
    for trade in trades:
        half.setdefault(_half_year(trade["entry_execution_timestamp"]), []).append(trade)
    by_half = {key: summary_row(half[key]) for key in sorted(half)}
    all_row = summary_row(trades)
    return {
        "note": "synthetic independent audit fixture; not used in gates",
        "trend_context_definition": "synthetic constant trend context",
        "volatility_context_definition": "synthetic constant volatility context",
        "by_calendar_half_year": by_half,
        "by_trend_context": {"mild_uptrend": copy.deepcopy(all_row)} if trades else {},
        "by_volatility_context": ({"lower_volatility": copy.deepcopy(all_row)} if trades else {}),
        "by_combined_context": (
            {"mild_uptrend|lower_volatility": copy.deepcopy(all_row)} if trades else {}
        ),
    }


def benchmark_row(
    *,
    name: str,
    exposure_fraction: Decimal,
    entry_ref: Decimal,
    exit_ref: Decimal,
    costs: CostScenario,
    window_start: datetime,
    window_end: datetime,
) -> dict[str, Any]:
    entry_fill = q(entry_ref * (ONE + costs.adverse_rate))
    exit_fill = q(exit_ref * (ONE - costs.adverse_rate))
    allocation = INITIAL * exposure_fraction
    quantity = floor_step(allocation / (entry_fill * (ONE + costs.fee_rate)))
    entry_notional = q(quantity * entry_fill)
    entry_fee = q(entry_notional * costs.fee_rate)
    exit_notional = q(quantity * exit_fill)
    exit_fee = q(exit_notional * costs.fee_rate)
    final = q(INITIAL - entry_notional - entry_fee + exit_notional - exit_fee)
    gross = q((exit_ref - entry_ref) * quantity)
    adverse = q((entry_notional - quantity * entry_ref) + (quantity * exit_ref - exit_notional))
    total_cost = q(entry_fee + exit_fee + adverse)
    net = q(final - INITIAL)
    return {
        "name": name,
        "exposure_fraction": float(exposure_fraction),
        "initial_equity": str(q(INITIAL)),
        "final_equity": str(final),
        "gross_pnl_before_costs": str(gross),
        "fees": str(q(entry_fee + exit_fee)),
        "adverse_cost": str(adverse),
        "total_cost": str(total_cost),
        "net_pnl": str(net),
        "total_return": float(final / INITIAL - ONE),
        "entry_fill": str(entry_fill),
        "exit_fill": str(exit_fill),
        "quantity": str(quantity),
        "entry_notional": str(entry_notional),
        "entry_fee": str(entry_fee),
        "exit_notional": str(exit_notional),
        "exit_fee": str(exit_fee),
        "start": window_start.isoformat(),
        "end": (window_end - H4).isoformat(),
        "entry_reference_price": str(q(entry_ref)),
        "exit_reference_price": str(q(exit_ref)),
    }


def make_artifact(
    *,
    label: str,
    specs: Sequence[TradeSpec],
    bh_entry_ref: str = "245.000000",
    bh_exit_ref: str = "255.000000",
) -> dict[str, Any]:
    if label not in SPLITS or label not in EXPECTED_PERIOD_BARS:
        raise ValueError(label)
    window_start, window_end = SPLITS[label]
    bars = EXPECTED_PERIOD_BARS[label]
    candle_closes = ["251.5"] * bars
    candle_closes[-1] = canonical_decimal(Decimal(bh_exit_ref))
    for spec in specs:
        if spec.entry_index < 1 or spec.entry_index >= bars:
            raise AssertionError("fixture signal bar outside period")
        candle_closes[spec.entry_index - 1] = canonical_decimal(spec.close)
    scenarios: dict[str, dict[str, Any]] = {}
    metas: dict[str, dict[str, Any]] = {}
    for name in COST_ORDER:
        scenario, meta, _final = _build_scenario(
            name=name,
            specs=specs,
            window_start=window_start,
            bars=bars,
            candle_closes=candle_closes,
        )
        scenarios[name] = scenario
        metas[name] = meta
    base = scenarios["base"]
    base_trades = base["trades"]
    summaries = {
        name: {
            "cost_scenario": name,
            "initial_equity": scenario["initial_equity"],
            "final_equity": scenario["final_equity"],
            "net_return": float(
                Decimal(scenario["final_equity"]) / Decimal(scenario["initial_equity"]) - ONE
            ),
            "trade_count": len(scenario["trades"]),
            "reconciliation_ok": True,
            "reconciliation_residual": scenario["reconciliation_residual"],
        }
        for name, scenario in scenarios.items()
    }
    returns = {name: summaries[name]["net_return"] for name in COST_ORDER}
    optimistic_ge_base = returns["optimistic"] >= returns["base"]
    base_ge_conservative = returns["base"] >= returns["conservative"]
    exposure = metas["base"]["exposure"]
    candidate_exposure = {
        "average_exposure_fraction": float(exposure["average_exposure_fraction"]),
        "max_equity_exposure_fraction": float(exposure["max_equity_exposure_fraction"]),
        "max_entry_notional_fraction": float(exposure["max_entry_notional_fraction"]),
        "bar_weighted_capital_utilization": float(exposure["bar_weighted_capital_utilization"]),
    }
    base_daily = daily_curve(base["mark_to_market_curve"])
    base_max_dd = ZERO
    peak = INITIAL
    for row in base["mark_to_market_curve"]:
        equity = Decimal(row["equity"])
        if equity > peak:
            peak = equity
        if peak > ZERO:
            base_max_dd = max(base_max_dd, (peak - equity) / peak)
    base_costs = COST_SCENARIOS["base"]
    full = benchmark_row(
        name="buy_and_hold_full",
        exposure_fraction=ONE,
        entry_ref=Decimal(bh_entry_ref),
        exit_ref=Decimal(bh_exit_ref),
        costs=base_costs,
        window_start=window_start,
        window_end=window_end,
    )
    matched = benchmark_row(
        name="buy_and_hold_risk_matched",
        exposure_fraction=exposure["bar_weighted_capital_utilization"],
        entry_ref=Decimal(bh_entry_ref),
        exit_ref=Decimal(bh_exit_ref),
        costs=base_costs,
        window_start=window_start,
        window_end=window_end,
    )
    alias = copy.deepcopy(matched)
    alias["name"] = "buy_and_hold_exposure_matched"
    benchmarks = {
        "definition": "independent Stage 3AZ synthetic buy-and-hold benchmark",
        "cash": {
            "name": "cash",
            "exposure_fraction": 0.0,
            "initial_equity": str(q(INITIAL)),
            "final_equity": str(q(INITIAL)),
            "total_return": 0.0,
            "max_drawdown": 0.0,
            "cost_total": str(q(ZERO)),
        },
        "buy_and_hold_full": full,
        "buy_and_hold_risk_matched": matched,
        "buy_and_hold_exposure_matched": alias,
        "candidate_mean_exposure_fraction": candidate_exposure["average_exposure_fraction"],
        "candidate_bar_weighted_capital_utilization": candidate_exposure[
            "bar_weighted_capital_utilization"
        ],
        "candidate_exposure": candidate_exposure,
    }
    artifact: dict[str, Any] = {
        "schema_version": "1.0.0",
        "harness_version": "1.0.0",
        "statistics_method_version": "1.0.0",
        "benchmark_method_version": "1.0.0",
        "strategy_id": "btcusdt_4h_trend_pullback_continuation_v1",
        "strategy_version": "1.0.0",
        "preregistration_sha256": (
            "a63a17f51c5ddd3c10c4380ba1fd61d13a2e03ba3a3358b5fdfc3922d995c484"
        ),
        "config_hash": FROZEN_CONFIG_HASH,
        "repository_commit": None,
        "period": {
            "label": label,
            "start": window_start.isoformat(),
            "end_exclusive": window_end.isoformat(),
            "bars_processed": bars,
            "authorized_historical_period": label in AUTHORIZED_PERIODS,
            "test_period_touched": False,
            "quarantine_touched": False,
        },
        "cost_scenario": "base",
        "cost_scenarios_bp_per_side": copy.deepcopy(FROZEN_COST_SCENARIOS),
        "config": copy.deepcopy(artifact_config_dict(FROZEN_CONFIG)),
        "scenario_evidence": {
            "schema_version": SCHEMA,
            "candle_closes": list(candle_closes),
            "market_data_sha256": market_digest(candle_closes),
            "scenarios": scenarios,
        },
        "daily_equity_curve": base_daily,
        "candidate": {
            "initial_equity": base["initial_equity"],
            "final_equity": base["final_equity"],
            "net_return": summaries["base"]["net_return"],
            "bars_processed": bars,
            "trade_count": len(base_trades),
            "reconciliation_ok": True,
            "reconciliation_residual": base["reconciliation_residual"],
            "trades": copy.deepcopy(base_trades),
            "events": copy.deepcopy(base["events"]),
            "mark_to_market_curve": copy.deepcopy(base["mark_to_market_curve"]),
        },
        "ledger_audit": {
            "base": {
                "ok": True,
                "trade_count": len(base_trades),
                "errors": [],
                "cash_final_replayed": base["final_equity"],
                "timestamps_verified": True,
                "fills_verified": True,
                "fees_verified": True,
                "ledger_identities_verified": True,
            },
            "by_scenario": {
                name: {
                    "ok": True,
                    "trade_count": len(scenario["trades"]),
                    "errors": [],
                }
                for name, scenario in scenarios.items()
            },
        },
        "statistics": {
            "trade": full_trade_report(base_trades),
            "portfolio_bootstraps": portfolio_section(base_daily),
            "daily_return_count": max(0, len(base_daily) - 1),
            "max_drawdown": float(base_max_dd),
            "folds": fold_report(base_trades, bars=bars),
            "exposure": candidate_exposure,
            "risk_limits_ok": True,
            "scenario_summaries": summaries,
            "cost_sensitivity": {
                "net_returns": returns,
                "returns": dict(returns),
                "optimistic_ge_base": optimistic_ge_base,
                "base_ge_conservative": base_ge_conservative,
                "monotonic_non_increasing": optimistic_ge_base and base_ge_conservative,
            },
        },
        "benchmarks": benchmarks,
        "gap_stop_report": gap_report(base_trades),
        "regime_analysis": {},
        "decision": "INCONCLUSIVE",
        "gate_metrics": {},
        "gates": [],
        "decision_reason": "synthetic Stage 3AZ source-period artifact",
    }
    artifact["regime_analysis"] = regime_analysis(
        candles_for_artifact(artifact),
        [Trade(**row) for row in base_trades],
    )
    return artifact


def make_pair(
    *,
    dev_specs: Sequence[TradeSpec] | None = None,
    val_specs: Sequence[TradeSpec] | None = None,
    **kwargs: Any,
) -> tuple[dict[str, Any], dict[str, Any]]:
    if dev_specs is None:
        dev_specs = small_specs(label="development")
    if val_specs is None:
        val_specs = small_specs(label="validation")
    dev = make_artifact(label="development", specs=dev_specs, **kwargs)
    val = make_artifact(label="validation", specs=val_specs, **kwargs)
    return dev, val


def quarter_starts(year: int, quarters: Iterable[int] = (1, 2, 3, 4)) -> list[datetime]:
    return [datetime(year, (quarter - 1) * 3 + 1, 1, tzinfo=UTC) for quarter in quarters]


def specs_across_quarters(
    *,
    label: str,
    count: int,
    quarters: Sequence[datetime],
    spacing_bars: int = 8,
    first_offset_bars: int = 2,
    **overrides: Any,
) -> list[TradeSpec]:
    start, end = SPLITS[label]
    specs: list[TradeSpec] = []
    for index in range(count):
        quarter = quarters[index % len(quarters)]
        occurrence = index // len(quarters)
        entry_time = quarter + H4 * (first_offset_bars + spacing_bars * occurrence)
        if not (start <= entry_time < end):
            raise AssertionError("fixture entry outside split")
        entry_index = int((entry_time - start).total_seconds() // H4.total_seconds())
        values = dict(overrides)
        values.setdefault("entry_index", entry_index)
        values.setdefault("exit_index", entry_index + 1)
        specs.append(TradeSpec(**values))
    specs.sort(key=lambda spec: spec.entry_index)
    return specs


def small_specs(*, label: str) -> list[TradeSpec]:
    quarter = SPLITS[label][0]
    entry_time = quarter + H4 * 2
    start = SPLITS[label][0]
    entry_index = int((entry_time - start).total_seconds() // H4.total_seconds())
    return [TradeSpec(entry_index=entry_index, exit_index=entry_index + 1)]
