"""Deterministic synthetic artifact construction helpers for Stage 3AY tests.

The helpers never read market data.  They rebuild all economic, scenario,
ledger, curve, benchmark, and report evidence from a supplied synthetic
template artifact so that fixtures remain genuinely consistent under the
strict Stage 3AY trust boundary.
"""

from __future__ import annotations

import copy
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal
from typing import Any

from _stage3ba_candle_helpers import candles_for_artifact

from app.services.backtest.stage3aq import COST_SCENARIOS, Trade
from app.services.backtest.stage3as.config import (
    COST_ORDER,
    EXPECTED_PERIOD_BARS,
    FROZEN_CONFIG,
    SPLITS,
)
from app.services.backtest.stage3as.integrity import (
    canonical_decimal_string,
    market_data_closes_digest,
)
from app.services.backtest.stage3as.metrics import (
    fold_statistics,
    half_year_trade_report,
    regime_analysis,
)

H4 = timedelta(hours=4)
ONE_STEP = Decimal("0.000001")
SCHEMA_VERSION = "stage3ba-scenario-evidence-v2"


def _q(value: Decimal) -> Decimal:
    return value.quantize(ONE_STEP, rounding=ROUND_HALF_UP)


def _floor_to_step(value: Decimal, step: Decimal = ONE_STEP) -> Decimal:
    return (value / step).to_integral_value(rounding=ROUND_DOWN) * step


def _canonical_decimal(value: object) -> str:
    d = Decimal(str(value))
    if d == 0:
        return "0"
    text = format(d.normalize(), "f")
    return text


def _fmt(value: Decimal) -> str:
    return str(_q(value))


def _summary_row(trades: Sequence[dict[str, Any]]) -> dict[str, Any]:
    count = len(trades)
    gross = sum((Decimal(t["gross_pnl"]) for t in trades), Decimal("0"))
    net = sum((Decimal(t["net_pnl"]) for t in trades), Decimal("0"))
    cost = sum((Decimal(t["total_cost"]) for t in trades), Decimal("0"))
    planned = sum((Decimal(t["planned_risk_amount"]) for t in trades), Decimal("0"))
    notional = sum((Decimal(t["entry_notional"]) for t in trades), Decimal("0"))
    wins = sum((1 for t in trades if Decimal(t["net_pnl"]) > 0), 0)
    gross_bp = float(gross / notional * Decimal("10000")) if notional > 0 else None
    net_r = float(net / planned) if planned > 0 else None
    return {
        "trade_count": count,
        "gross_pnl_before_costs": _fmt(gross),
        "net_pnl": _fmt(net),
        "total_cost": _fmt(cost),
        "gross_expectancy_bp": gross_bp,
        "net_expectancy_r": net_r,
        "win_rate": wins / count if count else None,
        "entry_notional_sum": _fmt(notional),
        "planned_risk_sum": _fmt(planned),
        "win_count": wins,
    }


def _trade_to_dict(t: Trade) -> dict[str, Any]:
    from dataclasses import asdict

    return dict(asdict(t))


def _trades_from_dicts(rows: Sequence[dict[str, Any]]) -> list[Trade]:
    return [Trade(**row) for row in rows]  # type: ignore[arg-type]


def _scenario_base(template: dict[str, Any], name: str) -> dict[str, Any]:
    evidence = template.get("scenario_evidence")
    if isinstance(evidence, dict):
        scenarios = evidence.get("scenarios")
        if isinstance(scenarios, dict) and name in scenarios:
            return scenarios[name]
    raise AssertionError("template must contain complete scenario_evidence")


def _event_template(scenario: dict[str, Any], event_type: str) -> dict[str, Any]:
    for event in scenario["events"]:
        if event["event"] == event_type:
            return copy.deepcopy(event)
    raise AssertionError(f"template scenario missing {event_type}")


def _build_trade(
    base_trade: dict[str, Any],
    *,
    start: datetime,
    trade_id: int,
    entry_index: int,
    exit_index: int,
) -> dict[str, Any]:
    trade = copy.deepcopy(base_trade)
    signal_index = entry_index - 1
    entry_time = start + H4 * entry_index
    exit_reason = trade["exit_reason"]
    if exit_reason == "stop_loss":
        exit_signal_time: str | None = None
        exit_execution_time = start + H4 * exit_index
    elif exit_reason == "end_of_data_liquidation":
        exit_execution_time = start + H4 * (exit_index + 1)
        exit_signal_time = exit_execution_time.isoformat()
    else:
        exit_execution_time = start + H4 * exit_index
        exit_signal_time = exit_execution_time.isoformat()
    trade.update(
        {
            "trade_id": trade_id,
            "signal_bar_index": signal_index,
            "entry_bar_index": entry_index,
            "exit_bar_index": exit_index,
            "holding_bars": exit_index - entry_index,
            "signal_timestamp": entry_time.isoformat(),
            "entry_execution_timestamp": entry_time.isoformat(),
            "exit_signal_timestamp": exit_signal_time,
            "exit_execution_timestamp": exit_execution_time.isoformat(),
        }
    )
    return trade


