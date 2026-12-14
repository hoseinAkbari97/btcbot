#!/usr/bin/env python
"""Stage 3AI — independent audit of the Stage 3AH historical result.

This script does not change a strategy, a parameter, a cost assumption or the
engine. It re-runs the exact Stage 3AH harness and then audits the output from
the trade-level ledger instead of trusting the Stage 3AH summary JSON:

* recomputes return, CAGR, volatility, Sharpe, Sortino, drawdown, Calmar and
  exposure from the equity curve and compares them with the engine summary;
* re-derives the accounting identities ``final = initial + sum(net)``,
  ``net = gross - fees - spread - slippage``, the 0.25%/leg fee and the 6 bp/side
  concession from each trade;
* checks next-bar-open fills, one-bar latency, single-position non-overlap,
  rejected signals, risk violations and end-of-data liquidation;
* decomposes costs and expresses gross edge and friction per unit of notional;
* records exit reasons, MFE/MAE, holding time, concentration and streaks;
* re-runs the cost-sensitivity scenarios plus a venue-justified
  Nobitex USDT base-tier taker scenario.

It writes one compact JSON artifact. Nothing is tuned and no DEMO state is read
or written.

Usage
-----
    DATABASE_URL=postgresql+asyncpg://btcbot:btcbot@localhost:15432/btcbot \\
    python backend/scripts/run_stage3ai_audit.py \\
        --out docs/research/stage3ai/stage3ai_audit.json
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import statistics
import sys
from datetime import UTC, datetime
from decimal import Decimal
from itertools import pairwise
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.database import SessionFactory
from app.schemas.market_data import Timeframe
from app.services.backtest.evaluation import (
    COST_SCENARIOS,
    DEFAULT_PERIODS,
    PRODUCTION_STRATEGIES,
    ExecutionAssumptions,
    period_window,
    regime_attribution,
    run_buy_and_hold,
    run_production_strategy,
    slice_period,
    summarize_run,
)
from app.services.backtest.runner import (
    current_git_commit,
    dataset_fingerprint,
    load_experiment_selection,
)

DEFAULT_SOURCE = "40170187-3205-4609-819e-4b02ad467a7c"
DEFAULT_START = datetime(2021, 1, 1, tzinfo=UTC)
DEFAULT_END = datetime(2024, 7, 1, tzinfo=UTC)
MAX_CANDLES = 40_000

#: Beyond the four frozen Stage 3AH scenarios, one venue-justified scenario.
#: Nobitex's base-tier schedule (retrieved 2026-11-14) is 0.10%/0.13% maker/taker
#: on tether markets and 0.25%/0.25% on toman markets. Market orders are taker,
#: so 0.13% is the USDT taker rate. It is added to show the conclusion does not
#: depend on the frozen 0.25%, not to pick a flattering scenario.
EXTRA_COST_SCENARIOS: dict[str, tuple[Decimal, Decimal, Decimal]] = {
    "nobitex_usdt_taker": (Decimal("0.0013"), Decimal("0.0001"), Decimal("0.0005")),
    "nobitex_usdt_taker_no_concession": (
        Decimal("0.0013"),
        Decimal("0"),
        Decimal("0"),
    ),
}


def _jsonable(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_jsonable(v) for v in value]
    return value


def _percentile(values: list[float], p: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    pos = (len(ordered) - 1) * p
    lo = int(pos)
    hi = min(lo + 1, len(ordered) - 1)
    frac = pos - lo
    return ordered[lo] * (1 - frac) + ordered[hi] * frac


def _streaks(values: list[float]) -> tuple[int, int]:
    longest_win = longest_loss = current_win = current_loss = 0
    for value in values:
        if value > 0:
            current_win += 1
            current_loss = 0
            longest_win = max(longest_win, current_win)
        elif value < 0:
            current_loss += 1
            current_win = 0
            longest_loss = max(longest_loss, current_loss)
        else:
            current_win = current_loss = 0
    return longest_win, longest_loss


def recompute_metrics(run: Any) -> dict[str, Any]:
    """Recompute the headline statistics from the equity curve alone."""
    curve = run.equity_curve
    initial = float(run.initial_capital)
    final = float(run.final_equity)
    returns = [
        float(b.equity - a.equity) / float(a.equity)
        for a, b in pairwise(curve)
        if a.equity != 0
    ]
    mean = statistics.fmean(returns)
    stdev = statistics.stdev(returns)
    downside = [r for r in returns if r < 0]
    downside_dev = math.sqrt(sum(r * r for r in downside) / len(downside))
    annualiser = math.sqrt(8760)

    peak = None
    worst = 0.0
    for point in curve:
        equity = float(point.equity)
        peak = equity if peak is None else max(peak, equity)
        if peak > 0:
            worst = min(worst, equity / peak - 1.0)

    span = (run.end - run.start).total_seconds()
    years = span / (365.25 * 24 * 3600)
    cagr = (final / initial) ** (1 / years) - 1 if final > 0 and years > 0 else None
    exposed = sum(1 for point in curve if point.position_side is not None)

    closes: dict[int, float] = {}
    for point in curve:
        closes[point.time.year] = float(point.equity)
    yearly: dict[str, float] = {}
    previous = None
    for year in sorted(closes):
        if previous is not None:
            yearly[str(year)] = closes[year] / previous - 1
        previous = closes[year]

    return {
        "total_return": final / initial - 1,
        "cagr": cagr,
        "annualized_volatility": stdev * annualiser,
        "sharpe": mean / stdev * annualiser if stdev else None,
        "sortino": mean / downside_dev * annualiser if downside_dev else None,
        "max_drawdown": worst,
        "calmar": cagr / abs(worst) if cagr is not None and worst < 0 else None,
        "exposure": exposed / len(curve) if curve else None,
        "bars": len(curve),
        "span_seconds": span,
        "final_equity": final,
        "net_pnl": final - initial,
        "yearly_returns": yearly,
    }


def independence_checks(run: Any, assumptions: ExecutionAssumptions) -> dict[str, Any]:
    """Re-derive every accounting identity and execution guarantee."""
    trades = list(run.trades)
    initial = float(run.initial_capital)
    net = sum(float(t.net_pnl) for t in trades)
    gross = sum(float(t.gross_pnl) for t in trades)
    fees = sum(float(t.fees) for t in trades)
    spread = sum(float(t.spread_cost) for t in trades)
    slippage = sum(float(t.slippage_cost) for t in trades)

    fee_errors: list[str] = []
    concession_errors: list[str] = []
    for trade in trades:
        expected_fee = float(assumptions.fee_rate) * (
            float(trade.entry_price) * float(trade.size)
            + float(trade.exit_price) * float(trade.size)
        )
        if abs(float(trade.fees) - expected_fee) > 1e-9:
            fee_errors.append(f"trade {trade.id}: {float(trade.fees)} != {expected_fee}")
        expected_concession = (
            float(assumptions.spread_rate) + float(assumptions.slippage_rate)
        ) * (
            float(trade.entry_price) * float(trade.size)
            + float(trade.exit_price) * float(trade.size)
        )
        booked = float(trade.spread_cost) + float(trade.slippage_cost)
        # Price-quantum rounding makes the two-sided concession differ by a tick.
        if abs(booked - expected_concession) > 0.05:
            concession_errors.append(
                f"trade {trade.id}: {booked} vs {expected_concession}"
            )

    return {
        "final_equals_initial_plus_net": abs(
            float(run.final_equity) - (initial + net)
        )
        < 1e-9,
        "net_equals_gross_minus_costs": abs(net - (gross - fees - spread - slippage))
        < 1e-9,
        "fee_errors": fee_errors[:5],
        "fee_error_count": len(fee_errors),
        "concession_errors": concession_errors[:5],
        "concession_error_count": len(concession_errors),
        "totals": {
            "initial": initial,
            "final": float(run.final_equity),
            "net_pnl": net,
            "gross_pnl": gross,
            "fees": fees,
            "spread": spread,
            "slippage": slippage,
            "total_costs": fees + spread + slippage,
        },
    }


def execution_checks(
    run: Any, window: list[Any], assumptions: ExecutionAssumptions
) -> dict[str, Any]:
    """Next-bar-open fills, one-bar latency, no overlap, no silent rejections."""
    open_index = {candle.open_time: i for i, candle in enumerate(window)}
    close_index = {candle.close_time: i for i, candle in enumerate(window)}
    entry_price_errors: list[str] = []
    latency_errors: list[str] = []
    latency_checked = 0

    for trade in run.trades:
        entry_index = open_index.get(trade.entry_time)
        if entry_index is not None:
            expected = window[entry_index].open * (
                Decimal(1) + assumptions.spread_rate + assumptions.slippage_rate
            )
            if abs(trade.entry_price - expected) > Decimal("0.01"):
                entry_price_errors.append(
                    f"trade {trade.id}: {trade.entry_price} != {expected}"
                )
        if trade.signal_time is not None:
            signal_index = close_index.get(trade.signal_time)
            if signal_index is not None and entry_index is not None:
                latency_checked += 1
                if entry_index <= signal_index:
                    latency_errors.append(
                        f"trade {trade.id}: entry bar {entry_index} <= signal bar {signal_index}"
                    )

    ordered = sorted(run.trades, key=lambda t: t.entry_time)
    overlaps = sum(
        1 for a, b in pairwise(ordered) if b.entry_time < a.exit_time
    )

    return {
        "trades": len(run.trades),
        "entry_price_errors": entry_price_errors[:5],
        "entry_price_error_count": len(entry_price_errors),
        "latency_checked": latency_checked,
        "latency_errors": latency_errors[:5],
        "latency_error_count": len(latency_errors),
        "overlap_count": overlaps,
        "rejected_signals": len(run.rejected_signals),
        "risk_violations": len(run.risk_violations),
        "liquidated_at_end": sum(
            1 for t in run.trades if t.exit_reason == "end_of_data"
        ),
    }


def cost_decomposition(run: Any) -> dict[str, Any]:
    trades = list(run.trades)
    initial = float(run.initial_capital)
    fees = sum(float(t.fees) for t in trades)
    spread = sum(float(t.spread_cost) for t in trades)
    slippage = sum(float(t.slippage_cost) for t in trades)
    total = fees + spread + slippage
    gross = sum(float(t.gross_pnl) for t in trades)
    net = sum(float(t.net_pnl) for t in trades)
    entry_notional = sum(float(t.entry_price) * float(t.size) for t in trades)
    exit_notional = sum(float(t.exit_price) * float(t.size) for t in trades)
    gross_profit = sum(float(t.net_pnl) for t in trades if t.net_pnl > 0)
    gross_loss = abs(sum(float(t.net_pnl) for t in trades if t.net_pnl < 0))
    years = (run.end - run.start).total_seconds() / (365.25 * 24 * 3600)

    return {
        "trades": len(trades),
        "fees": fees,
        "spread": spread,
        "slippage": slippage,
        "total": total,
        "fees_pct_of_total": fees / total if total else None,
        "spread_pct_of_total": spread / total if total else None,
        "slippage_pct_of_total": slippage / total if total else None,
        "as_pct_of_initial": total / initial if initial else None,
        "per_trade": total / len(trades) if trades else None,
        "entry_notional": entry_notional,
        "turnover_x_initial_one_sided": entry_notional / initial if initial else None,
        "turnover_x_initial_two_sided": (entry_notional + exit_notional) / initial
        if initial
        else None,
        "average_entry_notional": entry_notional / len(trades) if trades else None,
        "gross_per_trade": gross / len(trades) if trades else None,
        "net_per_trade": net / len(trades) if trades else None,
        "gross_edge_bp_of_notional": (gross / entry_notional * 10_000)
        if entry_notional
        else None,
        "friction_bp_of_notional": (total / entry_notional * 10_000)
        if entry_notional
        else None,
        "cost_pct_of_gross_profit": (total / gross_profit) if gross_profit else None,
        "cost_pct_of_gross_loss": (total / gross_loss) if gross_loss else None,
        "cost_drag_pct_initial_per_year": (
            (total / initial) / years if initial and years else None
        ),
    }


def behavior_report(run: Any) -> dict[str, Any]:
    trades = list(run.trades)
    if not trades:
        return {"trades": 0}
    net_pnls = [float(t.net_pnl) for t in trades]
    wins = [p for p in net_pnls if p > 0]
    losses = [p for p in net_pnls if p < 0]
    total_positive = sum(wins)
    ranked = sorted(wins, reverse=True)
    mfe = [float(t.mfe) for t in trades if t.mfe is not None]
    mae = [float(t.mae) for t in trades if t.mae is not None]
    bars = [int(t.bars_held) for t in trades]
    risk_fractions = [
        float(t.risk_fraction) for t in trades if t.risk_fraction is not None
    ]
    capital_fractions = [
        float(t.capital_fraction) for t in trades if t.capital_fraction is not None
    ]

    by_exit: dict[str, dict[str, Any]] = {}
    for trade in trades:
        bucket = by_exit.setdefault(
            trade.exit_reason,
            {"trades": 0, "net_pnl": 0.0, "gross_pnl": 0.0, "wins": 0},
        )
        bucket["trades"] += 1
        bucket["net_pnl"] += float(trade.net_pnl)
        bucket["gross_pnl"] += float(trade.gross_pnl)
        bucket["wins"] += 1 if trade.net_pnl > 0 else 0
    for bucket in by_exit.values():
        bucket["win_rate"] = bucket["wins"] / bucket["trades"]

    longest_win, longest_loss = _streaks(net_pnls)
    return {
        "trades": len(trades),
        "win_count": len(wins),
        "loss_count": len(losses),
        "win_rate": len(wins) / len(trades),
        "avg_risk_fraction": statistics.fmean(risk_fractions)
        if risk_fractions
        else None,
        "max_risk_fraction": max(risk_fractions) if risk_fractions else None,
        "avg_capital_fraction": statistics.fmean(capital_fractions)
        if capital_fractions
        else None,
        "average_bars_held": statistics.fmean(bars),
        "median_bars_held": _percentile(bars, 0.5),
        "p90_bars_held": _percentile(bars, 0.9),
        "max_bars_held": max(bars),
        "mean_mfe_r": statistics.fmean(mfe) if mfe else None,
        "mfe_r_p50": _percentile(mfe, 0.5),
        "mfe_r_p75": _percentile(mfe, 0.75),
        "mfe_r_p90": _percentile(mfe, 0.9),
        "mean_mae_r": statistics.fmean(mae) if mae else None,
        "mae_r_p50": _percentile(mae, 0.5),
        "mae_r_p75": _percentile(mae, 0.75),
        "return_from_top_trade_share": (ranked[0] / total_positive)
        if ranked and total_positive > 0
        else None,
        "return_from_top3_trades_share": (sum(ranked[:3]) / total_positive)
        if len(ranked) >= 3 and total_positive > 0
        else None,
        "longest_winning_streak": longest_win,
        "longest_losing_streak": longest_loss,
        "exit_reasons": by_exit,
    }


def compare_with_engine(
    engine: dict[str, Any], independent: dict[str, Any]
) -> dict[str, Any]:
    keys = (
        "cagr",
        "annualized_volatility",
        "sharpe",
        "sortino",
        "max_drawdown",
        "calmar",
        "exposure",
        "final_equity",
    )
    mismatches = {}
    for key in keys:
        left = engine.get(key)
        right = independent.get(key)
        if left is None or right is None:
            if left != right:
                mismatches[key] = {"engine": left, "independent": right}
            continue
        if abs(float(left) - float(right)) > 1e-9 * max(1.0, abs(float(left))):
            mismatches[key] = {"engine": left, "independent": right}
    return {"matches": not mismatches, "mismatches": mismatches}


async def collect(args: argparse.Namespace) -> dict[str, Any]:
    async with SessionFactory() as session:
        selection = await load_experiment_selection(
            session,
            symbol=args.symbol,
            timeframe=Timeframe.H1,
            start=args.start,
            end=args.end,
            max_candles=args.max_candles,
            source_id=args.source,
            warmup_bars=0,
        )
    candles = selection.as_list()
    assumptions = ExecutionAssumptions()

    result: dict[str, Any] = {
        "stage": "3AI",
        "generated_at": datetime.now(UTC).isoformat(),
        "git_commit": current_git_commit(),
        "source": args.source,
        "symbol": args.symbol,
        "timeframe": "1h",
        "dataset": {
            "rows": len(candles),
            "fingerprint": dataset_fingerprint(candles),
            "first_open": candles[0].open_time,
            "last_open": candles[-1].open_time,
        },
        "assumptions": {
            "initial_capital": assumptions.initial_capital,
            "risk_fraction_requested": assumptions.risk_fraction,
            "stop_fraction": assumptions.stop_fraction,
            "target_fraction": assumptions.target_fraction,
            "max_portfolio_exposure": assumptions.max_portfolio_exposure,
            "fee_rate": assumptions.fee_rate,
            "spread_rate": assumptions.spread_rate,
            "slippage_rate": assumptions.slippage_rate,
            "latency_bars": assumptions.latency_bars,
        },
        "periods": {},
        "cost_decomposition": {},
        "cost_scenarios": {},
    }

    for period in DEFAULT_PERIODS:
        window = period_window(candles, period)
        period_out: dict[str, Any] = {
            "period": {
                "name": period.name,
                "start": period.start,
                "end": period.end,
                "role": period.role,
            },
            "strategies": {},
        }
        for name in PRODUCTION_STRATEGIES:
            run, counters = run_production_strategy(name, window, assumptions)
            engine = summarize_run(
                run, assumptions=assumptions, counters=counters
            )
            engine["regimes"] = _jsonable(regime_attribution(run, window))
            independent = recompute_metrics(run)
            record = {
                "engine": engine,
                "independent": independent,
                "metric_comparison": compare_with_engine(engine, independent),
                "accounting": independence_checks(run, assumptions),
                "execution": execution_checks(run, window, assumptions),
                "behavior": behavior_report(run),
                "cost_decomposition": cost_decomposition(run),
            }
            period_out["strategies"][name] = _jsonable(record)

        benchmark_window = slice_period(candles, period)
        benchmark = run_buy_and_hold(
            benchmark_window,
            assumptions,
            allocation_fraction=Decimal("1"),
        )
        engine = summarize_run(benchmark, assumptions=assumptions)
        engine["regimes"] = _jsonable(regime_attribution(benchmark, benchmark_window))
        independent = recompute_metrics(benchmark)
        period_out["benchmarks"] = {
            "buy_and_hold": _jsonable(
                {
                    "engine": engine,
                    "independent": independent,
                    "metric_comparison": compare_with_engine(engine, independent),
                    "accounting": independence_checks(benchmark, assumptions),
                    "execution": execution_checks(
                        benchmark, benchmark_window, assumptions
                    ),
                    "behavior": behavior_report(benchmark),
                    "cost_decomposition": cost_decomposition(benchmark),
                }
            )
        }
        result["periods"][period.name] = _jsonable(period_out)

    full = next(p for p in DEFAULT_PERIODS if p.name == "full")
    full_window = period_window(candles, full)

    scenarios = {**COST_SCENARIOS, **EXTRA_COST_SCENARIOS}
    for label, (fee, spread, slippage) in scenarios.items():
        scenario = assumptions.with_costs(
            fee_rate=fee, spread_rate=spread, slippage_rate=slippage
        )
        rows: dict[str, Any] = {
            "fee_rate": fee,
            "spread_rate": spread,
            "slippage_rate": slippage,
            "strategies": {},
        }
        for name in PRODUCTION_STRATEGIES:
            run, counters = run_production_strategy(name, full_window, scenario)
            summary = summarize_run(run, assumptions=scenario, counters=counters)
            rows["strategies"][name] = {
                key: summary[key]
                for key in (
                    "net_return",
                    "gross_return",
                    "final_equity",
                    "sharpe",
                    "max_drawdown",
                    "trade_count",
                    "mean_net_r",
                    "mean_net_r_95_ci",
                    "costs",
                )
            }
        benchmark = run_buy_and_hold(
            slice_period(candles, full), scenario, allocation_fraction=Decimal("1")
        )
        summary = summarize_run(benchmark, assumptions=scenario)
        rows["buy_and_hold"] = {
            key: summary[key]
            for key in ("net_return", "gross_return", "final_equity", "sharpe", "max_drawdown")
        }
        result["cost_scenarios"][label] = _jsonable(rows)

    for name in (*PRODUCTION_STRATEGIES, "buy_and_hold"):
        if name == "buy_and_hold":
            run = run_buy_and_hold(
                slice_period(candles, full), assumptions, allocation_fraction=Decimal("1")
            )
        else:
            run, _ = run_production_strategy(name, full_window, assumptions)
        result["cost_decomposition"][name] = _jsonable(cost_decomposition(run))

    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--symbol", default="BTCUSDT")
    parser.add_argument("--source", default=DEFAULT_SOURCE)
    parser.add_argument("--start", type=datetime.fromisoformat, default=DEFAULT_START)
    parser.add_argument("--end", type=datetime.fromisoformat, default=DEFAULT_END)
    parser.add_argument("--max-candles", type=int, default=MAX_CANDLES)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)

    result = asyncio.run(collect(args))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(_jsonable(result), indent=2, sort_keys=True), encoding="utf-8"
    )

    print(f"wrote {args.out}")
    for period in ("development", "validation", "test", "full"):
        rows = result["periods"][period]
        print(f"[{period}]")
        for name in (*PRODUCTION_STRATEGIES, "buy_and_hold"):
            source = rows["strategies"].get(name) or rows["benchmarks"][name]
            engine = source["engine"]
            match = source["metric_comparison"]["matches"]
            print(
                f"  {name:18s} net {engine['net_return']:+.2%}  "
                f"trades {engine['trade_count']:5d}  metrics_match={match}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
