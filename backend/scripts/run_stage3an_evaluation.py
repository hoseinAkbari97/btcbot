#!/usr/bin/env python
"""Stage 3AN — authorized development/validation evaluation runner.

Executes the frozen Stage 3AL candidate through the frozen Stage 3AM harness on
the two authorized periods only:

* development: 2021-01-01T00:00:00Z .. 2023-01-01T00:00:00Z
* validation : 2023-01-01T00:00:00Z .. 2024-01-01T00:00:00Z

Quarantine (2024-01-01..2024-07-01) and the untouched test period
(2024-07-01..2026-09-01) are never loaded or evaluated. The harness itself
rejects them before data load; this script never names or constructs those
ranges either.

Nothing is tuned. Costs, gates, statistics, seeds and candidate parameters are
those of the frozen Stage 3AJ v1.0.0/v1.0.1 spec and Stage 3AM harness config.

Usage:
    python backend/scripts/run_stage3an_evaluation.py \
        --out-dir docs/research/stage3an
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import platform
import statistics
import subprocess
import sys
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

SCRIPT_REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SCRIPT_REPO_ROOT / "backend"))

from app.services.backtest.costs import BacktestCosts  # noqa: E402
from app.services.backtest.stage3al import harness as H  # noqa: E402
from app.services.backtest.stage3al.btcusdt_4h_donchian_55_20 import (  # noqa: E402
    file_sha256,
)

FROZEN_EXPECTED = {
    "candidate_module": "b9d67969aeaf845d4d474a48cdf2702367e1f7bd229e21edd700a38e307109e6",
    "harness_module": "237a329718837c275ddc307db4c37c13131f097cb9dd604d6eecde66d98f1276",
    "harness_test": "69fa0f32de90a18d08f0422da876f3c56354984591c14ed160ad9438c2a849b7",
    "harness_config": "db1fab74f8db0fa2ebc626bd61a4ee50771ab57f5e875535cf4eef61402b410c",
    "spec_v100": "258a569d88411b5931931d046172cd548862b4887fc91cb3f2222fbef8c4c6cc",
    "amendment_v101": "0d345f1c6f57fda96f0270f81461565b0d8705f2751987fa7e2f4eddc056fced",
    "dataset": "35455c60128b536cfb44bdad0228655659aee0a916deda4f0a3eb30ccc24d0aa",
}

HASH_FILES = {
    "candidate_module": "backend/app/services/backtest/stage3al/btcusdt_4h_donchian_55_20.py",
    "harness_module": "backend/app/services/backtest/stage3al/harness.py",
    "harness_test": "backend/tests/test_stage3am_harness_audit.py",
    "harness_config": "docs/research/stage3al/stage3am_harness_config.json",
    "spec_v100": "docs/research/stage3aj/stage3aj_preregistration.json",
    "amendment_v101": "docs/research/stage3aj/stage3aj_preregistration_v1_0_1_amendment.json",
    "dataset": "backend/data/datasets/BTCUSDT-4h-20210101-20260901.json",
}


def _git(*args: str) -> str:
    return subprocess.check_output(
        ["git", *args], cwd=SCRIPT_REPO_ROOT, text=True
    ).strip()


def preflight() -> dict[str, Any]:
    branch = _git("rev-parse", "--abbrev-ref", "HEAD")
    head = _git("rev-parse", "HEAD")
    status = _git("status", "--porcelain")
    remote = _git("remote", "get-url", "origin")
    try:
        origin_main = _git("rev-parse", "origin/main")
    except subprocess.CalledProcessError:
        origin_main = None
    hashes = {name: file_sha256(SCRIPT_REPO_ROOT / rel) for name, rel in HASH_FILES.items()}
    matches = {name: hashes[name] == FROZEN_EXPECTED[name] for name in FROZEN_EXPECTED}
    if not all(matches.values()):
        raise SystemExit(f"frozen source hash mismatch: {matches}")

    # Verify the documented frozen commits exist and match expectations.
    harness_commits = {
        short: _git("rev-parse", short) for short in ("56dcc3d", "b832c1a")
    }
    candidate_commits = {
        short: _git("rev-parse", short) for short in ("6df5c79", "8e78904")
    }
    return {
        "branch": branch,
        "head": head,
        "head_short": head[:7],
        "origin": remote,
        "origin_main": origin_main,
        "working_tree_clean": status == "",
        "status_porcelain": status,
        "frozen_commits": {
            "harness_56dcc3d": harness_commits["56dcc3d"],
            "harness_b832c1a": harness_commits["b832c1a"],
            "candidate_6df5c79": candidate_commits["6df5c79"],
            "candidate_8e78904": candidate_commits["8e78904"],
        },
        "source_hashes": hashes,
        "frozen_expected": FROZEN_EXPECTED,
        "hashes_match": all(matches.values()),
    }


def _q(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.000001"))


def _fmt(value: Decimal) -> str:
    return format(_q(value), "f")


def _dec(value: object) -> Decimal:
    return Decimal(str(value))


def _split_adverse(
    total_adverse: Decimal, *, fee_bp: int, half_spread_bp: int, slippage_bp: int, impact_bp: int
) -> dict[str, Decimal]:
    """Split the combined adverse price concession by configured bp shares.

    The frozen cost primitive applies spread+slippage+impact as one combined
    adverse rate per side; each component's exact share is proportional to its
    configured basis points. Total adverse is the exact harness-reconstructed
    value, so sum(components) == total_adverse (to 6-dp rounding).
    """
    adverse_bp = half_spread_bp + slippage_bp + impact_bp
    if adverse_bp <= 0:
        return {"spread": Decimal("0"), "slippage": Decimal("0"), "impact": Decimal("0")}
    return {
        "spread": total_adverse * Decimal(half_spread_bp) / Decimal(adverse_bp),
        "slippage": total_adverse * Decimal(slippage_bp) / Decimal(adverse_bp),
        "impact": total_adverse * Decimal(impact_bp) / Decimal(adverse_bp),
    }


def _daily_returns(curve: list[dict[str, Any]]) -> list[float]:
    values = [_dec(p["equity"]) for p in curve]
    return [
        float((values[i] - values[i - 1]) / values[i - 1])
        for i in range(1, len(values))
        if values[i - 1] > 0
    ]


def _drawdown_series(curve: list[dict[str, Any]]) -> list[dict[str, Any]]:
    peak = _dec(curve[0]["equity"])
    out: list[dict[str, Any]] = []
    for p in curve:
        eq = _dec(p["equity"])
        if eq > peak:
            peak = eq
        dd = float((peak - eq) / peak) if peak > 0 else 0.0
        out.append({"date": p["date"], "equity": p["equity"], "drawdown": dd})
    return out


def _regimes(trades: list[Any], candles: list[Any]) -> dict[str, dict[str, Any]]:
    """Half-year regime attribution by entry time."""
    by_period: dict[str, list[Any]] = {}
    for trade in trades:
        ts = datetime.fromisoformat(trade.entry_time)
        key = f"{ts.year}H{1 if ts.month <= 6 else 2}"
        by_period.setdefault(key, []).append(trade)
    out: dict[str, dict[str, Any]] = {}
    for key in sorted(by_period):
        group = by_period[key]
        net = sum((_dec(t.net_pnl) for t in group), Decimal("0"))
        gross = sum((_dec(t.gross_pnl) for t in group), Decimal("0"))
        out[key] = {
            "trades": len(group),
            "net_pnl": _fmt(net),
            "gross_pnl_field": _fmt(gross),
        }
    return out


def _max_losing_streak(trades: list[Any]) -> int:
    streak = 0
    worst = 0
    for t in trades:
        if _dec(t.net_pnl) < 0:
            streak += 1
            worst = max(worst, streak)
        else:
            streak = 0
    return worst


def scenario_detail(
    *,
    period: str,
    scenario: str,
    candles: list[Any],
    cfg: H.HarnessConfig,
) -> dict[str, Any]:
    costs = H.costs_from_scenario(scenario)
    out = H.evaluate_candles(
        candles,
        config=cfg,
        cost_scenario=scenario,
        period_label=period,
    )
    # Re-run candidate directly to recover the trade ledger for this scenario.
    result = H._run_candidate(candles, costs=costs, config=cfg)
    curve = H.build_equity_curve(result, candles)
    daily = H.daily_equity_curve(curve)
    dd_series = _drawdown_series(daily)
    returns = _daily_returns(daily)

    spec = H.COST_SCENARIOS[scenario]
    fee_bp = spec["fee_bp"]
    half_spread_bp = spec["half_spread_bp"]
    slippage_bp = spec["slippage_bp"]
    impact_bp = spec["impact_bp"]

    initial = _dec(cfg.initial_equity)
    final = _dec(result.final_equity)
    bars = len(candles)
    bars_per_year = 6 * 365

    trades = list(result.trades)
    ledger: list[dict[str, Any]] = []
    total_gross = Decimal("0")
    total_fees = Decimal("0")
    total_adverse = Decimal("0")
    total_spread = Decimal("0")
    total_slippage = Decimal("0")
    total_impact = Decimal("0")
    total_net = Decimal("0")
    gross_bps: list[float] = []
    net_rs: list[float] = []
    wins = losses = 0
    holding_bars: list[int] = []
    with_costs: list[tuple[Any, tuple[Decimal, Decimal, Decimal]]] = []
    for trade in trades:
        gross, fees, adverse = H.trade_cost_decomposition(trade, candles, costs)
        parts = _split_adverse(
            adverse,
            fee_bp=fee_bp,
            half_spread_bp=half_spread_bp,
            slippage_bp=slippage_bp,
            impact_bp=impact_bp,
            )
        net = _dec(trade.net_pnl)
        notional = _dec(trade.notional)
        planned_risk = _dec(trade.planned_risk_amount)
        gbp = float(gross / notional * Decimal("10000")) if notional else math.nan
        nr = float(net / planned_risk) if planned_risk > 0 else 0.0
        gross_bps.append(gbp)
        net_rs.append(nr)
        total_gross += gross
        total_fees += fees
        total_adverse += adverse
        total_spread += parts["spread"]
        total_slippage += parts["slippage"]
        total_impact += parts["impact"]
        total_net += net
        if net > 0:
            wins += 1
        elif net < 0:
            losses += 1
        holding_bars.append(trade.exit_bar_index - trade.entry_bar_index)
        with_costs.append((trade, (gross, fees, adverse)))
        ledger.append(
            {
                "entry_time": trade.entry_time,
                "exit_time": trade.exit_time,
                "entry_bar_index": trade.entry_bar_index,
                "exit_bar_index": trade.exit_bar_index,
                "signal_bar_index": trade.signal_bar_index,
                "entry_fill": trade.entry_fill,
                "exit_fill": trade.exit_fill,
                "exit_reason": trade.exit_reason,
                "size": trade.size,
                "notional": trade.notional,
                "planned_risk_amount": trade.planned_risk_amount,
                "effective_risk_at_entry_pct": trade.effective_risk_at_entry_pct,
                "effective_risk_after_costs_estimate": trade.effective_risk_after_costs_estimate,
                "stop_price": trade.stop_price,
                "stop_distance_price": trade.stop_distance_price,
                "cap_binding": trade.cap_binding,
                "gross_before_costs": _fmt(gross),
                "entry_fee": trade.entry_fee,
                "exit_fee": trade.exit_fee,
                "fees": _fmt(fees),
                "adverse_price_concession": _fmt(adverse),
                "spread_share": _fmt(parts["spread"]),
                "slippage_share": _fmt(parts["slippage"]),
                "impact_share": _fmt(parts["impact"]),
                "total_cost": _fmt(fees + adverse),
                "gross_pnl_frozen_field": trade.gross_pnl,
                "net_pnl": trade.net_pnl,
                "gross_bp": gbp,
                "net_r": nr,
                "holding_bars": trade.exit_bar_index - trade.entry_bar_index,
            }
        )

    # Metrics: performance.
    net_return = float(final / initial - Decimal("1"))
    gross_return = float(total_gross / initial)
    start_dt = datetime.fromisoformat(out["period"]["start"])
    end_dt = datetime.fromisoformat(out["period"]["end_exclusive"])
    years = (end_dt - start_dt).total_seconds() / (365.25 * 86400)
    if final > 0 and years > 0:
        cagr = float((final / initial) ** (Decimal(1) / Decimal(str(years))) - 1)
    else:
        cagr = None
    mean_ret = statistics.fmean(returns) if returns else None
    sd_ret = statistics.pstdev(returns) if len(returns) > 1 else None
    sharpe = mean_ret / sd_ret * math.sqrt(365) if mean_ret is not None and sd_ret else None
    if returns:
        downside = math.sqrt(sum(r * r for r in returns if r < 0) / len(returns))
        sortino = mean_ret / downside * math.sqrt(365) if downside > 0 else None
    else:
        sortino = None
    mdd = out["candidate"]["max_drawdown"]
    calmar = cagr / mdd if cagr is not None and mdd else None

    # Exposure from equity curve / bars.
    # Bar-weighted deployed notional / initial equity, matching harness utilization.
    utilization = float(H.candidate_capital_utilization(result))
    max_exposure = max(
        (float(_dec(t.notional) / initial) for t in trades), default=0.0
    )
    avg_holding_bars = statistics.fmean(holding_bars) if holding_bars else None
    # Annualized turnover: sum of round-trip traded notional (entry notional)
    # divided by initial equity, per year. (One-sided notional per round trip.)
    round_trip_notional = sum((_dec(t.notional) for t in trades), Decimal("0"))
    annualized_turnover = float(round_trip_notional / initial / Decimal(str(years))) if years else None

    stats = out["statistics"]["trade"]
    folds = out["statistics"]["folds"]
    bench = out["benchmarks"]
    gate = out["gate"]

    cost_pct_gross = (
        float((total_fees + total_adverse) / total_gross * Decimal("100"))
        if total_gross > 0
        else None
    )

    residual = initial + total_net - final
    # Frozen candidate quantizes each trade leg to 6 decimals; cumulative
    # per-trade rounding can legitimately accumulate to <= n * 1e-6 USDT.
    tolerance = max(Decimal("0.000001"), len(trades) * Decimal("0.000001"))
    reconciliation = {
        "final_equity_equals_initial_plus_net": abs(residual) <= tolerance,
        "final_equity_residual": _fmt(residual),
        "reconciliation_tolerance": _fmt(tolerance),
        "gross_minus_cost_equals_net": (
            abs(total_gross - (total_fees + total_adverse) - total_net)
            <= Decimal("0.000001")
        ),
        "cost_components_sum_to_total_adverse": (
            abs(total_spread + total_slippage + total_impact - total_adverse)
            <= Decimal("0.000003")
        ),
        "initial_equity": _fmt(initial),
        "final_equity": _fmt(final),
        "net_pnl_sum": _fmt(total_net),
        "gross_pnl_before_costs": _fmt(total_gross),
        "modeled_total_cost": _fmt(total_fees + total_adverse),
    }

    # Largest winning trades by gross and net.
    gross_sorted = sorted(
        (w for w in with_costs if w[1][0] > 0), key=lambda w: w[1][0], reverse=True
    )
    net_sorted = sorted(trades, key=lambda t: _dec(t.net_pnl), reverse=True)
    gross_win_total = sum((w[1][0] for w in gross_sorted), Decimal("0"))
    top3 = sum((w[1][0] for w in gross_sorted[:3]), Decimal("0"))
    concentration = (
        float(gross_sorted[0][1][0] / gross_win_total)
        if gross_win_total > 0 and gross_sorted
        else None
    )
    top3_share = float(top3 / gross_win_total) if gross_win_total > 0 else None
    ex_top3_share = (
        float((gross_win_total - top3) / gross_win_total)
        if gross_win_total > 0
        else None
    )

    block = out["statistics"]["portfolio_block_bootstrap_days"]
    trade_stats = out["statistics"]["trade"]

    return {
        "cost_scenario": scenario,
        "cost_bp": spec,
        "performance": {
            "initial_equity": _fmt(initial),
            "final_equity": _fmt(final),
            "gross_return_before_costs": gross_return,
            "net_return": net_return,
            "cagr": cagr,
            "max_drawdown": mdd,
            "sharpe_daily": sharpe,
            "sortino_daily": sortino,
            "calmar": calmar,
            "years": years,
        },
        "trading_activity": {
            "round_trips": len(trades),
            "wins": wins,
            "losses": losses,
            "win_rate": (wins / len(trades)) if trades else None,
            "avg_holding_bars": avg_holding_bars,
            "avg_holding_hours": avg_holding_bars * 4 if avg_holding_bars else None,
            "avg_gross_pnl_before_costs_per_trade": (
                _fmt(total_gross / len(trades)) if trades else None
            ),
            "avg_net_pnl_per_trade": _fmt(total_net / len(trades)) if trades else None,
            "net_expectancy_r": stats["net_expectancy_r"],
            "avg_exposure_fraction": utilization,
            "max_exposure_fraction": max_exposure,
            "avg_capital_utilization": utilization,
            "annualized_turnover": annualized_turnover,
        },
        "cost_analysis": {
            "gross_pnl_before_costs": _fmt(total_gross),
            "net_pnl": _fmt(total_net),
            "fees": _fmt(total_fees),
            "spread": _fmt(total_spread),
            "slippage": _fmt(total_slippage),
            "market_impact": _fmt(total_impact),
            "adverse_price_concession_total": _fmt(total_adverse),
            "total_execution_costs": _fmt(total_fees + total_adverse),
            "cost_as_pct_of_gross_profit": cost_pct_gross,
            "cost_as_pct_of_initial_capital": float(
                (total_fees + total_adverse) / initial * Decimal("100")
            ),
        },
        "statistics": {
            "trade_net_r_cluster_bootstrap_95ci": {
                "mean": stats["net_expectancy_r"],
                "low": stats["net_expectancy_ci_low_r"],
                "high": stats["net_expectancy_ci_high_r"],
            },
            "trade_gross_bp_cluster_bootstrap_95ci": {
                "mean": stats["gross_expectancy_bp"],
                "low": stats["gross_expectancy_ci_low_bp"],
                "high": stats["gross_expectancy_ci_high_bp"],
            },
            "cluster_method": "calendar quarter of entry, 10000 resamples, seed 20240101",
            "daily_return_block_bootstrap_95ci": block,
            "block_bootstrap_primary_days": out["statistics"]["primary_block_days"],
            "block_bootstrap_sensitivity_days": out["statistics"][
                "block_sensitivity_days"
            ],
            "block_sensitivity_sign_consensus": out["statistics"][
                "block_sensitivity_sign_consensus"
            ],
            "bootstrap_resamples": out["statistics"]["bootstrap_resamples"],
            "bootstrap_seed": out["statistics"]["bootstrap_seed"],
            "profit_concentration_top1_gross_win_share": concentration,
            "profit_concentration_top3_gross_win_share": top3_share,
            "ex_top3_gross_win_share": ex_top3_share,
            "largest_winning_trades_net": [
                t.net_pnl for t in net_sorted[:3]
            ],
            "largest_winning_trades_gross": [
                _fmt(w[1][0]) for w in gross_sorted[:3]
            ],
            "max_losing_streak_trades": _max_losing_streak(trades),
            "regime_half_year": _regimes(trades, candles),
            "folds": folds,
            "cost_sensitivity_net_returns": out["statistics"][
                "cost_sensitivity_net_returns"
            ],
            "cost_monotonic": out["statistics"]["cost_monotonic"],
        },
        "benchmarks": bench,
        "reconciliation": reconciliation,
        "gate_metrics_from_harness": gate,
        "harness_decision": out["decision"],
        "equity_curve_daily": dd_series,
        "trade_ledger": ledger,
    }


def run_period_once(period: str, cfg: H.HarnessConfig) -> dict[str, Any]:
    assert period in ("development", "validation")
    candles = H.load_authorized_candles(period=period, config=cfg)
    start, end_exclusive = H.assert_period_authorized(period)
    if candles[0].open_time != start:
        raise SystemExit(f"{period}: unexpected start")
    from datetime import timedelta

    if candles[-1].open_time + timedelta(hours=4) != end_exclusive:
        raise SystemExit(f"{period}: unexpected end")
    scenarios = {
        name: scenario_detail(period=period, scenario=name, candles=candles, cfg=cfg)
        for name in H.COST_ORDER
    }
    return {
        "period": period,
        "start": start.isoformat(),
        "end_exclusive": end_exclusive.isoformat(),
        "bars": len(candles),
        "start_actual": candles[0].open_time.isoformat(),
        "end_actual_last_bar": candles[-1].open_time.isoformat(),
        "scenarios": scenarios,
    }


def _summary_fingerprint(run: dict[str, Any]) -> dict[str, Any]:
    """Compact deterministic summary used to compare two independent runs."""
    out: dict[str, Any] = {}
    for period in ("development", "validation"):
        p: dict[str, Any] = {}
        for scenario in H.COST_ORDER:
            s = run[period]["scenarios"][scenario]
            p[scenario] = {
                "final_equity": s["performance"]["final_equity"],
                "net_return": s["performance"]["net_return"],
                "max_drawdown": s["performance"]["max_drawdown"],
                "round_trips": s["trading_activity"]["round_trips"],
                "gross_expectancy_bp": s["gate_metrics_from_harness"][
                    "gross_expectancy_bp"
                ],
                "gross_expectancy_ci_low_bp": s["gate_metrics_from_harness"][
                    "gross_expectancy_ci_low_bp"
                ],
                "net_expectancy_r": s["gate_metrics_from_harness"]["net_expectancy_r"],
                "net_expectancy_ci_low_r": s["gate_metrics_from_harness"][
                    "net_expectancy_ci_low_r"
                ],
                "total_cost": s["cost_analysis"]["total_execution_costs"],
                "trade_ledger_sha256": hashlib.sha256(
                    json.dumps(s["trade_ledger"], sort_keys=True).encode()
                ).hexdigest(),
            }
        out[period] = p
    return out


def _write_svg_chart(
    path: Path, *, title: str, series: list[dict[str, Any]]
) -> None:
    """Minimal deterministic SVG chart: equity (top) and drawdown (bottom)."""
    width, height = 1000, 520
    left, right, top, h1 = 70, 950, 40, 200
    top2, h2 = 290, 180
    equities = [float(p["equity"]) for p in series]
    dds = [float(p["drawdown"]) for p in series]
    e_min, e_max = min(equities), max(equities)
    if e_max == e_min:
        e_max = e_min + 1.0
    dd_max = max(dds) if dds else 0.0
    if dd_max <= 0:
        dd_max = 1e-6
    n = len(series)

    def x(i: int) -> float:
        return left + (right - left) * (i / max(1, n - 1))

    def y_eq(v: float) -> float:
        return top + h1 - h1 * (v - e_min) / (e_max - e_min)

    def y_dd(v: float) -> float:
        return top2 + h2 * (v / dd_max)

    eq_pts = " ".join(f"{x(i):.1f},{y_eq(v):.1f}" for i, v in enumerate(equities))
    dd_pts = " ".join(f"{x(i):.1f},{y_dd(v):.1f}" for i, v in enumerate(dds))
    initial = equities[0]
    y_init = y_eq(initial)
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="sans-serif" font-size="12">',
        f'<rect width="{width}" height="{height}" fill="white"/>',
        f'<text x="{left}" y="24" font-size="16" font-weight="bold">{title}</text>',
        f'<line x1="{left}" y1="{top}" x2="{left}" y2="{top+h1}" stroke="#999"/>',
        f'<line x1="{left}" y1="{top+h1}" x2="{right}" y2="{top+h1}" stroke="#999"/>',
        f'<line x1="{left}" y1="{top}" x2="{right}" y2="{top}" stroke="#eee"/>',
        f'<line x1="{left}" y1="{y_init:.1f}" x2="{right}" y2="{y_init:.1f}" '
        f'stroke="#bbb" stroke-dasharray="4 4"/>',
        f'<text x="5" y="{top+10}" font-size="11">${e_max:.0f}</text>',
        f'<text x="5" y="{top+h1}" font-size="11">${e_min:.0f}</text>',
        f'<text x="{left+6}" y="{top+14}" font-size="11" fill="#333">'
        f'Equity (start ${initial:.2f}, end ${equities[-1]:.2f})</text>',
        f'<polyline points="{eq_pts}" fill="none" stroke="#1f77b4" stroke-width="1.5"/>',
        f'<line x1="{left}" y1="{top2}" x2="{left}" y2="{top2+h2}" stroke="#999"/>',
        f'<line x1="{left}" y1="{top2}" x2="{right}" y2="{top2}" stroke="#999"/>',
        f'<line x1="{left}" y1="{top2+h2}" x2="{right}" y2="{top2+h2}" stroke="#999"/>',
        f'<text x="5" y="{top2+10}" font-size="11">0%</text>',
        f'<text x="5" y="{top2+h2}" font-size="11">{dd_max*100:.1f}%</text>',
        f'<text x="{left+6}" y="{top2+14}" font-size="11" fill="#333">'
        f'Drawdown (max {dd_max*100:.2f}%)</text>',
        f'<polyline points="{dd_pts}" fill="none" stroke="#d62728" stroke-width="1.5"/>',
        f'<text x="{left}" y="{height-10}" font-size="11">{series[0]["date"]}</text>',
        f'<text x="{right-70}" y="{height-10}" font-size="11">'
        f'{series[-1]["date"]}</text>',
        "</svg>",
    ]
    path.write_text("\n".join(lines) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", default="docs/research/stage3an")
    args = parser.parse_args()
    out_dir = (SCRIPT_REPO_ROOT / args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    pf = preflight()
    cfg = H.HarnessConfig()
    cfg.validate()
    manifest = H.reproducibility_manifest(cfg)
    manifest["dataset_fingerprint_expected"] = cfg.expected_fingerprint
    if manifest["dataset_sha256_actual"] != cfg.expected_sha256:
        raise SystemExit("dataset sha256 mismatch")

    # Verify candidate is absent from production strategy registries.
    from app.services.backtest.baselines import STRATEGIES

    if "btcusdt_4h_donchian_55_20_trend_v1" in STRATEGIES:
        raise SystemExit("candidate unexpectedly registered in production")

    # Two independent full runs for reproducibility verification.
    run1 = {p: run_period_once(p, cfg) for p in ("development", "validation")}
    run2 = {p: run_period_once(p, cfg) for p in ("development", "validation")}
    fp1 = _summary_fingerprint(run1)
    fp2 = _summary_fingerprint(run2)
    identical = fp1 == fp2
    if not identical:
        raise SystemExit("reproducibility check failed: run1 != run2")

    for period in ("development", "validation"):
        doc = {
            "stage": "3AN",
            "period": period,
            "generated_at_utc": datetime.now(UTC).isoformat(),
            "preflight": pf,
            "reproducibility": {
                "deterministic_rerun_identical": identical,
                "run_fingerprints": fp1[period],
            },
            "result": run1[period],
        }
        (out_dir / f"{period}_results.json").write_text(
            json.dumps(doc, indent=2, sort_keys=False) + "\n"
        )

    combined = {
        "stage": "3AN",
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "preflight": pf,
        "reproducibility_manifest": manifest,
        "reproducibility_check": {"deterministic_rerun_identical": identical},
        "development": run1["development"],
        "validation": run1["validation"],
        "untouched_test_evaluated": False,
        "quarantine_evaluated": False,
        "notes": [
            "Development and validation were evaluated separately.",
            "Quarantine and untouched test periods were not loaded, evaluated, or summarized.",
            "Candidate and harness remained frozen; no parameters were changed.",
            "No optimization or parameter search was performed.",
        ],
    }
    (out_dir / "combined_summary.json").write_text(
        json.dumps(combined, indent=2, sort_keys=False) + "\n"
    )

    # Per-period charts for primary (base) scenario.
    for period in ("development", "validation"):
        base = run1[period]["scenarios"]["base"]
        _write_svg_chart(
            out_dir / f"{period}_equity_drawdown.svg",
            title=f"Stage 3AN {period} — base cost (50 bp RT)",
            series=base["equity_curve_daily"],
        )

    print("Stage 3AN evaluation complete.")
    print("Deterministic rerun identical:", identical)
    for period in ("development", "validation"):
        for scenario in H.COST_ORDER:
            s = run1[period]["scenarios"][scenario]
            print(
                f"{period:11s} {scenario:12s} "
                f"net={s['performance']['net_return']:+.6f} "
                f"gross_bp={s['statistics']['trade_gross_bp_cluster_bootstrap_95ci']['mean']} "
                f"trades={s['trading_activity']['round_trips']} "
                f"decision={s['harness_decision']}"
            )


if __name__ == "__main__":
    main()
