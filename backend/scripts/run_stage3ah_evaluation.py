#!/usr/bin/env python
"""Run the Stage 3AH historical evaluation of the three DEMO strategies.

The script is orchestration only: the engine, cost model, risk engine and
production strategies are reused unchanged. It loads one pinned candle source
inside the authorized development interval, audits the data, then evaluates:

* the three production strategies on the in-sample / out-of-sample / untouched
  test splits plus the full authorized interval;
* buy-and-hold and cash benchmarks on exactly the same candles and costs;
* a cost-sensitivity sweep on the full interval;
* rolling six-month walk-forward windows;
* regime attribution and a seeded bootstrap of net R.

It writes a complete machine-readable result set (including daily equity and
drawdown series) to a run directory, and a compact summary that is safe to
commit. Nothing here tunes a parameter: the strategy configuration is the exact
configuration the running DEMO competition bots carry.

Usage
-----
    DATABASE_URL=postgresql+asyncpg://btcbot:btcbot@localhost:15432/btcbot \\
    python backend/scripts/run_stage3ah_evaluation.py \\
        --out backend/data/research/run-stage3ah-20261213
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import math
import platform
import sys
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import text

from app.core.database import SessionFactory
from app.schemas.market_data import Timeframe
from app.services.backtest.data_quality import validate_candles
from app.services.backtest.engine import BacktestRun
from app.services.backtest.evaluation import (
    COST_SCENARIOS,
    DEFAULT_PERIODS,
    DEMO_STRATEGY_PARAMETERS,
    PRODUCTION_STRATEGIES,
    STRATEGY_WARMUP_BARS,
    EvaluationPeriod,
    ExecutionAssumptions,
    cash_summary,
    daily_equity_series,
    period_window,
    regime_attribution,
    rolling_windows,
    run_buy_and_hold,
    run_production_strategy,
    slice_period,
    strategy_snapshot,
    summarize_run,
)
from app.services.backtest.runner import (
    current_git_commit,
    dataset_fingerprint,
    load_experiment_selection,
)
from app.services.data_integrity.policy import (
    DEFAULT_DATA_ACCESS_POLICY,
    enforce_development_interval,
)

DEFAULT_SOURCE = "40170187-3205-4609-819e-4b02ad467a7c"
DEFAULT_START = datetime(2021, 1, 1, tzinfo=UTC)
DEFAULT_END = datetime(2024, 7, 1, tzinfo=UTC)
MAX_CANDLES = 40_000
COMPETITION_BOTS = ("comp_donchian", "comp_ma_trend", "comp_mean_reversion")
HARNESS_SOURCE_FILES = (
    "backend/app/services/backtest/data_quality.py",
    "backend/app/services/backtest/evaluation.py",
    "backend/app/services/backtest/engine.py",
    "backend/app/services/backtest/costs.py",
    "backend/app/services/backtest/risk.py",
    "backend/app/services/backtest/metrics.py",
    "backend/app/services/backtest/baselines.py",
    "backend/app/services/outcome_contract.py",
    "backend/scripts/run_stage3ah_evaluation.py",
)
HARNESS_SOURCE_HASHES = {
    path: hashlib.sha256((Path(__file__).resolve().parents[2] / path).read_bytes()).hexdigest()
    for path in HARNESS_SOURCE_FILES
}


def _jsonable(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [_jsonable(item) for item in value]
    return value


def _assert_no_pre_period_entries(run: BacktestRun, period: EvaluationPeriod) -> None:
    offenders = [t for t in run.trades if t.entry_time < period.start]
    if offenders:
        first = offenders[0]
        raise AssertionError(
            f"{run.strategy_name} opened {len(offenders)} trade(s) before "
            f"{period.start.isoformat()}; first at {first.entry_time.isoformat()}"
        )


async def _read_demo_configs() -> dict[str, Any]:
    """Read the running competition bots' configuration, read-only.

    Operational metadata, not market data: this proves the frozen parameters in
    the harness match the bots the comparison refers to.
    """
    async with SessionFactory() as session:
        rows = await session.execute(
            text(
                "select id, strategy_name, strategy_params, risk_config, "
                "execution_config, initial_capital, timeframe, mode, status "
                "from trading_bot_instances where id = any(:ids) order by id"
            ),
            {"ids": list(COMPETITION_BOTS)},
        )
        configs: dict[str, Any] = {}
        for row in rows.mappings():
            configs[row["id"]] = {
                "strategy_name": row["strategy_name"],
                "strategy_params": json.loads(row["strategy_params"])
                if row["strategy_params"]
                else None,
                "risk_config": json.loads(row["risk_config"])
                if row["risk_config"]
                else None,
                "execution_config": json.loads(row["execution_config"])
                if row["execution_config"]
                else None,
                "initial_capital": str(row["initial_capital"]),
                "timeframe": row["timeframe"],
                "mode": row["mode"],
                "status": row["status"],
            }
    return configs


def _demo_consistency(
    configs: dict[str, Any], assumptions: ExecutionAssumptions
) -> dict[str, Any]:
    """Compare the frozen harness assumptions with the live DEMO configuration."""
    differences: list[str] = []
    observed: dict[str, Any] = {}
    for bot_id in COMPETITION_BOTS:
        if bot_id not in configs:
            differences.append(f"{bot_id}: not present in trading_bot_instances")
    for bot_id, config in configs.items():
        observed[bot_id] = config
        expected_params = DEMO_STRATEGY_PARAMETERS.get(config["strategy_name"])
        if expected_params is None:
            differences.append(f"{bot_id}: strategy {config['strategy_name']} not evaluated")
            continue
        if config["strategy_params"] != expected_params:
            differences.append(
                f"{bot_id}: strategy_params {config['strategy_params']} != {expected_params}"
            )
        risk = config["risk_config"] or {}
        if Decimal(str(risk.get("risk_per_trade", "-1"))) != assumptions.risk_fraction:
            differences.append(
                f"{bot_id}: risk_per_trade {risk.get('risk_per_trade')} != "
                f"{assumptions.risk_fraction}"
            )
        if Decimal(str(risk.get("stop_loss_pct", "-1"))) != assumptions.stop_fraction * 100:
            differences.append(
                f"{bot_id}: stop_loss_pct {risk.get('stop_loss_pct')} != "
                f"{assumptions.stop_fraction * 100}"
            )
        if (
            Decimal(str(risk.get("take_profit_pct", "-1")))
            != assumptions.target_fraction * 100
        ):
            differences.append(
                f"{bot_id}: take_profit_pct {risk.get('take_profit_pct')} != "
                f"{assumptions.target_fraction * 100}"
            )
        execution = config["execution_config"] or {}
        if Decimal(str(execution.get("taker_fee_rate", "-1"))) != assumptions.fee_rate:
            differences.append(
                f"{bot_id}: taker_fee_rate {execution.get('taker_fee_rate')} != "
                f"{assumptions.fee_rate}"
            )
        half_spread = Decimal(str(execution.get("spread_bps", "0"))) / Decimal(20_000)
        if half_spread != assumptions.spread_rate:
            differences.append(
                f"{bot_id}: spread_bps/2 {half_spread} != {assumptions.spread_rate}"
            )
        slippage = Decimal(str(execution.get("slippage_bps", "0"))) / Decimal(10_000)
        if slippage != assumptions.slippage_rate:
            differences.append(
                f"{bot_id}: slippage_bps {slippage} != {assumptions.slippage_rate}"
            )
    return {
        "bots": observed,
        "matches": not differences,
        "differences": differences,
        "known_gaps": [
            "DEMO caps notional at an absolute 250 USDT; the harness caps it as a "
            "fraction of current cash (50% budget -> 25% notional at 1% risk / 2% stop). "
            "The two agree at the 1000 USDT start and diverge after large gains.",
            "DEMO checks bracket exits against the latest traded price; the engine "
            "resolves them against each 1h candle's high/low, so intrabar touches that "
            "never appear in a snapshot can close a trade only in the backtest.",
            "DEMO applies daily-loss, drawdown and consecutive-loss halts; the harness "
            "disables them because they truncate activity rather than measure an edge.",
            "DEMO quantises quantity down to 0.0001 BTC and enforces a 1 USDT minimum "
            "notional; the engine trades fractional size with no minimum.",
            "DEMO positions receive brackets at the average entry price; the engine "
            "derives default brackets from the fill reference price.",
            "DEMO has no historical bid/ask, so both apply a 1 bp half-spread plus "
            "5 bps of slippage as a book-less proxy.",
        ],
    }


async def collect(args: argparse.Namespace) -> dict[str, Any]:
    enforce_development_interval(requested_start=args.start, requested_end=args.end)
    async with SessionFactory() as session:
        source_row = (
            await session.execute(
                text(
                    "select id, name, provider_type, enabled, metadata_json "
                    "from data_sources where id = :id"
                ),
                {"id": args.source},
            )
        ).mappings().first()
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
    if source_row is None:
        raise SystemExit(f"data source {args.source} is not present in PostgreSQL")
    candles = selection.as_list()
    quality = validate_candles(
        candles,
        timeframe=Timeframe.H1,
        symbol=args.symbol,
        expected_start=args.start,
        expected_end=args.end,
        raise_on_error=True,
    )

    assumptions = ExecutionAssumptions()
    snapshots = strategy_snapshot()
    result: dict[str, Any] = {
        "stage": "3AH",
        "generated_at": datetime.now(UTC).isoformat(),
        "git_commit": current_git_commit(),
        "runtime": {
            "python": platform.python_version(),
            "platform": platform.platform(),
        },
        "harness_sources": dict(sorted(HARNESS_SOURCE_HASHES.items())),
        "data_policy": {
            **DEFAULT_DATA_ACCESS_POLICY.as_dict(),
            "enforced": True,
        },
        "data": {
            "symbol": args.symbol,
            "timeframe": "1h",
            "source_id": args.source,
            "source": {
                "name": source_row["name"],
                "provider_type": source_row["provider_type"],
                "enabled": source_row["enabled"],
                "metadata": json.loads(source_row["metadata_json"])
                if isinstance(source_row["metadata_json"], str)
                else source_row["metadata_json"],
            },
            "requested_start": args.start.isoformat(),
            "requested_end": args.end.isoformat(),
            "candles": len(candles),
            "first_open": candles[0].open_time.isoformat(),
            "last_open": candles[-1].open_time.isoformat(),
            "fingerprint": dataset_fingerprint(candles),
            "selection_fingerprint": selection.identity.fingerprint,
            "quality": quality.as_dict(),
        },
        "assumptions": assumptions.snapshots(),
        "statistics": {
            "bootstrap_resamples": 2000,
            "bootstrap_seed": 20240101,
            "confidence": 0.95,
            "sharpe": (
                "per-bar equity returns, risk-free rate 0, annualised by sqrt(8760) "
                "for 1h bars when the sample spans at least 30 days; unannualised "
                "otherwise"
            ),
            "sortino": (
                "same per-bar returns and annualisation as Sharpe; downside "
                "deviation is the root-mean-square of negative per-bar returns"
            ),
            "drawdown": (
                "running-peak equity drawdown at each 1h bar close, reported as "
                "the worst fraction"
            ),
            "exposure": "share of 1h bars whose close was marked with an open position",
        },
        "strategies": snapshots,
        "warmup_bars": STRATEGY_WARMUP_BARS,
        "periods": {},
        "cost_sensitivity": {},
        "walk_forward": {},
        "demo_consistency": await _read_demo_configs(),
    }
    result["demo_consistency"] = _demo_consistency(
        result["demo_consistency"], assumptions
    )

    for period in DEFAULT_PERIODS:
        window = period_window(candles, period)
        entry: dict[str, Any] = {"period": period.as_dict(), "strategies": {}}
        for name in PRODUCTION_STRATEGIES:
            run, counters = run_production_strategy(name, window, assumptions)
            _assert_no_pre_period_entries(run, period)
            summary = summarize_run(run, assumptions=assumptions, counters=counters)
            if period.name == "full":
                summary["equity_curve"] = daily_equity_series(run)
                summary["regimes"] = regime_attribution(run, window)
            entry["strategies"][name] = summary
        benchmark = run_buy_and_hold(
            slice_period(candles, period), assumptions, allocation_fraction=Decimal("1")
        )
        _assert_no_pre_period_entries(benchmark, period)
        entry["benchmarks"] = {
            "buy_and_hold": summarize_run(benchmark, assumptions=assumptions),
            "cash": cash_summary(assumptions),
        }
        if period.name == "full":
            entry["benchmarks"]["buy_and_hold"]["equity_curve"] = daily_equity_series(
                benchmark
            )
        result["periods"][period.name] = entry

    full_period = next(p for p in DEFAULT_PERIODS if p.name == "full")
    full_window = period_window(candles, full_period)

    for scenario, (fee, spread, slippage) in COST_SCENARIOS.items():
        scenario_assumptions = assumptions.with_costs(
            fee_rate=fee, spread_rate=spread, slippage_rate=slippage
        )
        scenario_result: dict[str, Any] = {
            "fee_rate": str(fee),
            "spread_rate": str(spread),
            "slippage_rate": str(slippage),
            "strategies": {},
        }
        for name in PRODUCTION_STRATEGIES:
            run, counters = run_production_strategy(
                name, full_window, scenario_assumptions
            )
            scenario_result["strategies"][name] = summarize_run(
                run, assumptions=scenario_assumptions, counters=counters
            )
        benchmark = run_buy_and_hold(
            slice_period(candles, full_period),
            scenario_assumptions,
            allocation_fraction=Decimal("1"),
        )
        scenario_result["benchmarks"] = {
            "buy_and_hold": summarize_run(benchmark, assumptions=scenario_assumptions)
        }
        result["cost_sensitivity"][scenario] = scenario_result

    for label, start, end in rolling_windows(full_period.start, full_period.end):
        period = EvaluationPeriod(label, start, end, "walk-forward")
        window = period_window(candles, period)
        window_result: dict[str, Any] = {}
        for name in PRODUCTION_STRATEGIES:
            run, counters = run_production_strategy(name, window, assumptions)
            _assert_no_pre_period_entries(run, period)
            summary = summarize_run(run, assumptions=assumptions, counters=counters)
            window_result[name] = {
                key: summary[key]
                for key in (
                    "net_return",
                    "gross_return",
                    "max_drawdown",
                    "trade_count",
                    "profit_factor",
                    "expectancy_per_trade",
                    "win_rate",
                )
            }
        benchmark = run_buy_and_hold(
            slice_period(candles, period),
            assumptions,
            allocation_fraction=Decimal("1"),
        )
        _assert_no_pre_period_entries(benchmark, period)
        window_result["buy_and_hold"] = {
            key: summarize_run(benchmark, assumptions=assumptions)[key]
            for key in ("net_return", "gross_return", "max_drawdown", "trade_count")
        }
        result["walk_forward"][label] = {
            "start": start.isoformat(),
            "end": end.isoformat(),
            "results": window_result,
        }

    result["summary"] = _headline(result)
    return result


def _headline(result: dict[str, Any]) -> dict[str, Any]:
    """The few facts a reader should see before any table."""
    headlines: dict[str, Any] = {}
    for period in ("development", "validation", "test", "full"):
        entry = result["periods"][period]
        headline = {}
        for name in PRODUCTION_STRATEGIES:
            summary = entry["strategies"][name]
            headline[name] = {
                "net_return": summary["net_return"],
                "gross_return": summary["gross_return"],
                "trades": summary["trade_count"],
                "profit_factor": summary["profit_factor"],
                "mean_net_r": summary["mean_net_r"],
                "mean_net_r_95_ci": summary["mean_net_r_95_ci"],
            }
        benchmark = entry["benchmarks"]["buy_and_hold"]
        headline["buy_and_hold"] = {
            "net_return": benchmark["net_return"],
            "gross_return": benchmark["gross_return"],
            "trades": benchmark["trade_count"],
        }
        headlines[period] = headline
    return headlines


# ---------------------------------------------------------------------------
# SVG rendering (no plotting dependency)
# ---------------------------------------------------------------------------


def render_svg(result: dict[str, Any], path: Path) -> None:
    full = result["periods"]["full"]
    series: dict[str, dict[str, float]] = {}
    for name in PRODUCTION_STRATEGIES:
        curve = full["strategies"][name]["equity_curve"]
        series[name] = dict(zip(curve["time"], curve["equity"], strict=False))
    curve = full["benchmarks"]["buy_and_hold"]["equity_curve"]
    series["buy_and_hold"] = dict(zip(curve["time"], curve["equity"], strict=False))
    series["cash"] = {key: 1000.0 for key in series["buy_and_hold"]}

    dates = sorted(set().union(*(values.keys() for values in series.values())))
    width, height = 1100, 700
    left, right, top, equity_bottom, drawdown_top, bottom = 80, 30, 40, 400, 460, 650
    colors = {
        "donchian_breakout": "#1f77b4",
        "ma_trend": "#d62728",
        "mean_reversion": "#2ca02c",
        "buy_and_hold": "#111111",
        "cash": "#999999",
    }
    label = {
        "donchian_breakout": "Donchian breakout",
        "ma_trend": "MA trend",
        "mean_reversion": "Mean reversion",
        "buy_and_hold": "Buy & hold (100%)",
        "cash": "Cash",
    }

    def x(index: int) -> float:
        if len(dates) <= 1:
            return left
        return left + (width - left - right) * index / (len(dates) - 1)

    def y_equity(value: float) -> float:
        log = math.log10(max(value, 1e-9))
        low, high = math.log10(100.0), math.log10(6000.0)
        fraction = (log - low) / (high - low)
        return equity_bottom - fraction * (equity_bottom - top)

    def y_drawdown(value: float) -> float:
        return drawdown_top - value * (bottom - drawdown_top - 20)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'font-family="Helvetica, Arial, sans-serif" font-size="12">',
        f'<rect width="{width}" height="{height}" fill="white"/>',
        '<text x="80" y="22" font-size="16" font-weight="bold">'
        "Stage 3AH — full authorized interval (2021-01-01 to 2024-07-01), "
        "baseline costs</text>",
        '<text x="80" y="38" font-size="11" fill="#555">'
        "Top: equity, log scale. Bottom: drawdown from running peak.</text>",
    ]

    # Grid + axes
    for grid_value in (100, 200, 500, 1000, 2000, 5000):
        yy = y_equity(grid_value)
        parts.append(
            f'<line x1="{left}" y1="{yy:.1f}" x2="{width-right}" y2="{yy:.1f}" '
            'stroke="#e5e5e5" stroke-width="1"/>'
        )
        parts.append(
            f'<text x="{left-8}" y="{yy+4:.1f}" text-anchor="end" fill="#666">{grid_value}</text>'
        )
    for fraction in (0.0, -0.25, -0.50, -0.75, -1.0):
        yy = y_drawdown(fraction)
        parts.append(
            f'<line x1="{left}" y1="{yy:.1f}" x2="{width-right}" y2="{yy:.1f}" '
            'stroke="#eeeeee" stroke-width="1"/>'
        )
        parts.append(
            f'<text x="{left-8}" y="{yy+4:.1f}" text-anchor="end" fill="#666">'
            f"{fraction * 100:.0f}%</text>"
        )

    # Year labels
    seen_years: set[str] = set()
    for index, date in enumerate(dates):
        year = date[:4]
        if year in seen_years:
            continue
        seen_years.add(year)
        parts.append(
            f'<text x="{x(index):.1f}" y="{bottom+20}" text-anchor="middle" '
            f'fill="#666">{year}</text>'
        )

    # Drawdown series first (behind), then equity.
    for name, values in series.items():
        points = []
        peak = 0.0
        for index, date in enumerate(dates):
            value = values.get(date)
            if value is None:
                continue
            peak = max(peak, value)
            drawdown = value / peak - 1.0 if peak > 0 else 0.0
            points.append(f"{x(index):.1f},{y_drawdown(drawdown):.1f}")
        parts.append(
            f'<polyline fill="none" stroke="{colors[name]}" stroke-width="1.2" '
            f'opacity="0.55" points="{" ".join(points)}"/>'
        )
    for name, values in series.items():
        points = [
            f"{x(index):.1f},{y_equity(values[date]):.1f}"
            for index, date in enumerate(dates)
            if date in values
        ]
        parts.append(
            f'<polyline fill="none" stroke="{colors[name]}" stroke-width="2" '
            f'points="{" ".join(points)}">'
            f"<title>{label[name]}</title></polyline>"
        )

    # Legend
    for index, name in enumerate(series):
        lx = left + index * 190
        parts.append(
            f'<line x1="{lx}" y1="{height-18}" x2="{lx+24}" y2="{height-18}" '
            f'stroke="{colors[name]}" stroke-width="3"/>'
        )
        parts.append(
            f'<text x="{lx+30}" y="{height-14}" fill="#333">{label[name]}</text>'
        )

    parts.append("</svg>")
    path.write_text("\n".join(parts), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--symbol", default="BTCUSDT")
    parser.add_argument("--source", default=DEFAULT_SOURCE)
    parser.add_argument("--start", type=_parse_date, default=DEFAULT_START)
    parser.add_argument("--end", type=_parse_date, default=DEFAULT_END)
    parser.add_argument("--max-candles", type=int, default=MAX_CANDLES)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--commit-json",
        type=Path,
        default=None,
        help="write the compact (no series) summary here as well",
    )
    parser.add_argument(
        "--svg",
        type=Path,
        default=None,
        help="write the equity/drawdown chart here",
    )
    args = parser.parse_args(argv)

    result = asyncio.run(collect(args))
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "stage3ah_results.json").write_text(
        json.dumps(_jsonable(result), indent=2, sort_keys=True), encoding="utf-8"
    )

    if args.commit_json is not None:
        compact = _compact_result(result)
        args.commit_json.parent.mkdir(parents=True, exist_ok=True)
        args.commit_json.write_text(
            json.dumps(_jsonable(compact), indent=2, sort_keys=True),
            encoding="utf-8",
        )
    if args.svg is not None:
        args.svg.parent.mkdir(parents=True, exist_ok=True)
        render_svg(result, args.svg)

    headline = result["summary"]
    for period in ("development", "validation", "test", "full"):
        rows = headline[period]
        print(f"[{period}]")
        for name in (*PRODUCTION_STRATEGIES, "buy_and_hold"):
            row = rows[name]
            print(
                f"  {name:18s} net {row['net_return']:+.2%}  "
                f"gross {row['gross_return']:+.2%}  trades {row['trades']}"
            )
    return 0


def _compact_result(result: dict[str, Any]) -> dict[str, Any]:
    """The committed copy: no per-bar series, everything else intact."""
    compact: dict[str, Any] = json.loads(json.dumps(_jsonable(result)))
    for period in compact["periods"].values():
        for summary in period["strategies"].values():
            summary.pop("equity_curve", None)
        period["benchmarks"]["buy_and_hold"].pop("equity_curve", None)
    for scenario in compact["cost_sensitivity"].values():
        for summary in scenario["strategies"].values():
            summary.pop("equity_curve", None)
    return compact


def _parse_date(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%d").replace(tzinfo=UTC)


if __name__ == "__main__":
    raise SystemExit(main())
