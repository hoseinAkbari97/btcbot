"""Performance, risk, ledger, benchmark, and bootstrap calculations for Stage 3AS.

All money, price, quantity, and P&L calculations use Decimal.  Bootstrap
inference runs on deterministic Python floats derived from those Decimals with
the frozen seed and resample count.
"""

from __future__ import annotations

import math
import random
from collections import defaultdict
from collections.abc import Sequence
from datetime import date, datetime, timedelta
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal
from typing import Any

from app.schemas.market_data import CandleData
from app.services.backtest.stage3aq import CostScenario, RunResult, Trade, atr, sma

from .config import COST_ORDER, EvaluationConfig, validate_config

PRICE_QUANTUM = Decimal("0.000001")
QUANTITY_STEP = Decimal("0.000001")
ZERO = Decimal("0")
ONE = Decimal("1")
H4 = timedelta(hours=4)


def dec(value: object) -> Decimal:
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def q(value: Decimal) -> Decimal:
    return value.quantize(PRICE_QUANTUM, rounding=ROUND_HALF_UP)


def floor_to_step(value: Decimal, step: Decimal = QUANTITY_STEP) -> Decimal:
    return (value / step).to_integral_value(rounding=ROUND_DOWN) * step


def fmt(value: Decimal) -> str:
    return str(q(value))


def _trade_events(
    trades: Sequence[Trade],
) -> tuple[dict[int, list[Trade]], dict[int, list[Trade]]]:
    entries: dict[int, list[Trade]] = defaultdict(list)
    exits: dict[int, list[Trade]] = defaultdict(list)
    for trade in trades:
        entries[trade.entry_bar_index].append(trade)
        exits[trade.exit_bar_index].append(trade)
    return entries, exits