def _build_events(
    scenario: dict[str, Any],
    trade: dict[str, Any],
    *,
    order_seed: int,
    candle_closes: Sequence[str],
) -> list[tuple[int, int, dict[str, Any]]]:
    """Construct canonical lifecycle events cloned from template event fields."""
    del order_seed
    events: list[tuple[int, int, dict[str, Any]]] = []
    signal_tpl = _event_template(scenario, "entry_signal")
    signal_index = trade["signal_bar_index"]
    signal_tpl.update(
        {
            "bar": signal_index,
            "close": candle_closes[signal_index],
            "target": trade["target_price"],
        }
    )
    events.append((signal_index, 0, signal_tpl))

    entry_tpl = _event_template(scenario, "entry_filled")
    entry_tpl.update(
        {
            "bar": trade["entry_bar_index"],
            "entry_price": trade["entry_price"],
            "quantity": trade["quantity"],
            "stop": trade["initial_stop_trigger"],
            "target": trade["target_price"],
            "cap_binding": trade["cap_binding"],
        }
    )
    events.append((trade["entry_bar_index"], 1, entry_tpl))

    reason = trade["exit_reason"]
    if reason in {"target", "trend_break", "time_exit"}:
        sched_tpl = _event_template(scenario, "exit_scheduled")
        sched_tpl.update(
            {
                "bar": trade["exit_bar_index"] - 1,
                "reason": reason,
            }
        )
        events.append((trade["exit_bar_index"] - 1, 2, sched_tpl))
    exit_tpl = _event_template(scenario, "exit_filled")
    exit_tpl.update(
        {
            "bar": trade["exit_bar_index"],
            "reason": reason,
            "fill": trade["exit_price"],
            "net_pnl": trade["net_pnl"],
        }
    )
    events.append(
        (
            trade["exit_bar_index"],
            3 if reason in {"target", "trend_break", "time_exit"} else 2,
            exit_tpl,
        )
    )
    return events


def _build_curve(
    trades: list[dict[str, Any]],
    *,
    start: datetime,
    bars: int,
    candle_closes: Sequence[str],
) -> list[dict[str, str]]:
    entries = {int(t["entry_bar_index"]): t for t in trades}
    exits = {int(t["exit_bar_index"]): t for t in trades}
    if len(entries) != len(trades) or len(exits) != len(trades):
        raise AssertionError("fixture schedules must not share entry/exit bars")
    cash = _q(Decimal("1000"))
    active: dict[str, Any] | None = None
    rows: list[dict[str, str]] = []
    for bar in range(bars):
        if bar in entries:
            if active is not None:
                raise AssertionError("fixture entry while position open")
            trade = entries[bar]
            cash -= _q(Decimal(trade["entry_notional"]) + Decimal(trade["entry_fee"]))
            active = trade
        if bar in exits:
            if active is None or exits[bar] is not active:
                raise AssertionError("fixture exit does not match active trade")
            trade = exits[bar]
            cash += _q(Decimal(trade["quantity"]) * Decimal(trade["exit_price"]))
            cash -= _q(Decimal(trade["exit_fee"]))
            active = None
        if active is not None:
            position = _q(Decimal(active["quantity"]) * Decimal(candle_closes[bar]))
        else:
            position = _q(Decimal("0"))
        cash = _q(cash)
        equity = _q(cash + position)
        timestamp = (start + H4 * (bar + 1)).astimezone(UTC).isoformat()
        rows.append(
            {
                "timestamp": timestamp,
                "cash": str(cash),
                "position_value": str(position),
                "equity": str(equity),
            }
        )
    if active is not None:
        raise AssertionError("fixture curve ended with open position")
    return rows


