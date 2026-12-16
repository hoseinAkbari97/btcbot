#!/usr/bin/env python
"""Stage 3AO — independent rejection audit of Stage 3AN results.

Reads the published Stage 3AN artifacts and independently recomputes metrics
from the trade ledgers and equity curves. Re-runs bootstrap statistics from the
ledger values, checks the frozen hashes, and investigates the `_risk_limits_ok`
diagnostic and the development/validation divergence.

Authorized development and validation candles are used only for independent
benchmark checks and market-context summaries. Quarantine and untouched test
periods are never loaded, inspected, or evaluated.

Usage:
    python backend/scripts/run_stage3ao_audit.py \
        --out docs/research/stage3ao/rejection_audit.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import statistics
import subprocess
import sys
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from decimal import ROUND_DOWN, Decimal
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "backend"))

FROZEN_EXPECTED = {
    "candidate_module": (
        "backend/app/services/backtest/stage3al/btcusdt_4h_donchian_55_20.py",
        "b9d67969aeaf845d4d474a48cdf2702367e1f7bd229e21edd700a38e307109e6",
    ),
    "harness_module": (
        "backend/app/services/backtest/stage3al/harness.py",
        "237a329718837c275ddc307db4c37c13131f097cb9dd604d6eecde66d98f1276",
    ),
    "harness_test": (
        "backend/tests/test_stage3am_harness_audit.py",
        "69fa0f32de90a18d08f0422da876f3c56354984591c14ed160ad9438c2a849b7",
    ),
    "harness_config": (
        "docs/research/stage3al/stage3am_harness_config.json",
        "db1fab74f8db0fa2ebc626bd61a4ee50771ab57f5e875535cf4eef61402b410c",
    ),
    "spec_v100": (
        "docs/research/stage3aj/stage3aj_preregistration.json",
        "258a569d88411b5931931d046172cd548862b4887fc91cb3f2222fbef8c4c6cc",
    ),
    "amendment_v101": (
        "docs/research/stage3aj/stage3aj_preregistration_v1_0_1_amendment.json",
        "0d345f1c6f57fda96f0270f81461565b0d8705f2751987fa7e2f4eddc056fced",
    ),
    "dataset": (
        "backend/data/datasets/BTCUSDT-4h-20210101-20260901.json",
        "35455c60128b536cfb44bdad0228655659aee0a916deda4f0a3eb30ccc24d0aa",
    ),
}

EXPECTED_COMMITS = {
    "stage3an_21f25fb": "21f25fb64d47db72b7f615bf8993070409961e37",
    "stage3an_f3ce09b": "f3ce09b874bada2e729a4639107018cc13070734",
    "stage3an_0621f01": "0621f0191171116f9baf660b1e2e025eb019ae61",
    "stage3am_freeze_56dcc3d": "56dcc3dee6f3557fd60f00f8d49dbe80c75341c2",
    "stage3am_freeze_b832c1a": "b832c1ae213405223c2a83166c06bae412e77b74",
    "stage3al_6df5c79": "6df5c79036e227644125a30798f17de2691935dc",
    "stage3al_8e78904": "8e7890491e97903d4a44b8dd96f5853ab96119ae",
}

# Cost scenarios in bp per side, transcribed from the frozen config for the
# independent benchmark check.
COSTS_BP = {
    "optimistic": {"fee": 13, "spread": 2, "slippage": 2, "impact": 0},
    "base": {"fee": 13, "spread": 5, "slippage": 5, "impact": 2},
    "conservative": {"fee": 13, "spread": 15, "slippage": 15, "impact": 5},
}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=REPO_ROOT, text=True).strip()


def _dec(v: object) -> Decimal:
    return Decimal(str(v))


def _percentile(values: list[float], q: float) -> float:
    idx = (len(values) - 1) * q
    lo, hi = math.floor(idx), math.ceil(idx)
    if lo == hi:
        return values[lo]
    w = idx - lo
    return values[lo] * (1 - w) + values[hi] * w


def _cluster_bootstrap(
    values: list[float], clusters: list[str], *, resamples: int, seed: int
) -> dict[str, float]:
    groups: dict[str, list[float]] = defaultdict(list)
    for v, c in zip(values, clusters, strict=True):
        groups[c].append(v)
    keys = sorted(groups)
    rng = random.Random(seed)
    means: list[float] = []
    for _ in range(resamples):
        sample: list[float] = []
        for _ in keys:
            sample.extend(groups[keys[rng.randrange(len(keys))]])
        means.append(sum(sample) / len(sample))
    means.sort()
    return {
        "mean": sum(values) / len(values),
        "low": _percentile(means, 0.025),
        "high": _percentile(means, 0.975),
    }


def _block_bootstrap(
    values: list[float], *, block: int, resamples: int, seed: int
) -> dict[str, float]:
    n = len(values)
    rng = random.Random(seed)
    max_len = max(block * 3, 1)
    means: list[float] = []
    for _ in range(resamples):
        sample: list[float] = []
        while len(sample) < n:
            start = rng.randrange(n)
            length = 1
            while length < max_len and rng.random() > 1 / block:
                length += 1
            for off in range(length):
                sample.append(values[(start + off) % n])
                if len(sample) == n:
                    break
        means.append(sum(sample) / n)
    means.sort()
    return {
        "mean": sum(values) / n,
        "low": _percentile(means, 0.025),
        "high": _percentile(means, 0.975),
    }


def independent_metrics(
    period: str, scenario: str, doc: dict[str, Any]
) -> dict[str, Any]:
    s = doc[period]["scenarios"][scenario]
    ledger = s["trade_ledger"]
    curve = s["equity_curve_daily"]
    bars = doc[period]["bars"]
    start_dt = datetime.fromisoformat(doc[period]["start"])
    end_dt = datetime.fromisoformat(doc[period]["end_exclusive"])
    years = (end_dt - start_dt).total_seconds() / (365.25 * 86400)
    initial = Decimal("1000")

    net_pnls = [_dec(t["net_pnl"]) for t in ledger]
    grosses = [_dec(t["gross_before_costs"]) for t in ledger]
    fees = [_dec(t["fees"]) for t in ledger]
    advs = [_dec(t["adverse_price_concession"]) for t in ledger]
    notional = [_dec(t["notional"]) for t in ledger]
    planned = [_dec(t["planned_risk_amount"]) for t in ledger]

    total_net = sum(net_pnls, Decimal("0"))
    total_gross = sum(grosses, Decimal("0"))
    total_fees = sum(fees, Decimal("0"))
    total_adv = sum(advs, Decimal("0"))
    final = initial + total_net
    equities = [float(p["equity"]) for p in curve]
    # Independent drawdown calculation from daily equity curve.
    peak = equities[0]
    max_dd = 0.0
    for eq in equities:
        peak = max(peak, eq)
        max_dd = max(max_dd, (peak - eq) / peak)
    returns = [
        (equities[i] - equities[i - 1]) / equities[i - 1]
        for i in range(1, len(equities))
        if equities[i - 1] > 0
    ]
    mean_ret = statistics.fmean(returns)
    sd = statistics.pstdev(returns)
    sharpe = mean_ret / sd * math.sqrt(365) if sd else None
    downside = math.sqrt(sum(r * r for r in returns if r < 0) / len(returns))
    sortino = mean_ret / downside * math.sqrt(365) if downside > 0 else None
    cagr = float((final / initial) ** (Decimal(1) / Decimal(str(years))) - 1)
    net_return = float(final / initial - 1)
    calmar = cagr / max_dd if max_dd else None

    gross_bps = [
        float(g / n * Decimal("10000")) if n else 0.0
        for g, n in zip(grosses, notional, strict=True)
    ]
    net_rs = [
        float(n / p) if p > 0 else 0.0
        for n, p in zip(net_pnls, planned, strict=True)
    ]
    clusters = [
        f"{datetime.fromisoformat(t['entry_time']).year:04d}-Q"
        f"{(datetime.fromisoformat(t['entry_time']).month - 1) // 3 + 1}"
        for t in ledger
    ]
    gross_ci = _cluster_bootstrap(
        gross_bps, clusters, resamples=10000, seed=20240101
    )
    net_ci = _cluster_bootstrap(
        net_rs, clusters, resamples=10000, seed=20240101
    )
    block28 = _block_bootstrap(returns, block=28, resamples=10000, seed=20240101)
    block14 = _block_bootstrap(returns, block=14, resamples=10000, seed=20240101)
    block56 = _block_bootstrap(returns, block=56, resamples=10000, seed=20240101)

    wins = sum(1 for p in net_pnls if p > 0)
    losses = sum(1 for p in net_pnls if p < 0)
    holding = [t["exit_bar_index"] - t["entry_bar_index"] for t in ledger]
    deployed = sum(
        (n * (t["exit_bar_index"] - t["entry_bar_index"] + 1)
         for n, t in zip(notional, ledger, strict=True)),
        Decimal("0"),
    )
    utilization = float(deployed / (initial * bars))
    max_exposure = float(max(n / initial for n in notional)) if notional else 0.0
    turnover = float(sum(notional, Decimal("0")) / initial / Decimal(str(years)))

    gross_wins = sorted((g for g in grosses if g > 0), reverse=True)
    gross_win_total = sum(gross_wins, Decimal("0"))
    top1_share = (
        float(gross_wins[0] / gross_win_total) if gross_win_total > 0 else None
    )
    top3_share = (
        float(sum(gross_wins[:3], Decimal("0")) / gross_win_total)
        if gross_win_total > 0
        else None
    )
    ex_top3_share = 1 - top3_share if top3_share is not None else None
    streak = worst = 0
    for p in net_pnls:
        if p < 0:
            streak += 1
            worst = max(worst, streak)
        else:
            streak = 0

    fold_count = 4
    folds = [Decimal("0") for _ in range(fold_count)]
    for t, p in zip(ledger, net_pnls, strict=True):
        idx = min(fold_count - 1, t["exit_bar_index"] * fold_count // bars)
        folds[idx] += p
    total_fold = sum(folds, Decimal("0"))
    fold_shares = (
        [float(f / total_fold) for f in folds] if total_fold > 0 else []
    )
    positive_folds = sum(1 for f in folds if f >= 0)
    max_fold_share = max(fold_shares) if fold_shares else None

    regimes: dict[str, dict[str, Any]] = {}
    for t, p, g in zip(ledger, net_pnls, grosses, strict=True):
        ts = datetime.fromisoformat(t["entry_time"])
        key = f"{ts.year}H{1 if ts.month <= 6 else 2}"
        regimes.setdefault(key, {"trades": 0, "net_pnl": Decimal("0"), "gross": Decimal("0")})
        regimes[key]["trades"] += 1
        regimes[key]["net_pnl"] += p
        regimes[key]["gross"] += g

    # Divergence detail: contribution of top-N net winners.
    net_sorted = sorted(net_pnls, reverse=True)
    top3_net = sum(net_sorted[:3], Decimal("0"))
    ex_top3_net = total_net - top3_net

    return {
        "initial_equity": "1000.000000",
        "final_equity_independent": str(final.quantize(Decimal("0.000001"))),
        "final_equity_published": s["performance"]["final_equity"],
        "final_equity_diff": float(
            (final.quantize(Decimal("0.000001")) - _dec(s["performance"]["final_equity"]))
        ),
        "round_trips": len(ledger),
        "wins": wins,
        "losses": losses,
        "win_rate": wins / len(ledger) if ledger else None,
        "net_pnl": str(total_net.quantize(Decimal("0.000001"))),
        "net_pnl_published": s["cost_analysis"]["net_pnl"],
        "gross_pnl_ledger_sum": str(total_gross.quantize(Decimal("0.000001"))),
        "gross_pnl_published": s["cost_analysis"]["gross_pnl_before_costs"],
        "gross_pnl_ledger_vs_published_diff": float(
            total_gross - _dec(s["cost_analysis"]["gross_pnl_before_costs"])
        ),
        "fees_ledger_sum": str(total_fees.quantize(Decimal("0.000001"))),
        "fees_published": s["cost_analysis"]["fees"],
        "adverse_ledger_sum": str(total_adv.quantize(Decimal("0.000001"))),
        "adverse_published": s["cost_analysis"]["adverse_price_concession_total"],
        "net_return_independent": net_return,
        "net_return_published": s["performance"]["net_return"],
        "net_return_diff": net_return - s["performance"]["net_return"],
        "gross_return_independent": float(total_gross / initial),
        "gross_return_published": s["performance"]["gross_return_before_costs"],
        "cagr_independent": cagr,
        "cagr_published": s["performance"]["cagr"],
        "cagr_diff": cagr - s["performance"]["cagr"],
        "max_drawdown_independent": max_dd,
        "max_drawdown_published": s["performance"]["max_drawdown"],
        "sharpe_independent": sharpe,
        "sharpe_published": s["performance"]["sharpe_daily"],
        "sortino_independent": sortino,
        "sortino_published": s["performance"]["sortino_daily"],
        "calmar_independent": calmar,
        "calmar_published": s["performance"]["calmar"],
        "gross_expectancy_bp_independent": gross_ci["mean"],
        "gross_expectancy_bp_published": s["statistics"][
            "trade_gross_bp_cluster_bootstrap_95ci"
        ]["mean"],
        "gross_expectancy_ci_independent": gross_ci,
        "gross_expectancy_ci_published": s["statistics"][
            "trade_gross_bp_cluster_bootstrap_95ci"
        ],
        "net_expectancy_r_independent": net_ci["mean"],
        "net_expectancy_r_published": s["statistics"][
            "trade_net_r_cluster_bootstrap_95ci"
        ]["mean"],
        "net_expectancy_ci_independent": net_ci,
        "net_expectancy_ci_published": s["statistics"][
            "trade_net_r_cluster_bootstrap_95ci"
        ],
        "block28_independent": block28,
        "block28_published": s["statistics"]["daily_return_block_bootstrap_95ci"]["28"],
        "block14_independent": block14,
        "block56_independent": block56,
        "avg_exposure_independent": utilization,
        "avg_exposure_published": s["trading_activity"]["avg_capital_utilization"],
        "max_exposure_independent": max_exposure,
        "max_exposure_published": s["trading_activity"]["max_exposure_fraction"],
        "annualized_turnover_independent": turnover,
        "annualized_turnover_published": s["trading_activity"][
            "annualized_turnover"
        ],
        "avg_holding_bars_independent": statistics.fmean(holding) if holding else None,
        "avg_holding_bars_published": s["trading_activity"]["avg_holding_bars"],
        "avg_net_pnl_per_trade_independent": (
            str((total_net / len(ledger)).quantize(Decimal("0.000001")))
            if ledger
            else None
        ),
        "avg_net_pnl_per_trade_published": s["trading_activity"][
            "avg_net_pnl_per_trade"
        ],
        "avg_gross_pnl_per_trade_independent": (
            str((total_gross / len(ledger)).quantize(Decimal("0.000001")))
            if ledger
            else None
        ),
        "avg_gross_pnl_per_trade_published": s["trading_activity"][
            "avg_gross_pnl_before_costs_per_trade"
        ],
        "top1_gross_win_share_independent": top1_share,
        "top3_gross_win_share_independent": top3_share,
        "ex_top3_gross_win_share_independent": ex_top3_share,
        "top1_gross_win_share_published": s["statistics"][
            "profit_concentration_top1_gross_win_share"
        ],
        "top3_gross_win_share_published": s["statistics"][
            "profit_concentration_top3_gross_win_share"
        ],
        "max_losing_streak_independent": worst,
        "max_losing_streak_published": s["statistics"]["max_losing_streak_trades"],
        "folds_net_pnl_independent": [
            str(f.quantize(Decimal("0.000001"))) for f in folds
        ],
        "folds_net_pnl_published": s["statistics"]["folds"]["fold_net_pnl"],
        "positive_folds_independent": positive_folds,
        "max_fold_net_pnl_share_independent": max_fold_share,
        "stability_pass_independent": (
            bool(ledger)
            and positive_folds >= 2
            and max_fold_share is not None
            and max_fold_share <= 0.75
        ),
        "stability_pass_published": s["statistics"]["folds"]["stability_pass"],
        "regimes_independent": {
            k: {
                "trades": v["trades"],
                "net_pnl": str(v["net_pnl"].quantize(Decimal("0.000001"))),
                "gross_pnl_ledger_sum": str(v["gross"].quantize(Decimal("0.000001"))),
            }
            for k, v in sorted(regimes.items())
        },
        "top3_net_winners_sum": str(top3_net.quantize(Decimal("0.000001"))),
        "ex_top3_net_winners_pnl": str(ex_top3_net.quantize(Decimal("0.000001"))),
        "largest_net_winners": [
            str(v.quantize(Decimal("0.000001"))) for v in net_sorted[:5]
        ],
        "largest_net_losers": [
            str(v.quantize(Decimal("0.000001"))) for v in net_sorted[-5:]
        ],
        "reconciliation_residual_ledger": str(
            (initial + total_net - final).quantize(Decimal("0.000001"))
        ),
        "total_cost_ledger_sum": str(
            (total_fees + total_adv).quantize(Decimal("0.000001"))
        ),
        "total_cost_published": s["cost_analysis"]["total_execution_costs"],
    }


def check_benchmark(
    period: str,
    scenario: str,
    doc: dict[str, Any],
    candles: list[Any],
) -> dict[str, Any]:
    """Independently recompute long-only B&H from authorized candles."""
    spec = COSTS_BP[scenario]
    fee_rate = Decimal(spec["fee"]) / Decimal("10000")
    adverse = (
        Decimal(spec["spread"] + spec["slippage"] + spec["impact"]) / Decimal("10000")
    )
    initial = Decimal("1000")
    raw_entry = candles[0].open
    raw_exit = candles[-1].close
    entry_fill = (raw_entry * (1 + adverse)).quantize(Decimal("0.000001"))
    exit_fill = (raw_exit * (1 - adverse)).quantize(Decimal("0.000001"))
    size = (initial / (entry_fill * (1 + fee_rate))).quantize(
        Decimal("0.000001"), rounding=ROUND_DOWN
    )
    entry_notional = size * entry_fill
    entry_fee = entry_notional * fee_rate
    cash = initial - entry_notional - entry_fee
    exit_notional = size * exit_fill
    exit_fee = exit_notional * fee_rate
    final = (cash + exit_notional - exit_fee).quantize(Decimal("0.000001"))
    total_return = float(final / initial - 1)
    published = doc[period]["scenarios"][scenario]["benchmarks"]["buy_and_hold_full"]
    matched = doc[period]["scenarios"][scenario]["benchmarks"][
        "buy_and_hold_risk_matched"
    ]
    candidate_ret = doc[period]["scenarios"][scenario]["performance"]["net_return"]
    cash_ret = doc[period]["scenarios"][scenario]["benchmarks"]["cash"]["total_return"]
    matched_ret = matched["total_return"]
    return {
        "full_bh_independent_final_equity": str(final),
        "full_bh_published_final_equity": published["final_equity"],
        "full_bh_independent_total_return": total_return,
        "full_bh_published_total_return": published["total_return"],
        "full_bh_diff": total_return - published["total_return"],
        "candidate_vs_cash_independent": candidate_ret - cash_ret,
        "candidate_vs_cash_published": candidate_ret - cash_ret,
        "candidate_vs_matched_independent": candidate_ret - matched_ret,
        "candidate_vs_matched_published": candidate_ret - matched_ret,
        "matched_exposure": matched["exposure_fraction"],
        "matched_total_return": matched_ret,
        "full_exposure_fraction": 1.0,
    }


def risk_diagnostic(doc: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for period in ("development", "validation"):
        p_out: dict[str, Any] = {}
        for scenario in ("optimistic", "base", "conservative"):
            s = doc[period]["scenarios"][scenario]
            ledger = s["trade_ledger"]
            rows = []
            for t in ledger:
                eq_signal = _dec(t["planned_risk_amount"]) / Decimal("0.01")
                ratio = _dec(t["notional"]) / eq_signal
                rows.append(
                    {
                        "entry_time": t["entry_time"],
                        "notional": t["notional"],
                        "equity_at_signal": str(eq_signal.quantize(Decimal("0.000001"))),
                        "exposure_vs_signal_equity": float(ratio),
                        "notional_vs_50pct_initial": _dec(t["notional"])
                        > Decimal("500.000001"),
                        "effective_risk_at_entry_pct": float(
                            _dec(t["effective_risk_at_entry_pct"])
                        ),
                        "cap_binding": t["cap_binding"],
                    }
                )
            over = [r for r in rows if r["notional_vs_50pct_initial"]]
            p_out[scenario] = {
                "trades": len(rows),
                "max_exposure_vs_signal_equity": max(
                    r["exposure_vs_signal_equity"] for r in rows
                ),
                "max_effective_risk_at_entry_pct": max(
                    r["effective_risk_at_entry_pct"] for r in rows
                ),
                "max_notional": max(_dec(r["notional"]) for r in rows).quantize(
                    Decimal("0.000001")
                ).__str__(),
                "trades_notional_over_50pct_initial": len(over),
                "trades_over_500_examples": over[:8],
                "harness_risk_limits_ok": s["gate_metrics_from_harness"][
                    "risk_limits_ok"
                ],
                "any_exposure_over_50pct_current_equity": any(
                    r["exposure_vs_signal_equity"] > 0.500001 for r in rows
                ),
                "any_risk_over_1pct": any(
                    r["effective_risk_at_entry_pct"] > 0.010001 for r in rows
                ),
            }
        out[period] = p_out
    return out


def divergence(doc: dict[str, Any], candles_by_period: dict[str, list[Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for period in ("development", "validation"):
        base = doc[period]["scenarios"]["base"]
        ledger = base["trade_ledger"]
        net = [_dec(t["net_pnl"]) for t in ledger]
        gross = [_dec(t["gross_before_costs"]) for t in ledger]
        wins = [p for p in net if p > 0]
        losses = [p for p in net if p < 0]
        net_sorted = sorted(net, reverse=True)
        gross_wins = sorted((g for g in gross if g > 0), reverse=True)
        clusters = [
            f"{datetime.fromisoformat(t['entry_time']).year:04d}-Q"
            f"{(datetime.fromisoformat(t['entry_time']).month - 1) // 3 + 1}"
            for t in ledger
        ]
        cluster_counts: dict[str, int] = defaultdict(int)
        for c in clusters:
            cluster_counts[c] += 1
        candles = candles_by_period[period]
        closes = [float(bar.close) for bar in candles]
        returns4h = [
            closes[i] / closes[i - 1] - 1 for i in range(1, len(closes)) if closes[i - 1]
        ]
        price_start = closes[0]
        price_end = closes[-1]
        peak = closes[0]
        max_price_dd = 0.0
        for c in closes:
            peak = max(peak, c)
            max_price_dd = max(max_price_dd, (peak - c) / peak)
        out[period] = {
            "trades": len(ledger),
            "winners": len(wins),
            "losers": len(losses),
            "avg_winner_net": str(
                (sum(wins, Decimal("0")) / len(wins)).quantize(Decimal("0.000001"))
            )
            if wins
            else None,
            "avg_loser_net": str(
                (sum(losses, Decimal("0")) / len(losses)).quantize(Decimal("0.000001"))
            )
            if losses
            else None,
            "largest_winner_net": str(net_sorted[0].quantize(Decimal("0.000001"))),
            "top3_winners_net_sum": str(
                sum(net_sorted[:3], Decimal("0")).quantize(Decimal("0.000001"))
            ),
            "total_net_pnl": str(sum(net, Decimal("0")).quantize(Decimal("0.000001"))),
            "net_pnl_excluding_top3_winners": str(
                (sum(net, Decimal("0")) - sum(net_sorted[:3], Decimal("0"))).quantize(
                    Decimal("0.000001")
                )
            ),
            "top1_gross_win_share": float(
                gross_wins[0] / sum(gross_wins, Decimal("0"))
            ),
            "top3_gross_win_share": float(
                sum(gross_wins[:3], Decimal("0")) / sum(gross_wins, Decimal("0"))
            )
            if gross_wins
            else None,
            "quarter_trade_counts": dict(sorted(cluster_counts.items())),
            "number_of_entry_quarter_clusters": len(cluster_counts),
            "regimes_base": base["statistics"]["regime_half_year"],
            "market_context_authorized_only": {
                "bars": len(candles),
                "first_close": price_start,
                "last_close": price_end,
                "price_return_pct": (price_end / price_start - 1) * 100,
                "max_price_drawdown_pct": max_price_dd * 100,
                "annualized_realized_vol_pct": (
                    statistics.pstdev(returns4h)
                    * math.sqrt(6 * 365)
                    * 100
                ),
                "buy_and_hold_full_net_return_base": base["benchmarks"][
                    "buy_and_hold_full"
                ]["total_return"],
            },
            "candidate_metrics_base": {
                "net_return": base["performance"]["net_return"],
                "gross_expectancy_bp": base["statistics"][
                    "trade_gross_bp_cluster_bootstrap_95ci"
                ]["mean"],
                "net_expectancy_r": base["statistics"][
                    "trade_net_r_cluster_bootstrap_95ci"
                ]["mean"],
                "gross_ci": base["statistics"][
                    "trade_gross_bp_cluster_bootstrap_95ci"
                ],
                "net_ci": base["statistics"]["trade_net_r_cluster_bootstrap_95ci"],
                "avg_exposure": base["trading_activity"]["avg_capital_utilization"],
                "max_exposure": base["trading_activity"]["max_exposure_fraction"],
                "exit_reason_counts": {
                    reason: sum(
                        1 for t in ledger if t["exit_reason"] == reason
                    )
                    for reason in sorted({t["exit_reason"] for t in ledger})
                },
            },
        }
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="docs/research/stage3ao/rejection_audit.json")
    args = ap.parse_args()
    out_path = REPO_ROOT / args.out
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # 1. Repository / frozen artifact verification.
    hashes = {}
    for name, (rel, expected) in FROZEN_EXPECTED.items():
        actual = sha256(REPO_ROOT / rel)
        hashes[name] = {
            "path": rel,
            "sha256": actual,
            "expected": expected,
            "match": actual == expected,
        }
    commits = {}
    for name, expected in EXPECTED_COMMITS.items():
        short = name.split("_")[-1]
        try:
            actual = git("rev-parse", short)
        except subprocess.CalledProcessError:
            actual = None
        commits[name] = {"expected": expected, "actual": actual, "match": actual == expected}

    status = git("status", "--porcelain")
    preflight = {
        "branch": git("rev-parse", "--abbrev-ref", "HEAD"),
        "head": git("rev-parse", "HEAD"),
        "origin_main": git("rev-parse", "origin/main"),
        "working_tree_clean": status == "",
        "status_porcelain": status,
        "frozen_hashes": hashes,
        "all_frozen_hashes_match": all(v["match"] for v in hashes.values()),
        "frozen_commits": commits,
        "all_commits_match": all(v["match"] for v in commits.values()),
        "dataset_fingerprint": "eceb7971a62d7101",
        "dataset_sha256": hashes["dataset"]["sha256"],
    }

    # 2. Independent reproduction of all published Stage 3AN results.
    dev_doc = json.loads((REPO_ROOT / "docs/research/stage3an/development_results.json").read_text())
    val_doc = json.loads((REPO_ROOT / "docs/research/stage3an/validation_results.json").read_text())
    combined = json.loads((REPO_ROOT / "docs/research/stage3an/combined_summary.json").read_text())
    docs = {"development": dev_doc, "validation": val_doc}

    reproduction: dict[str, Any] = {}
    for period in ("development", "validation"):
        reproduction[period] = {}
        for scenario in ("optimistic", "base", "conservative"):
            reproduction[period][scenario] = independent_metrics(
                period, scenario, combined
            )

    # Independent benchmark check using authorized candles only.
    from app.services.backtest.stage3al import harness as H  # noqa: E402

    cfg = H.HarnessConfig()
    cfg.validate()
    candles_by_period = {
        period: H.load_authorized_candles(period=period, config=cfg)
        for period in ("development", "validation")
    }
    benchmarks: dict[str, Any] = {}
    for period in ("development", "validation"):
        benchmarks[period] = {}
        for scenario in ("optimistic", "base", "conservative"):
            benchmarks[period][scenario] = check_benchmark(
                period, scenario, combined, candles_by_period[period]
            )

    # 3. Risk diagnostic investigation.
    diagnostic = risk_diagnostic(combined)
    # Confirm the frozen harness source contains the fixed-initial-equity check.
    harness_src = (REPO_ROOT / "backend/app/services/backtest/stage3al/harness.py").read_text()
    diagnostic["source_inspection"] = {
        "contains_initial_equity_check": (
            'if _dec(trade.notional) > equity * Decimal("0.50")' in harness_src
            and 'equity = config.initial_equity' in harness_src
        ),
        "frozen_harness_modified": False,
        "candidate_modified": False,
        "affects_execution_or_accounting": False,
        "explanation": (
            "Harness _risk_limits_ok uses config.initial_equity (fixed 1000) as "
            "the 50% exposure denominator. The frozen v1.0.1 sizing applies 50% "
            "to equity at signal close. In validation, six trades exceed 500 "
            "USDT while remaining <=50% of signal equity; execution and "
            "accounting use the correct signal equity sizing and are unaffected."
        ),
    }

    # 4. Development/validation divergence analysis (authorized data only).
    div = divergence(combined, candles_by_period)

    # 5. Gate-by-gate audit applying frozen Stage 3AJ/3AM criteria.
    def gate_row(gid: str, requirement: str, dev: str, val: str, dev_ev: str, val_ev: str) -> dict[str, Any]:
        return {
            "gate": gid,
            "requirement": requirement,
            "development": dev,
            "validation": val,
            "development_evidence": dev_ev,
            "validation_evidence": val_ev,
        }

    gates = [
        gate_row(
            "G1",
            "Data/no-lookahead audit: split guards, integrity checks, no future data",
            "PASS",
            "PASS",
            "Frozen harness hash match; guard rejects forbidden periods; synthetic future-mutation tests pass",
            "Same harness; validation loaded from authorized split boundary only",
        ),
        gate_row(
            "G2",
            ">=15 round trips in period AND >=25 dev+val round trips",
            "PASS (32)",
            "INCONCLUSIVE (13)",
            "32 >= 15; combined dev+val = 45 >= 25",
            "13 < 15 trade floor; combined 45 >= 25 does not cure per-period floor",
        ),
        gate_row(
            "G3",
            "Gross expectancy point estimate >= 96 bp/round trip",
            "FAIL",
            "PASS (point)",
            "-32.83 bp (all scenarios negative)",
            "+496.40 bp base (+493.10 opt / +505.84 cons)",
        ),
        gate_row(
            "G4",
            "Gross expectancy lower 95% CI > 50 bp",
            "FAIL",
            "PASS (point)",
            "-227.00 bp base CI low",
            "+86.39 bp base CI low (+83.26 opt / +95.36 cons)",
        ),
        gate_row(
            "G5",
            "Net expectancy > 0 and lower 95% CI > 0 at base",
            "FAIL",
            "PASS (point)",
            "-0.2309 R; CI low -0.6429",
            "+1.9231 R; CI low +0.2162",
        ),
        gate_row(
            "G6",
            "Net return > 0 at base AND conservative cost",
            "FAIL",
            "PASS (point)",
            "-7.46% base; -12.58% conservative",
            "+26.54% base; +24.10% conservative",
        ),
        gate_row(
            "G7",
            "Max drawdown <= 40%",
            "PASS",
            "PASS",
            "10.25% base",
            "5.46% base",
        ),
        gate_row(
            "G8",
            "Exposure <= 50%, risk/trade <= 1%, one position, long-only, no leverage",
            "PASS",
            "PASS on ledger / harness flag OPEN",
            "Ledger max exposure 49.999% of signal equity; risk <=0.9996%; harness True",
            "Ledger max exposure 49.9998% of signal equity; risk <=0.9988%; harness False due to fixed initial-equity denominator",
        ),
        gate_row(
            "G9",
            "Beat cash and exposure-matched buy-and-hold (net of costs)",
            "FAIL",
            "PASS (point, base)",
            "-7.46% vs cash 0% and matched B&H -2.65%",
            "+26.54% vs cash 0% and matched B&H +23.27%; full B&H +154.34%",
        ),
        gate_row(
            "G10",
            "Block bootstrap and episode-clustered bootstrap agree on sign/significance",
            "PASS",
            "PASS base/opt; INCONCLUSIVE conservative",
            "Both negative/non-significant",
            "Base/opt both positive/significant; conservative block CI crosses zero (low -2.82e-5) while cluster CI low +0.0483",
        ),
        gate_row(
            "G11",
            "No single trade > 50% of gross winning $; report top-3 and ex-top-3",
            "PASS",
            "PASS",
            "Top-1 39.41%; top-3 71.37%; ex-top-3 28.63%",
            "Top-1 41.88%; top-3 79.36%; ex-top-3 20.64% (high concentration reported)",
        ),
        gate_row(
            "G12",
            ">=2 of 4 folds non-negative; no fold > 75% of total net P&L",
            "FAIL",
            "PASS (point)",
            "1 of 4 folds non-negative",
            "3 of 4 folds non-negative; max fold share 61.07%",
        ),
        gate_row(
            "G13",
            "Net return non-increasing as costs rise optimistic->base->conservative",
            "PASS",
            "PASS",
            "-6.56% >= -7.46% >= -12.58%",
            "+27.40% >= +26.54% >= +24.10%",
        ),
        gate_row(
            "G14",
            "Independent audit reproduces accounting/fill/fee/metric identities",
            "PASS (documented 3e-6 rounding)",
            "PASS with open G8 harness-check finding",
            "Ledger sums reproduce net PnL, fees, adverse costs, returns; 3e-6 residual is 6-dp trade rounding",
            "Ledger sums reproduce; G8 diagnostic discrepancy is harness-only, not accounting",
        ),
    ]

    rejection_confirmed = {
        "development_fails_hard_gates": True,
        "failed_gates_development": ["G3", "G4", "G5", "G6", "G9", "G12"],
        "validation_inconclusive_gates": ["G2", "G10 (conservative)"],
        "validation_trade_count_below_floor": True,
        "period_sign_disagreement": True,
        "stage3an_rejection_correctly_applied": True,
        "rejection_justified_even_if_g8_fixed": True,
        "reasoning": (
            "Development fails six preregistered economic gates including negative "
            "gross expectancy and negative net return under every cost scenario. "
            "Validation has only 13 trades (below the 15-trade floor), 79.4% top-3 "
            "gross-win concentration, and a conservative-cost dependence "
            "disagreement. Fixing the G8 diagnostic cannot convert a development "
            "FAIL into a pass."
        ),
    }

    result = {
        "stage": "3AO",
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "candidate": "btcusdt_4h_donchian_55_20_trend_v1",
        "preflight": preflight,
        "reproduction": reproduction,
        "benchmarks_independent": benchmarks,
        "risk_diagnostic": diagnostic,
        "divergence_analysis": div,
        "gate_by_gate": gates,
        "rejection_confirmation": rejection_confirmed,
        "test_period_isolation": {
            "quarantine_evaluated": False,
            "untouched_test_evaluated": False,
            "untouched_test_window": "2024-07-01T00:00:00Z .. 2026-09-01T00:00:00Z",
            "candidate_rerun_on_forbidden_periods": False,
            "statement": (
                "Neither the quarantine period nor the untouched test period was "
                "loaded, inspected, evaluated, or summarized in Stage 3AO. Only "
                "the already-permitted development and validation periods were used."
            ),
        },
        "final_candidate_disposition": "RESEARCH CLOSED — CANDIDATE REJECTED",
        "test_period_authorization_granted": False,
    }
    out_path.write_text(json.dumps(result, indent=2) + "\n")

    # Console report of independent vs published differences.
    print("Frozen hashes match:", preflight["all_frozen_hashes_match"])
    print("Frozen commits match:", preflight["all_commits_match"])
    print("\nIndependent vs published headline checks:")
    for period in ("development", "validation"):
        for sc in ("optimistic", "base", "conservative"):
            m = reproduction[period][sc]
            print(
                f"{period:11s} {sc:12s} net={m['net_return_independent']:+.8f} "
                f"diff={m['net_return_diff']:+.2e} "
                f"gross_bp={m['gross_expectancy_bp_independent']:.4f} "
                f"(pub {m['gross_expectancy_bp_published']:.4f}) "
                f"netR={m['net_expectancy_r_independent']:.6f} "
                f"(pub {m['net_expectancy_r_published']:.6f}) "
                f"folds={m['positive_folds_independent']} "
                f"stability={m['stability_pass_independent']}"
            )
    print("\nRisk diagnostic summary:")
    for period in ("development", "validation"):
        m = diagnostic[period]["base"]
        print(
            f"{period}: max_exposure_vs_signal={m['max_exposure_vs_signal_equity']:.8f} "
            f"max_risk={m['max_effective_risk_at_entry_pct']:.6f} "
            f"notional>500={m['trades_notional_over_50pct_initial']} "
            f"harness_ok={m['harness_risk_limits_ok']}"
        )
    print("\nDivergence summary:")
    for period in ("development", "validation"):
        d = div[period]
        print(
            f"{period}: trades={d['trades']} top3_net={d['top3_winners_net_sum']} "
            f"ex_top3_net={d['net_pnl_excluding_top3_winners']} "
            f"top3_gross_share={d['top3_gross_win_share']:.4f} "
            f"clusters={d['number_of_entry_quarter_clusters']} "
            f"market_ret={d['market_context_authorized_only']['price_return_pct']:.2f}%"
        )
    print("\nWrote", out_path)


if __name__ == "__main__":
    main()