def ledger_integrity(
    result: RunResult,
    candles: Sequence[CandleData],
    costs: CostScenario,
) -> dict[str, Any]:
    """Independently verify fills, fees, components, timestamps, and cash ledger."""
    errors: list[str] = []
    trades = result.trades
    if len(result.equity_curve) != len(candles):
        errors.append("equity curve length differs from candle count")
    if result.bars_processed != len(candles):
        errors.append("bars_processed differs from candle count")
    if result.initial_equity != fmt(dec(result.initial_equity)):
        errors.append("initial equity is not quantized")
    if not result.reconciliation_ok or dec(result.reconciliation_residual) != ZERO:
        errors.append("candidate final reconciliation is not exact")

    previous_exit = -1
    for expected_trade_id, trade in enumerate(trades, start=1):
        tid = trade.trade_id
        try:
            entry_ref = dec(trade.entry_reference_price)
            entry_price = dec(trade.entry_price)
            exit_ref = dec(trade.exit_reference_price)
            exit_price = dec(trade.exit_price)
            quantity = dec(trade.quantity)
            entry_notional = dec(trade.entry_notional)
            entry_fee = dec(trade.entry_fee)
            exit_fee = dec(trade.exit_fee)
            fees = dec(trade.fees)
            spread = dec(trade.spread_cost)
            slippage = dec(trade.slippage_cost)
            impact = dec(trade.impact_cost)
            total_cost = dec(trade.total_cost)
            gross = dec(trade.gross_pnl)
            net = dec(trade.net_pnl)
            realized_r = dec(trade.realized_r)
            stop_trigger = dec(trade.initial_stop_trigger)
            stop_fill = dec(trade.initial_stop_fill)
            target = dec(trade.target_price)
            planned_risk = dec(trade.planned_risk_amount)
            initial_risk = dec(trade.initial_risk_amount)
            effective_risk = dec(trade.effective_risk_at_entry_pct)
        except Exception as exc:  # pragma: no cover - defensive parse check
            errors.append(f"trade {tid}: unparseable Decimal field: {exc}")
            continue

        if trade.signal_bar_index < 0 or trade.signal_bar_index >= len(candles):
            errors.append(f"trade {tid}: signal index out of range")
            continue
        if trade.entry_bar_index < 0 or trade.entry_bar_index >= len(candles):
            errors.append(f"trade {tid}: entry index out of range")
            continue
        if trade.exit_bar_index < 0 or trade.exit_bar_index >= len(candles):
            errors.append(f"trade {tid}: exit index out of range")
            continue
        signal_bar = candles[trade.signal_bar_index]
        entry_bar = candles[trade.entry_bar_index]
        exit_bar = candles[trade.exit_bar_index]
        if trade.entry_bar_index != trade.signal_bar_index + 1:
            errors.append(f"trade {tid}: entry is not exactly one bar after signal")
        if trade.exit_bar_index < trade.entry_bar_index:
            errors.append(f"trade {tid}: exit precedes entry")
        if trade.entry_bar_index <= previous_exit:
            errors.append(f"trade {tid}: overlapping or same-bar re-entry")
        if previous_exit >= 0 and trade.signal_bar_index <= previous_exit:
            errors.append(f"trade {tid}: signal on or before prior exit bar")
        if tid != expected_trade_id:
            errors.append(f"trade {tid}: trade_id is not sequential")
        previous_exit = trade.exit_bar_index

        expected_entry_price = q(entry_ref * (ONE + costs.adverse_rate))
        expected_exit_price = q(exit_ref * (ONE - costs.adverse_rate))
        if entry_price != expected_entry_price:
            errors.append(f"trade {tid}: entry fill does not match adverse buy")
        if exit_price != expected_exit_price:
            errors.append(f"trade {tid}: exit fill does not match adverse sell")
        if entry_price != q(entry_price) or exit_price != q(exit_price):
            errors.append(f"trade {tid}: fill not quantized to 1e-6")
        if quantity != floor_to_step(quantity, QUANTITY_STEP) or quantity <= 0:
            errors.append(f"trade {tid}: invalid quantity step")
        expected_entry_notional = q(quantity * entry_price)
        exit_notional = q(quantity * exit_price)
        if entry_notional != expected_entry_notional:
            errors.append(f"trade {tid}: entry notional mismatch")
        if entry_notional < Decimal("10") - Decimal("0.000001"):
            errors.append(f"trade {tid}: below minimum notional")
        expected_entry_fee = q(entry_notional * costs.fee_rate)
        expected_exit_fee = q(exit_notional * costs.fee_rate)
        if entry_fee != expected_entry_fee:
            errors.append(f"trade {tid}: entry fee mismatch")
        if exit_fee != expected_exit_fee:
            errors.append(f"trade {tid}: exit fee mismatch")
        if fees != q(entry_fee + exit_fee):
            errors.append(f"trade {tid}: fees sum mismatch")
        if min(spread, slippage, impact) < ZERO:
            errors.append(f"trade {tid}: negative cost component")
        if costs.impact_rate == 0 and impact != ZERO:
            errors.append(f"trade {tid}: zero-impact scenario produced impact")
        expected_total_cost = q(fees + spread + slippage + impact)
        if total_cost != expected_total_cost:
            errors.append(f"trade {tid}: total cost component sum mismatch")
        reference_notional = quantity * (entry_ref + exit_ref)
        nominal_spread = reference_notional * costs.half_spread_rate
        nominal_slippage = reference_notional * costs.slippage_rate
        nominal_impact = reference_notional * costs.impact_rate
        component_tolerance = Decimal("0.000005")
        if abs(spread - nominal_spread) > component_tolerance:
            errors.append(f"trade {tid}: spread component differs from frozen rate")
        if abs(slippage - nominal_slippage) > component_tolerance:
            errors.append(f"trade {tid}: slippage component differs from frozen rate")
        if abs(impact - nominal_impact) > component_tolerance:
            errors.append(f"trade {tid}: impact component differs from frozen rate")
        expected_gross = q((exit_ref - entry_ref) * quantity)
        if gross != expected_gross:
            errors.append(f"trade {tid}: gross PnL mismatch")
        expected_net = q((exit_notional - exit_fee) - (entry_notional + entry_fee))
        if net != expected_net:
            errors.append(f"trade {tid}: net PnL cash identity mismatch")
        if net != q(gross - total_cost):
            errors.append(f"trade {tid}: net PnL differs from gross minus cost")
        if planned_risk <= ZERO:
            errors.append(f"trade {tid}: non-positive planned risk")
        else:
            expected_r = q(net / planned_risk)
            if realized_r != expected_r:
                errors.append(f"trade {tid}: realized R mismatch")
        if initial_risk != q(quantity * (entry_price - stop_fill)):
            errors.append(f"trade {tid}: initial risk mismatch")
        signal_equity = planned_risk / Decimal("0.01")
        if effective_risk != q(quantity * (entry_price - stop_fill) / signal_equity):
            errors.append(f"trade {tid}: effective risk mismatch")
        if trade.entry_bar_index != trade.signal_bar_index + 1:
            errors.append(f"trade {tid}: entry latency mismatch")
        if trade.holding_bars != trade.exit_bar_index - trade.entry_bar_index:
            errors.append(f"trade {tid}: holding bars mismatch")
        if target < q(entry_price * Decimal("1.02")):
            errors.append(f"trade {tid}: target below frozen 2% check")
        if stop_trigger <= ZERO:
            errors.append(f"trade {tid}: non-positive stop trigger")
        if stop_fill != q(stop_trigger * (ONE - costs.adverse_rate)):
            errors.append(f"trade {tid}: stop fill mismatch")

        if trade.signal_timestamp != signal_bar.close_time.isoformat():
            errors.append(f"trade {tid}: signal timestamp mismatch")
        if trade.entry_execution_timestamp != entry_bar.open_time.isoformat():
            errors.append(f"trade {tid}: entry timestamp mismatch")
        if trade.exit_reason == "end_of_data_liquidation":
            expected_exit_ts = exit_bar.close_time.isoformat()
            expected_signal_ts: str | None = exit_bar.close_time.isoformat()
        else:
            expected_exit_ts = exit_bar.open_time.isoformat()
            if trade.exit_reason in {"target", "trend_break", "time_exit"}:
                if trade.exit_bar_index <= 0:
                    errors.append(f"trade {tid}: close-based exit has no prior bar")
                    expected_signal_ts = None
                else:
                    expected_signal_ts = candles[trade.exit_bar_index - 1].close_time.isoformat()
            elif trade.exit_reason == "stop_loss":
                expected_signal_ts = None
            else:
                errors.append(f"trade {tid}: unknown exit reason {trade.exit_reason}")
                expected_signal_ts = trade.exit_signal_timestamp
        if trade.exit_execution_timestamp != expected_exit_ts:
            errors.append(f"trade {tid}: exit timestamp mismatch")
        if trade.exit_signal_timestamp != expected_signal_ts:
            errors.append(f"trade {tid}: exit signal timestamp mismatch")

    entries, exits = _trade_events(trades)
    cash = q(dec(result.initial_equity))
    active: Trade | None = None
    for index, bar in enumerate(candles):
        for trade in entries.get(index, []):
            if active is not None:
                errors.append(f"bar {index}: entry while position already open")
            cash -= dec(trade.entry_notional) + dec(trade.entry_fee)
            active = trade
        for trade in exits.get(index, []):
            if active is None or active.trade_id != trade.trade_id:
                errors.append(f"bar {index}: exit does not match active position")
            cash += q(dec(trade.quantity) * dec(trade.exit_price)) - dec(trade.exit_fee)
            active = None
        expected_position_value = ZERO
        if active is not None:
            expected_position_value = q(dec(active.quantity) * bar.close)
        expected_equity = q(cash + expected_position_value)
        if index < len(result.equity_curve):
            row = result.equity_curve[index]
            if dec(row["cash"]) != q(cash):
                errors.append(f"bar {index}: equity-curve cash mismatch")
            if dec(row["position_value"]) != expected_position_value:
                errors.append(f"bar {index}: equity-curve position value mismatch")
            if dec(row["equity"]) != expected_equity:
                errors.append(f"bar {index}: equity-curve equity mismatch")
            expected_ts = bar.close_time.isoformat()
            if row["timestamp"] != expected_ts:
                errors.append(f"bar {index}: equity-curve timestamp mismatch")
    if active is not None:
        errors.append("position remains open after final bar")
    final_cash = q(cash)
    if final_cash != dec(result.final_equity):
        errors.append("final equity differs from replayed cash")
    net_sum = q(sum((dec(trade.net_pnl) for trade in trades), ZERO))
    if net_sum != dec(result.net_pnl_sum):
        errors.append("net_pnl_sum differs from trade ledger")
    if q(dec(result.initial_equity) + net_sum) != dec(result.final_equity):
        errors.append("final equity identity failed")

    return {
        "ok": not errors,
        "trade_count": len(trades),
        "errors": errors,
        "cash_final_replayed": str(final_cash),
        "timestamps_verified": not any("timestamp" in e for e in errors),
        "fills_verified": not any("fill" in e or "price" in e for e in errors),
        "fees_verified": not any("fee" in e or "cost" in e for e in errors),
        "ledger_identities_verified": not errors,
    }