def _exposure(
    trades: list[dict[str, Any]],
    curve: list[dict[str, str]],
    *,
    bars: int,
) -> dict[str, Decimal]:
    fractions = [
        (Decimal(row["position_value"]) / Decimal(row["equity"]))
        if Decimal(row["equity"]) > 0
        else Decimal("0")
        for row in curve
    ]
    average = sum(fractions, Decimal("0")) / Decimal(len(fractions)) if fractions else Decimal("0")
    maximum = max(fractions) if fractions else Decimal("0")
    entry_fractions: list[Decimal] = []
    for trade in trades:
        planned = Decimal(trade["planned_risk_amount"])
        if planned > 0:
            entry_fractions.append(Decimal(trade["entry_notional"]) / (planned / Decimal("0.01")))
    deployed = Decimal("0")
    for trade in trades:
        span = max(1, int(trade["exit_bar_index"]) - int(trade["entry_bar_index"]) + 1)
        deployed += Decimal(trade["entry_notional"]) * Decimal(span)
    utilization = (
        min(Decimal("1"), deployed / (Decimal("1000") * Decimal(bars)))
        if bars > 0
        else Decimal("0")
    )
    return {
        "average_exposure_fraction": average,
        "max_equity_exposure_fraction": maximum,
        "max_entry_notional_fraction": max(entry_fractions) if entry_fractions else Decimal("0"),
        "bar_weighted_capital_utilization": utilization,
    }


def _benchmark_row(
    *,
    name: str,
    exposure_fraction: Decimal,
    entry_ref: Decimal,
    exit_ref: Decimal,
    costs: Any,
    start: datetime,
    end_exclusive: datetime,
) -> dict[str, Any]:
    initial_equity = Decimal("1000")
    entry_fill = _q(entry_ref * (Decimal("1") + costs.adverse_rate))
    exit_fill = _q(exit_ref * (Decimal("1") - costs.adverse_rate))
    allocated = initial_equity * exposure_fraction
    quantity = _floor_to_step(allocated / (entry_fill * (Decimal("1") + costs.fee_rate)))
    entry_notional = _q(quantity * entry_fill)
    entry_fee = _q(entry_notional * costs.fee_rate)
    exit_notional = _q(quantity * exit_fill)
    exit_fee = _q(exit_notional * costs.fee_rate)
    final_equity = _q(initial_equity - entry_notional - entry_fee + exit_notional - exit_fee)
    gross = _q((exit_ref - entry_ref) * quantity)
    adverse = _q((entry_notional - quantity * entry_ref) + (quantity * exit_ref - exit_notional))
    total_cost = _q(entry_fee + exit_fee + adverse)
    net_pnl = _q(final_equity - initial_equity)
    return {
        "name": name,
        "exposure_fraction": float(exposure_fraction),
        "initial_equity": _fmt(initial_equity),
        "final_equity": str(final_equity),
        "gross_pnl_before_costs": str(gross),
        "fees": str(_q(entry_fee + exit_fee)),
        "adverse_cost": str(adverse),
        "total_cost": str(total_cost),
        "net_pnl": str(net_pnl),
        "total_return": float(final_equity / initial_equity - Decimal("1")),
        "entry_fill": str(entry_fill),
        "exit_fill": str(exit_fill),
        "quantity": str(quantity),
        "entry_notional": str(entry_notional),
        "entry_fee": str(entry_fee),
        "exit_notional": str(exit_notional),
        "exit_fee": str(exit_fee),
        "entry_reference_price": str(entry_ref),
        "exit_reference_price": str(exit_ref),
        "start": start.astimezone(UTC).isoformat(),
        "end": (end_exclusive - H4).astimezone(UTC).isoformat(),
    }


def _build_benchmarks(
    template: dict[str, Any],
    *,
    exposure: dict[str, Decimal],
    start: datetime,
    end_exclusive: datetime,
) -> dict[str, Any]:
    source = copy.deepcopy(template["benchmarks"])
    costs = COST_SCENARIOS["base"]
    full_ref_entry = Decimal(source["buy_and_hold_full"]["entry_reference_price"])
    full_ref_exit = Decimal(source["buy_and_hold_full"]["exit_reference_price"])
    matched_ref_entry = Decimal(source["buy_and_hold_risk_matched"]["entry_reference_price"])
    matched_ref_exit = Decimal(source["buy_and_hold_risk_matched"]["exit_reference_price"])
    risk_fraction = exposure["bar_weighted_capital_utilization"]
    full = _benchmark_row(
        name="buy_and_hold_full",
        exposure_fraction=Decimal("1"),
        entry_ref=full_ref_entry,
        exit_ref=full_ref_exit,
        costs=costs,
        start=start,
        end_exclusive=end_exclusive,
    )
    matched = _benchmark_row(
        name="buy_and_hold_risk_matched",
        exposure_fraction=risk_fraction,
        entry_ref=matched_ref_entry,
        exit_ref=matched_ref_exit,
        costs=costs,
        start=start,
        end_exclusive=end_exclusive,
    )
    alias = dict(matched)
    alias["name"] = "buy_and_hold_exposure_matched"
    return {
        "definition": source["definition"],
        "cash": {
            "name": "cash",
            "exposure_fraction": 0.0,
            "initial_equity": "1000.000000",
            "final_equity": "1000.000000",
            "total_return": 0.0,
            "max_drawdown": 0.0,
            "cost_total": "0.000000",
        },
        "buy_and_hold_full": full,
        "buy_and_hold_risk_matched": matched,
        "buy_and_hold_exposure_matched": alias,
        "candidate_mean_exposure_fraction": float(exposure["average_exposure_fraction"]),
        "candidate_bar_weighted_capital_utilization": float(risk_fraction),
        "candidate_exposure": {
            "average_exposure_fraction": float(exposure["average_exposure_fraction"]),
            "max_equity_exposure_fraction": float(exposure["max_equity_exposure_fraction"]),
            "max_entry_notional_fraction": float(exposure["max_entry_notional_fraction"]),
            "bar_weighted_capital_utilization": float(risk_fraction),
        },
    }