def gap_stop_report(result: RunResult) -> dict[str, Any]:
    gap_trades: list[Trade] = []
    normal_stops: list[Trade] = []
    for trade in result.trades:
        if trade.exit_reason != "stop_loss":
            continue
        if dec(trade.exit_reference_price) < dec(trade.initial_stop_trigger):
            gap_trades.append(trade)
        else:
            normal_stops.append(trade)
    gap_net = q(sum((dec(t.net_pnl) for t in gap_trades), ZERO))
    normal_net = q(sum((dec(t.net_pnl) for t in normal_stops), ZERO))
    excess = q(
        sum(
            (max(ZERO, -dec(t.net_pnl) - dec(t.initial_risk_amount)) for t in gap_trades),
            ZERO,
        )
    )
    gap_r = [dec(t.realized_r) for t in gap_trades]
    return {
        "gap_through_stop_count": len(gap_trades),
        "gap_through_stop_trade_ids": [t.trade_id for t in gap_trades],
        "gap_through_stop_net_pnl": str(gap_net),
        "gap_through_stop_loss_beyond_initial_risk": str(excess),
        "gap_through_stop_mean_realized_r": (
            float(sum(gap_r, ZERO) / Decimal(len(gap_r))) if gap_r else None
        ),
        "gap_through_stop_worst_realized_r": float(min(gap_r)) if gap_r else None,
        "normal_stop_loss_count": len(normal_stops),
        "normal_stop_loss_trade_ids": [t.trade_id for t in normal_stops],
        "normal_stop_loss_net_pnl": str(normal_net),
        "all_stop_loss_count": len(gap_trades) + len(normal_stops),
        "classification_rule": (
            "stop_loss with exit_reference_price < initial_stop_trigger is a "
            "gap-through stop; all other stop_loss exits are normal stops"
        ),
    }