def _build_gap_report(trades: list[dict[str, Any]]) -> dict[str, Any]:
    gap_trades: list[dict[str, Any]] = []
    normal_stops: list[dict[str, Any]] = []
    for trade in trades:
        if trade["exit_reason"] != "stop_loss":
            continue
        if Decimal(trade["exit_reference_price"]) < Decimal(trade["initial_stop_trigger"]):
            gap_trades.append(trade)
        else:
            normal_stops.append(trade)
    gap_net = _q(sum((Decimal(t["net_pnl"]) for t in gap_trades), Decimal("0")))
    normal_net = _q(sum((Decimal(t["net_pnl"]) for t in normal_stops), Decimal("0")))
    excess = _q(
        sum(
            (
                max(Decimal("0"), -Decimal(t["net_pnl"]) - Decimal(t["initial_risk_amount"]))
                for t in gap_trades
            ),
            Decimal("0"),
        )
    )
    gap_r = [Decimal(t["realized_r"]) for t in gap_trades]
    return {
        "gap_through_stop_count": len(gap_trades),
        "gap_through_stop_trade_ids": [t["trade_id"] for t in gap_trades],
        "gap_through_stop_net_pnl": str(gap_net),
        "gap_through_stop_loss_beyond_initial_risk": str(excess),
        "gap_through_stop_mean_realized_r": (
            float(sum(gap_r, Decimal("0")) / Decimal(len(gap_r))) if gap_r else None
        ),
        "gap_through_stop_worst_realized_r": float(min(gap_r)) if gap_r else None,
        "normal_stop_loss_count": len(normal_stops),
        "normal_stop_loss_trade_ids": [t["trade_id"] for t in normal_stops],
        "normal_stop_loss_net_pnl": str(normal_net),
        "all_stop_loss_count": len(gap_trades) + len(normal_stops),
        "classification_rule": (
            "stop_loss with exit_reference_price < initial_stop_trigger is a "
            "gap-through stop; all other stop_loss exits are normal stops"
        ),
    }