def daily_equity_curve(result: RunResult, candles: Sequence[CandleData]) -> list[dict[str, str]]:
    """Last marked-to-market equity row of each UTC calendar day."""
    by_day: dict[date, dict[str, str]] = {}
    for index, candle in enumerate(candles):
        day = candle.open_time.date()
        row = result.equity_curve[index]
        by_day[day] = {
            "date": day.isoformat(),
            "cash": row["cash"],
            "position_value": row["position_value"],
            "equity": row["equity"],
        }
    return [by_day[key] for key in sorted(by_day)]


def daily_returns(curve: Sequence[dict[str, str]]) -> list[float]:
    equities = [dec(point["equity"]) for point in curve]
    returns: list[float] = []
    for index in range(1, len(equities)):
        previous = equities[index - 1]
        if previous > ZERO:
            returns.append(float((equities[index] - previous) / previous))
    return returns


def max_drawdown(initial_equity: Decimal, result: RunResult) -> float:
    peak = dec(initial_equity)
    worst = ZERO
    for row in result.equity_curve:
        equity = dec(row["equity"])
        if equity > peak:
            peak = equity
        if peak > ZERO:
            worst = max(worst, (peak - equity) / peak)
    return float(worst)


def max_drawdown_from_equity_rows(initial_equity: Decimal, rows: Sequence[dict[str, str]]) -> float:
    peak = dec(initial_equity)
    worst = ZERO
    for row in rows:
        equity = dec(row["equity"])
        if equity > peak:
            peak = equity
        if peak > ZERO:
            worst = max(worst, (peak - equity) / peak)
    return float(worst)


def percentile(sorted_values: Sequence[float], quantile: float) -> float:
    if not sorted_values:
        return math.nan
    index = (len(sorted_values) - 1) * quantile
    lower = math.floor(index)
    upper = math.ceil(index)
    if lower == upper:
        return sorted_values[lower]
    weight = index - lower
    return sorted_values[lower] * (1.0 - weight) + sorted_values[upper] * weight