def _cheap_trade_stats(rows: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Compute non-bootstrap trade statistics exactly from canonical rows."""
    if not rows:
        return {
            "trade_count": 0,
            "entry_quarter_count": 0,
            "entry_quarters": [],
            "gross_expectancy_bp": None,
            "gross_expectancy_ci_low_bp": None,
            "gross_expectancy_ci_high_bp": None,
            "net_expectancy_r": None,
            "net_expectancy_ci_low_r": None,
            "net_expectancy_ci_high_r": None,
            "top1_gross_win_share": None,
            "top3_gross_win_share": None,
            "ex_top3_gross_win_share": None,
            "top1_gross_win_trade_id": None,
            "top3_gross_win_trade_ids": [],
            "total_gross_wins": "0.000000",
            "ex_top3_net_pnl": "0.000000",
            "win_rate": None,
            "total_net_pnl": "0.000000",
            "total_gross_pnl_before_costs": "0.000000",
            "total_fees": "0.000000",
            "total_spread_cost": "0.000000",
            "total_slippage_cost": "0.000000",
            "total_impact_cost": "0.000000",
            "total_cost": "0.000000",
            "planned_risk_sum": "0.000000",
        }
    gross_bp: list[float] = []
    net_r: list[float] = []
    quarters: set[str] = set()
    gross_wins: list[tuple[Decimal, int]] = []
    total_gross = Decimal("0")
    total_net = Decimal("0")
    total_fees = Decimal("0")
    total_spread = Decimal("0")
    total_slippage = Decimal("0")
    total_impact = Decimal("0")
    total_cost = Decimal("0")
    total_planned = Decimal("0")
    wins = 0
    for row in rows:
        gross = Decimal(row["gross_pnl"])
        net = Decimal(row["net_pnl"])
        notional = Decimal(row["entry_notional"])
        planned = Decimal(row["planned_risk_amount"])
        total_gross += gross
        total_net += net
        total_fees += Decimal(row["fees"])
        total_spread += Decimal(row["spread_cost"])
        total_slippage += Decimal(row["slippage_cost"])
        total_impact += Decimal(row["impact_cost"])
        total_cost += Decimal(row["total_cost"])
        total_planned += planned
        if net > 0:
            wins += 1
        if gross > 0:
            gross_wins.append((gross, int(row["trade_id"])))
        gross_bp.append(
            float(gross / notional * Decimal("10000")) if notional > 0 else float("nan")
        )
        net_r.append(float(net / planned) if planned > 0 else float("nan"))
        stamp = datetime.fromisoformat(row["entry_execution_timestamp"])
        quarters.add(f"{stamp.year:04d}-Q{(stamp.month - 1) // 3 + 1}")
    gross_mean = sum(gross_bp) / len(gross_bp) if gross_bp else None
    net_mean = sum(net_r) / len(net_r) if net_r else None
    ranked = sorted(gross_wins, key=lambda item: (-item[0], item[1]))
    total_wins = sum((value for value, _ in gross_wins), Decimal("0"))
    top1 = top3 = ex_top3 = None
    if total_wins > 0:
        top1 = float(ranked[0][0] / total_wins)
        top3_total = sum((value for value, _ in ranked[:3]), Decimal("0"))
        top3 = float(top3_total / total_wins)
        ex_top3 = float((total_wins - top3_total) / total_wins)
    top3_ids = [tid for _, tid in ranked[:3]]
    top3_set = set(top3_ids)
    ex_top3_net = _q(
        sum(
            (Decimal(t["net_pnl"]) for t in rows if int(t["trade_id"]) not in top3_set),
            Decimal("0"),
        )
    )
    return {
        "trade_count": len(rows),
        "entry_quarter_count": len(quarters),
        "entry_quarters": sorted(quarters),
        "gross_expectancy_bp": gross_mean,
        "gross_expectancy_ci_low_bp": None,
        "gross_expectancy_ci_high_bp": None,
        "net_expectancy_r": net_mean,
        "net_expectancy_ci_low_r": None,
        "net_expectancy_ci_high_r": None,
        "top1_gross_win_share": top1,
        "top3_gross_win_share": top3,
        "ex_top3_gross_win_share": ex_top3,
        "top1_gross_win_trade_id": ranked[0][1] if ranked else None,
        "top3_gross_win_trade_ids": top3_ids,
        "total_gross_wins": _fmt(total_wins),
        "ex_top3_net_pnl": str(ex_top3_net),
        "win_rate": wins / len(rows),
        "total_net_pnl": _fmt(total_net),
        "total_gross_pnl_before_costs": _fmt(total_gross),
        "total_fees": _fmt(total_fees),
        "total_spread_cost": _fmt(total_spread),
        "total_slippage_cost": _fmt(total_slippage),
        "total_impact_cost": _fmt(total_impact),
        "total_cost": _fmt(total_cost),
        "planned_risk_sum": _fmt(total_planned),
    }


def _build_regime(trades: list[dict[str, Any]]) -> dict[str, Any]:
    summary = _summary_row(trades)
    return {
        "note": "Synthetic fixture descriptive reporting only.",
        "trend_context_definition": "synthetic fixture",
        "volatility_context_definition": "synthetic fixture",
        "by_calendar_half_year": half_year_trade_report(_trades_from_dicts(trades)),
        "by_trend_context": ({"mild_uptrend": copy.deepcopy(summary)} if trades else {}),
        "by_volatility_context": ({"lower_volatility": copy.deepcopy(summary)} if trades else {}),
        "by_combined_context": (
            {"mild_uptrend|lower_volatility": copy.deepcopy(summary)} if trades else {}
        ),
    }


def _split_adverse_cost(
    adverse: Decimal, reference_notional: Decimal, costs: Any
) -> tuple[Decimal, Decimal, Decimal]:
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
    for component in order:
        if residual == 0:
            break
        value = components[component]
        if residual > 0 or value + residual >= 0:
            components[component] = _q(value + residual)
            residual = Decimal("0")
        else:
            residual = _q(residual + value)
            components[component] = Decimal("0")
    if residual != 0:
        raise AssertionError("unable to split fixture adverse cost")
    return components["spread"], components["slippage"], components["impact"]


def _sized_trade_row(
    base_trade_tpl: dict[str, Any],
    *,
    signal_tpl: dict[str, Any],
    costs: Any,
    cash_before_entry: Decimal,
    start: datetime,
    trade_id: int,
    entry_index: int,
    exit_index: int,
) -> dict[str, Any]:
    entry_ref = _q(Decimal(base_trade_tpl["entry_reference_price"]))
    exit_ref = _q(Decimal(base_trade_tpl["exit_reference_price"]))
    entry_price = _q(entry_ref * (Decimal("1") + costs.adverse_rate))
    exit_price = _q(exit_ref * (Decimal("1") - costs.adverse_rate))
    atr = Decimal(signal_tpl["atr"])
    stop_trigger = _q(entry_price - Decimal("2.0") * atr)
    stop_fill = _q(stop_trigger * (Decimal("1") - costs.adverse_rate))
    target = _q(Decimal(base_trade_tpl["target_price"]))
    planned_risk = cash_before_entry * Decimal("0.01")
    risk_per_unit = entry_price - stop_fill
    candidates = {
        "risk": planned_risk / risk_per_unit,
        "exposure": cash_before_entry * Decimal("0.50") / entry_price,
        "cash": cash_before_entry / (entry_price * (Decimal("1") + costs.fee_rate)),
    }
    minimum = min(candidates.values())
    cap_binding = "+".join(sorted(name for name, value in candidates.items() if value == minimum))
    quantity = _floor_to_step(minimum, ONE_STEP)
    entry_notional = _q(quantity * entry_price)
    entry_fee = _q(entry_notional * costs.fee_rate)
    exit_notional = _q(quantity * exit_price)
    exit_fee = _q(exit_notional * costs.fee_rate)
    fees = _q(entry_fee + exit_fee)
    gross = _q((exit_ref - entry_ref) * quantity)
    net = _q((exit_notional - exit_fee) - (entry_notional + entry_fee))
    entry_spread, entry_slippage, entry_impact = _split_adverse_cost(
        entry_notional - quantity * entry_ref,
        quantity * entry_ref,
        costs,
    )
    exit_spread, exit_slippage, exit_impact = _split_adverse_cost(
        quantity * exit_ref - exit_notional,
        quantity * exit_ref,
        costs,
    )
    spread = _q(entry_spread + exit_spread)
    slippage = _q(entry_slippage + exit_slippage)
    impact = _q(entry_impact + exit_impact)
    residual = _q(gross - fees - spread - slippage - impact - net)
    components = {"spread": spread, "slippage": slippage, "impact": impact}
    for component in ("spread", "slippage", "impact"):
        if residual == 0:
            break
        value = components[component]
        if residual > 0 or value + residual >= 0:
            components[component] = _q(value + residual)
            residual = Decimal("0")
        else:
            residual = _q(residual + value)
            components[component] = Decimal("0")
    if residual != 0:
        raise AssertionError("unable to reconcile fixture cost components")
    spread = components["spread"]
    slippage = components["slippage"]
    impact = components["impact"]
    total_cost = _q(fees + spread + slippage + impact)
    risk_amount = quantity * risk_per_unit
    initial_risk = _q(risk_amount)
    effective_risk = _q(risk_amount / cash_before_entry)
    realized_r = _q(net / planned_risk)
    trade = _build_trade(
        base_trade_tpl,
        start=start,
        trade_id=trade_id,
        entry_index=entry_index,
        exit_index=exit_index,
    )
    trade.update(
        {
            "entry_reference_price": str(entry_ref),
            "entry_price": str(entry_price),
            "exit_reference_price": str(exit_ref),
            "exit_price": str(exit_price),
            "quantity": str(quantity),
            "entry_notional": str(entry_notional),
            "initial_stop_trigger": str(stop_trigger),
            "initial_stop_fill": str(stop_fill),
            "target_price": str(target),
            "planned_risk_amount": str(planned_risk),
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
            "cap_binding": cap_binding,
        }
    )
    return trade


def build_coherent_artifact(
    template: dict[str, Any],
    *,
    label: str,
    start: datetime,
    end_exclusive: datetime,
    bars_processed: int,
    trade_specs: Sequence[dict[str, Any]],
) -> dict[str, Any]:
    """Build a fully coherent artifact for an authorized or synthetic split.

    ``trade_specs`` items require ``trade_id``, ``entry_index`` and optionally
    ``exit_index`` (defaults to entry_index + 2).
    """

    artifact = copy.deepcopy(template)
    artifact["period"] = {
        "label": label,
        "start": start.astimezone(UTC).isoformat(),
        "end_exclusive": end_exclusive.astimezone(UTC).isoformat(),
        "bars_processed": bars_processed,
        "authorized_historical_period": label in SPLITS,
        "test_period_touched": False,
        "quarantine_touched": False,
    }
    scenario_rows: dict[str, list[dict[str, Any]]] = {}
    scenario_events: dict[str, list[dict[str, Any]]] = {}
    scenario_curves: dict[str, list[dict[str, str]]] = {}
    scenario_evidence: dict[str, Any] = {}
    scenario_summaries: dict[str, Any] = {}
    scenario_returns_dec: dict[str, Decimal] = {}

    base_signal_tpl = _event_template(_scenario_base(template, "base"), "entry_signal")
    signal_close = canonical_decimal_string(
        base_signal_tpl["close"], field_name="fixture signal close"
    )
    candle_closes = ["100"] * bars_processed
    benchmark_source = template.get("benchmarks", {}).get("buy_and_hold_full", {})
    exit_reference = benchmark_source.get("exit_reference_price")
    if type(exit_reference) is not str:
        raise AssertionError("template missing benchmark exit reference price")
    candle_closes[-1] = canonical_decimal_string(
        exit_reference, field_name="fixture benchmark exit reference"
    )
    for spec in trade_specs:
        entry_index = int(spec["entry_index"])
        if entry_index < 1 or entry_index > bars_processed:
            raise AssertionError("fixture signal bar outside period")
        candle_closes[entry_index - 1] = signal_close

    for name in COST_ORDER:
        scenario_tpl = _scenario_base(template, name)
        base_trade_tpl = scenario_tpl["trades"][0]
        rows: list[dict[str, Any]] = []
        events: list[tuple[int, int, dict[str, Any]]] = []
        signal_tpl = _event_template(scenario_tpl, "entry_signal")
        costs = COST_SCENARIOS[name]
        cash = _q(Decimal("1000"))
        ordered_specs = sorted(
            trade_specs, key=lambda item: (int(item["entry_index"]), int(item["trade_id"]))
        )
        for spec_index, spec in enumerate(ordered_specs):
            entry_index = int(spec["entry_index"])
            exit_index = int(spec.get("exit_index", entry_index + 2))
            trade = _sized_trade_row(
                base_trade_tpl,
                signal_tpl=signal_tpl,
                costs=costs,
                cash_before_entry=cash,
                start=start,
                trade_id=int(spec["trade_id"]),
                entry_index=entry_index,
                exit_index=exit_index,
            )
            cash = _q(
                cash
                - Decimal(trade["entry_notional"])
                - Decimal(trade["entry_fee"])
                + _q(Decimal(trade["quantity"]) * Decimal(trade["exit_price"]))
                - Decimal(trade["exit_fee"])
            )
            rows.append(trade)
            events.extend(
                _build_events(
                    scenario_tpl,
                    trade,
                    order_seed=spec_index,
                    candle_closes=candle_closes,
                )
            )
        events.sort(key=lambda item: (item[0], item[1]))
        events_list = [event for _, _, event in events]
        curve = _build_curve(
            rows,
            start=start,
            bars=bars_processed,
            candle_closes=candle_closes,
        )
        net_sum = _q(sum((Decimal(t["net_pnl"]) for t in rows), Decimal("0")))
        final_equity = _q(Decimal("1000") + net_sum)
        if curve and Decimal(curve[-1]["equity"]) != final_equity:
            raise AssertionError("fixture curve final equity does not reconcile")
        scenario_rows[name] = rows
        scenario_events[name] = events_list
        scenario_curves[name] = curve
        scenario_evidence[name] = {
            "cost_scenario": name,
            "initial_equity": "1000.000000",
            "final_equity": str(final_equity),
            "net_pnl_sum": str(net_sum),
            "reconciliation_ok": True,
            "reconciliation_residual": "0.000000",
            "bars_processed": bars_processed,
            "trades": rows,
            "events": events_list,
            "mark_to_market_curve": curve,
        }
        scenario_returns_dec[name] = final_equity / Decimal("1000") - Decimal("1")
        scenario_summaries[name] = {
            "cost_scenario": name,
            "initial_equity": "1000.000000",
            "final_equity": str(final_equity),
            "net_return": float(scenario_returns_dec[name]),
            "trade_count": len(rows),
            "reconciliation_ok": True,
            "reconciliation_residual": "0.000000",
        }

    base_rows = scenario_rows["base"]
    base_curve = scenario_curves["base"]
    base_final = Decimal(scenario_evidence["base"]["final_equity"])
    exposure = _exposure(base_rows, base_curve, bars=bars_processed)

    artifact["scenario_evidence"] = {
        "schema_version": SCHEMA_VERSION,
        "candle_closes": list(candle_closes),
        "market_data_sha256": market_data_closes_digest(candle_closes),
        "scenarios": scenario_evidence,
    }
    artifact["candidate"] = {
        "initial_equity": "1000.000000",
        "final_equity": str(base_final),
        "net_return": float(base_final / Decimal("1000") - Decimal("1")),
        "bars_processed": bars_processed,
        "trade_count": len(base_rows),
        "reconciliation_ok": True,
        "reconciliation_residual": "0.000000",
        "trades": base_rows,
        "events": scenario_events["base"],
        "mark_to_market_curve": base_curve,
    }

    # Daily equity curve derived from base curve timestamps.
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
    daily = [by_day[key] for key in sorted(by_day)]
    artifact["daily_equity_curve"] = daily
    max_dd = 0.0
    peak = Decimal("1000")
    for row in base_curve:
        equity = Decimal(row["equity"])
        if equity > peak:
            peak = equity
        if peak > 0:
            max_dd = max(max_dd, float((peak - equity) / peak))

    template_stats = copy.deepcopy(template.get("statistics", {}))
    template_trade_stats = _cheap_trade_stats(base_rows)
    folds = fold_statistics(
        [(int(t["exit_bar_index"]), Decimal(t["net_pnl"])) for t in base_rows],
        total_bars=bars_processed,
        config=FROZEN_CONFIG,
    )
    daily_return_count = max(0, len(daily) - 1)
    portfolio = template_stats.get("portfolio_bootstraps")
    if not isinstance(portfolio, dict):
        portfolio = {
            "primary_block_days": FROZEN_CONFIG.block_days,
            "sensitivity_days": list(FROZEN_CONFIG.block_sensitivity_days),
            "primary": {"mean": None, "low": None, "high": None},
            "by_days": {
                str(day): {"mean": None, "low": None, "high": None}
                for day in FROZEN_CONFIG.block_sensitivity_days
            },
            "daily_return_count": daily_return_count,
        }
    else:
        portfolio = copy.deepcopy(portfolio)
        portfolio["daily_return_count"] = daily_return_count

    optimism_ge = scenario_returns_dec["optimistic"] >= scenario_returns_dec["base"]
    base_ge_cons = scenario_returns_dec["base"] >= scenario_returns_dec["conservative"]
    template_stats.update(
        {
            "trade": template_trade_stats,
            "portfolio_bootstraps": portfolio,
            "daily_return_count": daily_return_count,
            "max_drawdown": max_dd,
            "folds": folds,
            "exposure": {
                "average_exposure_fraction": float(exposure["average_exposure_fraction"]),
                "max_equity_exposure_fraction": float(exposure["max_equity_exposure_fraction"]),
                "max_entry_notional_fraction": float(exposure["max_entry_notional_fraction"]),
                "bar_weighted_capital_utilization": float(
                    exposure["bar_weighted_capital_utilization"]
                ),
            },
            "risk_limits_ok": True,
            "scenario_summaries": scenario_summaries,
            "cost_sensitivity": {
                "net_returns": {name: float(scenario_returns_dec[name]) for name in COST_ORDER},
                "returns": {name: float(scenario_returns_dec[name]) for name in COST_ORDER},
                "optimistic_ge_base": optimism_ge,
                "base_ge_conservative": base_ge_cons,
                "monotonic_non_increasing": optimism_ge and base_ge_cons,
            },
        }
    )
    artifact["statistics"] = template_stats
    artifact["ledger_audit"] = {
        "base": {
            "ok": True,
            "trade_count": len(base_rows),
            "errors": [],
            "cash_final_replayed": str(base_final),
            "timestamps_verified": True,
            "fills_verified": True,
            "fees_verified": True,
            "ledger_identities_verified": True,
        },
        "by_scenario": {
            name: {
                "ok": True,
                "trade_count": len(scenario_rows[name]),
                "errors": [],
            }
            for name in COST_ORDER
        },
    }
    artifact["gap_stop_report"] = _build_gap_report(base_rows)
    artifact["benchmarks"] = _build_benchmarks(
        template,
        exposure=exposure,
        start=start.astimezone(UTC),
        end_exclusive=end_exclusive.astimezone(UTC),
    )
    artifact["regime_analysis"] = regime_analysis(
        candles_for_artifact(artifact),
        [Trade(**row) for row in base_rows],
    )
    # Keep decision/report display fields for compatibility; gates for combined
    # outputs are always independently recomputed from validated rows.
    return artifact


def freeze_period_artifact(output: dict[str, Any], *, label: str) -> dict[str, Any]:
    """Rebase a synthetically evaluated artifact onto a frozen authorized split.

    Preserves the original trade bar indices/order and rebuilds every dependent
    scenario/curve/ledger/benchmark/report field against the frozen window.
    """

    start, end_exclusive = SPLITS[label]
    bars = EXPECTED_PERIOD_BARS[label]
    base_trades = output["candidate"]["trades"]
    specs = [
        {
            "trade_id": trade["trade_id"],
            "entry_index": int(trade["entry_bar_index"]),
            "exit_index": int(trade["exit_bar_index"]),
        }
        for trade in base_trades
    ]
    return build_coherent_artifact(
        output,
        label=label,
        start=start,
        end_exclusive=end_exclusive,
        bars_processed=bars,
        trade_specs=specs,
    )