def stationary_block_bootstrap_ci(
    values: Sequence[float],
    *,
    block_length: int,
    resamples: int,
    seed: int,
) -> dict[str, float | None]:
    """Two-sided 95% percentile CI for a mean via stationary block bootstrap."""
    if not values:
        return {"mean": None, "low": None, "high": None}
    mean = sum(values) / len(values)
    n = len(values)
    if n < 2 or block_length < 1 or resamples < 1:
        return {"mean": mean, "low": None, "high": None}
    effective_block = max(1, min(block_length, n))
    max_length = max(effective_block * 3, 1)
    rng = random.Random(seed)
    means: list[float] = []
    if n <= 32:
        # Preserve the exact compensated-sum result for the small reference
        # fixtures (Python's built-in float sum uses compensated summation).
        for _ in range(resamples):
            sample: list[float] = []
            while len(sample) < n:
                start = rng.randrange(n)
                length = 1
                while length < max_length and rng.random() > 1.0 / effective_block:
                    length += 1
                for offset in range(length):
                    sample.append(values[(start + offset) % n])
                    if len(sample) == n:
                        break
            means.append(sum(sample) / n)
    else:
        # For long deterministic curves, avoid materializing each resample.
        # The RNG call sequence is identical; block sums are accumulated in C.
        values_list = list(values)
        extension = n + max_length
        cyclic = values_list + (values_list * (extension // n + 1))[:extension]
        randrange = rng.randrange
        rand = rng.random
        threshold = 1.0 / effective_block
        for _ in range(resamples):
            remaining = n
            total = 0.0
            while remaining > 0:
                start = randrange(n)
                length = 1
                while length < max_length and rand() > threshold:
                    length += 1
                take = length if length < remaining else remaining
                total += sum(cyclic[start : start + take])
                remaining -= take
            means.append(total / n)
    means.sort()
    return {
        "mean": mean,
        "low": percentile(means, 0.025),
        "high": percentile(means, 0.975),
    }


def cluster_bootstrap_ci(
    values: Sequence[float],
    clusters: Sequence[str],
    *,
    resamples: int,
    seed: int,
) -> dict[str, float | None]:
    """Two-sided 95% percentile CI for a mean with calendar-quarter clusters."""
    if not values or len(values) != len(clusters):
        return {"mean": None, "low": None, "high": None}
    mean = sum(values) / len(values)
    groups: dict[str, list[float]] = defaultdict(list)
    for value, cluster in zip(values, clusters, strict=True):
        groups[cluster].append(value)
    keys = sorted(groups)
    if len(keys) < 2 or resamples < 1:
        return {"mean": mean, "low": None, "high": None}
    rng = random.Random(seed)
    means: list[float] = []
    for _ in range(resamples):
        sample: list[float] = []
        for _ in range(len(keys)):
            sample.extend(groups[keys[rng.randrange(len(keys))]])
        means.append(sum(sample) / len(sample))
    means.sort()
    return {
        "mean": mean,
        "low": percentile(means, 0.025),
        "high": percentile(means, 0.975),
    }


def trade_cluster(trade: Trade) -> str:
    stamp = datetime.fromisoformat(trade.entry_execution_timestamp)
    return f"{stamp.year:04d}-Q{(stamp.month - 1) // 3 + 1}"


def portfolio_bootstraps(returns: Sequence[float], config: EvaluationConfig) -> dict[str, Any]:
    validate_config(config)
    primary = stationary_block_bootstrap_ci(
        returns,
        block_length=config.block_days,
        resamples=config.bootstrap_resamples,
        seed=config.bootstrap_seed,
    )
    sensitivity: dict[str, dict[str, float | None]] = {}
    for days in config.block_sensitivity_days:
        sensitivity[str(days)] = stationary_block_bootstrap_ci(
            returns,
            block_length=days,
            resamples=config.bootstrap_resamples,
            seed=config.bootstrap_seed,
        )
    return {
        "primary_block_days": config.block_days,
        "sensitivity_days": list(config.block_sensitivity_days),
        "primary": primary,
        "by_days": sensitivity,
        "daily_return_count": len(returns),
    }


def trade_statistics(trades: Sequence[Trade], config: EvaluationConfig) -> dict[str, Any]:
    validate_config(config)
    if not trades:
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
    clusters: list[str] = []
    gross_wins: list[tuple[Decimal, int]] = []
    total_gross = ZERO
    total_net = ZERO
    total_fees = ZERO
    total_spread = ZERO
    total_slippage = ZERO
    total_impact = ZERO
    total_cost = ZERO
    total_planned_risk = ZERO
    wins = 0
    quarters: set[str] = set()
    for trade in trades:
        gross = dec(trade.gross_pnl)
        net = dec(trade.net_pnl)
        notional = dec(trade.entry_notional)
        planned = dec(trade.planned_risk_amount)
        total_gross += gross
        total_net += net
        total_fees += dec(trade.fees)
        total_spread += dec(trade.spread_cost)
        total_slippage += dec(trade.slippage_cost)
        total_impact += dec(trade.impact_cost)
        total_cost += dec(trade.total_cost)
        total_planned_risk += planned
        if net > ZERO:
            wins += 1
        if gross > ZERO:
            gross_wins.append((gross, trade.trade_id))
        gross_bp.append(float(gross / notional * Decimal("10000")) if notional > ZERO else math.nan)
        net_r.append(float(net / planned) if planned > ZERO else math.nan)
        cluster = trade_cluster(trade)
        clusters.append(cluster)
        quarters.add(cluster)

    gross_ci = cluster_bootstrap_ci(
        gross_bp,
        clusters,
        resamples=config.bootstrap_resamples,
        seed=config.bootstrap_seed,
    )
    net_ci = cluster_bootstrap_ci(
        net_r,
        clusters,
        resamples=config.bootstrap_resamples,
        seed=config.bootstrap_seed,
    )
    ranked_wins = sorted(gross_wins, key=lambda item: (-item[0], item[1]))
    total_wins = sum((value for value, _ in gross_wins), ZERO)
    top1_share: float | None = None
    top3_share: float | None = None
    ex_top3_share: float | None = None
    if total_wins > ZERO:
        top1_share = float(ranked_wins[0][0] / total_wins)
        top3_total = sum((value for value, _ in ranked_wins[:3]), ZERO)
        top3_share = float(top3_total / total_wins)
        ex_top3_share = float((total_wins - top3_total) / total_wins)
    top3_ids = [trade_id for _, trade_id in ranked_wins[:3]]
    top3_id_set = set(top3_ids)
    ex_top3_net = q(sum((dec(t.net_pnl) for t in trades if t.trade_id not in top3_id_set), ZERO))
    return {
        "trade_count": len(trades),
        "entry_quarter_count": len(quarters),
        "entry_quarters": sorted(quarters),
        "gross_expectancy_bp": gross_ci["mean"],
        "gross_expectancy_ci_low_bp": gross_ci["low"],
        "gross_expectancy_ci_high_bp": gross_ci["high"],
        "net_expectancy_r": net_ci["mean"],
        "net_expectancy_ci_low_r": net_ci["low"],
        "net_expectancy_ci_high_r": net_ci["high"],
        "top1_gross_win_share": top1_share,
        "top3_gross_win_share": top3_share,
        "ex_top3_gross_win_share": ex_top3_share,
        "top1_gross_win_trade_id": ranked_wins[0][1] if ranked_wins else None,
        "top3_gross_win_trade_ids": top3_ids,
        "total_gross_wins": fmt(total_wins),
        "ex_top3_net_pnl": str(ex_top3_net),
        "win_rate": wins / len(trades),
        "total_net_pnl": fmt(total_net),
        "total_gross_pnl_before_costs": fmt(total_gross),
        "total_fees": fmt(total_fees),
        "total_spread_cost": fmt(total_spread),
        "total_slippage_cost": fmt(total_slippage),
        "total_impact_cost": fmt(total_impact),
        "total_cost": fmt(total_cost),
        "planned_risk_sum": fmt(total_planned_risk),
    }


def fold_statistics(
    fold_points: Sequence[tuple[int, Decimal]],
    *,
    total_bars: int,
    config: EvaluationConfig,
) -> dict[str, Any]:
    """Four equal sequential bar folds; trades attributed by exit bar index."""
    validate_config(config)
    count = config.stability_folds
    boundaries = [total_bars * index // count for index in range(count + 1)]
    by_fold = [ZERO for _ in range(count)]

    def fold_for(exit_index: int) -> int:
        for fold in range(count):
            lower = boundaries[fold]
            upper = boundaries[fold + 1]
            if lower <= exit_index < upper:
                return fold
        return count - 1

    for exit_index, net_pnl in fold_points:
        if exit_index < 0 or exit_index >= total_bars:
            raise ValueError(f"trade exit index out of fold bounds: {exit_index}")
        by_fold[fold_for(exit_index)] += net_pnl
    total_net = sum(by_fold, ZERO)
    shares: list[float] | None = None
    max_share: float | None = None
    if total_net > ZERO:
        shares = [float(fold / total_net) for fold in by_fold]
        max_share = max(shares)
    non_negative = sum((1 for fold in by_fold if fold >= ZERO), 0)
    stability_pass = (
        total_net > ZERO
        and non_negative >= config.min_non_negative_folds
        and max_share is not None
        and max_share <= float(config.max_fold_net_pnl_share)
    )
    return {
        "fold_count": count,
        "fold_boundaries": boundaries,
        "fold_net_pnl": [fmt(fold) for fold in by_fold],
        "total_net_pnl": fmt(total_net),
        "fold_net_pnl_shares": shares,
        "non_negative_fold_count": non_negative,
        "max_fold_net_pnl_share": max_share,
        "stability_pass": stability_pass,
    }


def exposure_metrics(result: RunResult) -> dict[str, Decimal]:
    fractions: list[Decimal] = []
    for row in result.equity_curve:
        equity = dec(row["equity"])
        position_value = dec(row["position_value"])
        fractions.append(position_value / equity if equity > ZERO else ZERO)
    average = sum(fractions, ZERO) / Decimal(len(fractions)) if fractions else ZERO
    maximum = max(fractions) if fractions else ZERO
    entry_fractions: list[Decimal] = []
    for trade in result.trades:
        planned = dec(trade.planned_risk_amount)
        if planned > ZERO:
            signal_equity = planned / Decimal("0.01")
            entry_fractions.append(dec(trade.entry_notional) / signal_equity)
    bars_processed = result.bars_processed
    deployed = ZERO
    if bars_processed > 0:
        for trade in result.trades:
            bars = max(1, trade.exit_bar_index - trade.entry_bar_index + 1)
            deployed += dec(trade.entry_notional) * Decimal(bars)
    initial_equity = dec(result.initial_equity)
    if bars_processed > 0 and initial_equity > ZERO:
        capital_utilization = min(ONE, deployed / (initial_equity * Decimal(bars_processed)))
    else:
        capital_utilization = ZERO
    return {
        "average_exposure_fraction": average,
        "max_equity_exposure_fraction": maximum,
        "max_entry_notional_fraction": max(entry_fractions) if entry_fractions else ZERO,
        "bar_weighted_capital_utilization": capital_utilization,
    }


def risk_limits_ok(trades: Sequence[Trade], config: EvaluationConfig) -> bool:
    validate_config(config)
    tolerance = Decimal("0.000001")
    previous_exit = -1
    for trade in trades:
        quantity = dec(trade.quantity)
        if quantity <= ZERO:
            return False
        planned = dec(trade.planned_risk_amount)
        if planned <= ZERO:
            return False
        signal_equity = planned / Decimal("0.01")
        entry_notional = dec(trade.entry_notional)
        entry_fee = dec(trade.entry_fee)
        if entry_notional > signal_equity * Decimal("0.50") + tolerance:
            return False
        # No leverage: the entry notional plus buy fee must fit inside the
        # signal-close cash/equity (flat position means cash == equity).
        if entry_notional + entry_fee > signal_equity + tolerance:
            return False
        if dec(trade.initial_risk_amount) > planned + tolerance:
            return False
        if dec(trade.effective_risk_at_entry_pct) > Decimal("0.01") + tolerance:
            return False
        if trade.entry_bar_index <= previous_exit:
            return False
        previous_exit = trade.exit_bar_index
    return True


def benchmark_buy_and_hold(
    *,
    candles: Sequence[CandleData],
    costs: CostScenario,
    initial_equity: Decimal,
    exposure_fraction: Decimal,
    name: str,
) -> dict[str, Any]:
    if not candles:
        raise ValueError("benchmark requires candles")
    if exposure_fraction < ZERO or exposure_fraction > ONE:
        raise ValueError("exposure_fraction must be within [0, 1]")
    raw_entry = candles[0].open
    entry_fill = q(raw_entry * (ONE + costs.adverse_rate))
    allocated = initial_equity * exposure_fraction
    quantity = floor_to_step(allocated / (entry_fill * (ONE + costs.fee_rate)))
    entry_notional = q(quantity * entry_fill)
    entry_fee = q(entry_notional * costs.fee_rate)
    cash = initial_equity - entry_notional - entry_fee
    raw_exit = candles[-1].close
    exit_fill = q(raw_exit * (ONE - costs.adverse_rate))
    exit_notional = q(quantity * exit_fill)
    exit_fee = q(exit_notional * costs.fee_rate)
    final_equity = q(cash + exit_notional - exit_fee)
    gross = q((raw_exit - raw_entry) * quantity)
    adverse = q((entry_notional - quantity * raw_entry) + (quantity * raw_exit - exit_notional))
    total_cost = q(entry_fee + exit_fee + adverse)
    return {
        "name": name,
        "exposure_fraction": float(exposure_fraction),
        "initial_equity": fmt(initial_equity),
        "final_equity": str(final_equity),
        "gross_pnl_before_costs": str(gross),
        "fees": str(q(entry_fee + exit_fee)),
        "adverse_cost": str(adverse),
        "total_cost": str(total_cost),
        "net_pnl": str(q(final_equity - initial_equity)),
        "total_return": float(final_equity / initial_equity - ONE),
        "entry_fill": str(entry_fill),
        "exit_fill": str(exit_fill),
        "quantity": str(quantity),
        "entry_notional": str(entry_notional),
        "entry_fee": str(entry_fee),
        "exit_notional": str(exit_notional),
        "exit_fee": str(exit_fee),
        "entry_reference_price": str(raw_entry),
        "exit_reference_price": str(raw_exit),
        "start": candles[0].open_time.isoformat(),
        "end": candles[-1].open_time.isoformat(),
    }


def build_benchmarks(
    *,
    candles: Sequence[CandleData],
    costs: CostScenario,
    initial_equity: Decimal,
    candidate_result: RunResult,
) -> dict[str, Any]:
    exposure = exposure_metrics(candidate_result)
    # Align with the prior Stage 3AM frozen operationalization: bar-weighted
    # deployed entry notional / (initial equity * bars processed), capped at 1.
    risk_matched_fraction = exposure["bar_weighted_capital_utilization"]
    matched = benchmark_buy_and_hold(
        candles=candles,
        costs=costs,
        initial_equity=initial_equity,
        exposure_fraction=risk_matched_fraction,
        name="buy_and_hold_risk_matched",
    )
    matched_alias = dict(matched)
    matched_alias["name"] = "buy_and_hold_exposure_matched"
    return {
        "definition": (
            "buy_and_hold_risk_matched (= exposure-matched) uses candidate "
            "bar-weighted deployed entry notional / (initial_equity * bars), "
            "capped at 100%, fully invested from first open to final close"
        ),
        "cash": {
            "name": "cash",
            "exposure_fraction": 0.0,
            "initial_equity": fmt(initial_equity),
            "final_equity": fmt(initial_equity),
            "total_return": 0.0,
            "max_drawdown": 0.0,
            "cost_total": "0.000000",
        },
        "buy_and_hold_full": benchmark_buy_and_hold(
            candles=candles,
            costs=costs,
            initial_equity=initial_equity,
            exposure_fraction=ONE,
            name="buy_and_hold_full",
        ),
        "buy_and_hold_risk_matched": matched,
        "buy_and_hold_exposure_matched": matched_alias,
        "candidate_mean_exposure_fraction": float(exposure["average_exposure_fraction"]),
        "candidate_bar_weighted_capital_utilization": float(risk_matched_fraction),
        "candidate_exposure": {
            "average_exposure_fraction": float(exposure["average_exposure_fraction"]),
            "max_equity_exposure_fraction": float(exposure["max_equity_exposure_fraction"]),
            "max_entry_notional_fraction": float(exposure["max_entry_notional_fraction"]),
            "bar_weighted_capital_utilization": float(risk_matched_fraction),
        },
    }


def scenario_summary(result: RunResult, initial_equity: Decimal) -> dict[str, Any]:
    return {
        "cost_scenario": result.cost_scenario["name"],
        "initial_equity": result.initial_equity,
        "final_equity": result.final_equity,
        "net_return": float(dec(result.final_equity) / initial_equity - ONE),
        "trade_count": len(result.trades),
        "reconciliation_ok": result.reconciliation_ok,
        "reconciliation_residual": result.reconciliation_residual,
    }


def verify_cost_monotonicity(
    scenario_results: dict[str, RunResult], initial_equity: Decimal
) -> dict[str, Any]:
    ret_dec = {
        name: dec(scenario_results[name].final_equity) / initial_equity - ONE for name in COST_ORDER
    }
    returns = {name: float(ret_dec[name]) for name in COST_ORDER}
    optimistic_ge_base = ret_dec["optimistic"] >= ret_dec["base"]
    base_ge_conservative = ret_dec["base"] >= ret_dec["conservative"]
    monotonic = optimistic_ge_base and base_ge_conservative
    return {
        "returns": returns,
        "optimistic_ge_base": optimistic_ge_base,
        "base_ge_conservative": base_ge_conservative,
        "monotonic_non_increasing": monotonic,
    }


def _half_year(stamp: datetime) -> str:
    return f"{stamp.year:04d}-H{1 if stamp.month <= 6 else 2}"


def _trade_summary_row(trades: Sequence[Trade]) -> dict[str, Any]:
    count = len(trades)
    gross = sum((dec(t.gross_pnl) for t in trades), ZERO)
    net = sum((dec(t.net_pnl) for t in trades), ZERO)
    cost = sum((dec(t.total_cost) for t in trades), ZERO)
    planned = sum((dec(t.planned_risk_amount) for t in trades), ZERO)
    notional = sum((dec(t.entry_notional) for t in trades), ZERO)
    wins = sum((1 for t in trades if dec(t.net_pnl) > ZERO), 0)
    gross_bp = float(gross / notional * Decimal("10000")) if notional > ZERO else None
    net_r = float(net / planned) if planned > ZERO else None
    return {
        "trade_count": count,
        "gross_pnl_before_costs": fmt(gross),
        "net_pnl": fmt(net),
        "total_cost": fmt(cost),
        "gross_expectancy_bp": gross_bp,
        "net_expectancy_r": net_r,
        "win_rate": wins / count if count else None,
        "entry_notional_sum": fmt(notional),
        "planned_risk_sum": fmt(planned),
        "win_count": wins,
    }


def regime_analysis(candles: Sequence[CandleData], trades: Sequence[Trade]) -> dict[str, Any]:
    """Descriptive half-year and trend/volatility context report, no gate."""
    half_year_groups: dict[str, list[Trade]] = defaultdict(list)
    trend_groups: dict[str, list[Trade]] = defaultdict(list)
    volatility_groups: dict[str, list[Trade]] = defaultdict(list)
    context_groups: dict[str, list[Trade]] = defaultdict(list)

    trend_definition = (
        "trend context at signal bar t: strong_uptrend if "
        "(SMA200[t] - SMA200[t-30]) / SMA200[t] >= 0.01, else mild_uptrend"
    )
    volatility_definition = (
        "volatility context at signal bar t: high_volatility if "
        "ATR20[t] / close[t] >= 0.01, else lower_volatility"
    )
    for trade in trades:
        entry_stamp = datetime.fromisoformat(trade.entry_execution_timestamp)
        half_year_groups[_half_year(entry_stamp)].append(trade)
        index = trade.signal_bar_index
        current_sma = sma(candles, index)
        lagged_sma = sma(candles, index - 30)
        atr20 = atr(candles, index)
        if current_sma is None or current_sma <= ZERO or lagged_sma is None:
            trend_label = "unavailable"
        else:
            slope = (current_sma - lagged_sma) / current_sma
            trend_label = "strong_uptrend" if slope >= Decimal("0.01") else "mild_uptrend"
        close = candles[index].close
        if atr20 is None or close <= ZERO:
            vol_label = "unavailable"
        else:
            vol_label = (
                "high_volatility" if atr20 / close >= Decimal("0.01") else "lower_volatility"
            )
        trend_groups[trend_label].append(trade)
        volatility_groups[vol_label].append(trade)
        context_groups[f"{trend_label}|{vol_label}"].append(trade)

    def summarize(groups: dict[str, list[Trade]]) -> dict[str, Any]:
        return {
            key: _trade_summary_row(group)
            for key, group in sorted(groups.items(), key=lambda item: item[0])
        }

    return {
        "note": (
            "Descriptive reporting only; no rule changes or gate thresholds "
            "depend on these context labels."
        ),
        "trend_context_definition": trend_definition,
        "volatility_context_definition": volatility_definition,
        "by_calendar_half_year": summarize(half_year_groups),
        "by_trend_context": summarize(trend_groups),
        "by_volatility_context": summarize(volatility_groups),
        "by_combined_context": summarize(context_groups),
    }


def half_year_trade_report(trades: Sequence[Trade]) -> dict[str, Any]:
    """Half-year-only report available from combined trade rows without candles."""
    groups: dict[str, list[Trade]] = defaultdict(list)
    for trade in trades:
        stamp = datetime.fromisoformat(trade.entry_execution_timestamp)
        groups[_half_year(stamp)].append(trade)
    return {
        key: _trade_summary_row(group)
        for key, group in sorted(groups.items(), key=lambda item: item[0])
    }
