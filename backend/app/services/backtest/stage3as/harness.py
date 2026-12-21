"""Stage 3AS isolated strategy-specific evaluation harness.

The harness consumes the frozen Stage 3AQ candidate, enforces the Stage 3AP
authorization and evaluation contract, and produces deterministic, auditable
machine-readable reports.  Stage 3AS itself executes synthetic fixtures only.
"""

from __future__ import annotations

import copy
import subprocess
from collections.abc import Sequence
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

from app.schemas.market_data import CandleData
from app.services.backtest.stage3aq import (
    PREREGISTRATION_SHA256,
    STRATEGY_ID,
    STRATEGY_VERSION,
    RunResult,
    Trade,
    iter_trade_dicts,
)

from .config import (
    AUTHORIZED_PERIODS,
    BENCHMARK_METHOD_VERSION,
    COST_ORDER,
    DATASET_FINGERPRINT,
    DATASET_PATH,
    DATASET_SHA256,
    DATASET_TOTAL_BARS,
    EXPECTED_PERIOD_BARS,
    FORBIDDEN_PERIODS,
    FROZEN_CONFIG,
    FROZEN_COST_SCENARIOS,
    HARNESS_VERSION,
    SPLITS,
    STAGE3AQ_AUDIT_CORRECTION_COMMITS,
    STAGE3AQ_IMPLEMENTATION_COMMIT,
    STAGE3AR_AUDIT_COMMIT,
    STAGE3AR_TEST_COMMITS,
    STATISTICS_METHOD_VERSION,
    SYNTHETIC_PERIOD_LABEL,
    EvaluationConfig,
)
from .data import (
    assert_period_authorized,
    dataset_metadata,
    file_sha256,
    load_authorized_candles,
    resolve_repo_path,
    validate_evaluation_candles,
)
from .execution import FrozenCandidateAdapter, cost_scenario, verify_candidate_contract
from .gates import GateMetrics, build_gate_table
from .metrics import (
    ZERO,
    build_benchmarks,
    daily_equity_curve,
    daily_returns,
    dec,
    exposure_metrics,
    fmt,
    fold_statistics,
    gap_stop_report,
    half_year_trade_report,
    ledger_integrity,
    max_drawdown,
    portfolio_bootstraps,
    q,
    regime_analysis,
    risk_limits_ok,
    scenario_summary,
    trade_statistics,
    verify_cost_monotonicity,
)

REPO_ROOT = Path(__file__).resolve().parents[5]
H4 = timedelta(hours=4)

SOURCE_PATHS: dict[str, str] = {
    "stage3as_harness": "backend/app/services/backtest/stage3as/harness.py",
    "stage3as_config": "backend/app/services/backtest/stage3as/config.py",
    "stage3as_data": "backend/app/services/backtest/stage3as/data.py",
    "stage3as_execution": "backend/app/services/backtest/stage3as/execution.py",
    "stage3as_metrics": "backend/app/services/backtest/stage3as/metrics.py",
    "stage3as_gates": "backend/app/services/backtest/stage3as/gates.py",
    "stage3as_package": "backend/app/services/backtest/stage3as/__init__.py",
    "stage3as_tests": "backend/tests/test_stage3as_harness.py",
    "stage3aq_candidate": (
        "backend/app/services/backtest/stage3aq/btcusdt_4h_trend_pullback_continuation.py"
    ),
    "stage3ap_preregistration": "docs/research/stage3ap/preregistration.json",
    "stage3ar_audit": "docs/research/stage3ar/independent_audit.json",
}


@dataclass(frozen=True)
class SampleSize:
    total_trades: int | None
    validation_trades: int | None
    entry_quarters: int | None


def current_git_commit() -> str | None:
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=REPO_ROOT,
            capture_output=True,
            check=True,
            text=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return completed.stdout.strip() or None


def source_hashes() -> dict[str, str]:
    return {name: file_sha256(resolve_repo_path(path)) for name, path in SOURCE_PATHS.items()}


def _assert_exact_period(candles: Sequence[CandleData], period_label: str) -> None:
    if period_label not in AUTHORIZED_PERIODS:
        return
    start, end_exclusive = SPLITS[period_label]
    if not candles:
        raise ValueError("authorized period requires candles")
    actual_start = candles[0].open_time
    actual_end = candles[-1].open_time + H4
    if actual_start != start or actual_end != end_exclusive:
        raise ValueError(f"evaluation for {period_label} must cover the exact authorized period")
    expected_bars = EXPECTED_PERIOD_BARS[period_label]
    if len(candles) != expected_bars:
        raise ValueError(
            f"evaluation for {period_label} requires {expected_bars} bars, got {len(candles)}"
        )


def _default_sample_size(
    period_label: str,
    trade_count: int,
    entry_quarters: int,
) -> SampleSize:
    if period_label == "development":
        return SampleSize(total_trades=None, validation_trades=None, entry_quarters=None)
    if period_label == "validation":
        return SampleSize(
            total_trades=None,
            validation_trades=trade_count,
            entry_quarters=entry_quarters,
        )
    if period_label == SYNTHETIC_PERIOD_LABEL:
        return SampleSize(
            total_trades=trade_count,
            validation_trades=trade_count,
            entry_quarters=entry_quarters,
        )
    return SampleSize(total_trades=None, validation_trades=None, entry_quarters=None)


def _gate_metrics_for(
    *,
    trade_stats: dict[str, Any],
    portfolio: dict[str, Any],
    drawdown: float,
    scenario_returns: dict[str, float],
    cost_monotonic: bool,
    candidate_return: float,
    cash_return: float,
    exposure_matched_return: float,
    folds: dict[str, Any],
    risk_ok: bool,
    integrity_ok: bool,
    sample_size: SampleSize,
) -> GateMetrics:
    primary = portfolio["primary"]
    return GateMetrics(
        trade_count=sample_size.total_trades,
        validation_trade_count=sample_size.validation_trades,
        entry_quarter_count=sample_size.entry_quarters,
        gross_expectancy_bp=trade_stats["gross_expectancy_bp"],
        gross_expectancy_ci_low_bp=trade_stats["gross_expectancy_ci_low_bp"],
        net_expectancy_r=trade_stats["net_expectancy_r"],
        net_expectancy_ci_low_r=trade_stats["net_expectancy_ci_low_r"],
        net_expectancy_ci_high_r=trade_stats["net_expectancy_ci_high_r"],
        portfolio_block_mean=primary["mean"],
        portfolio_block_ci_low=primary["low"],
        portfolio_block_ci_high=primary["high"],
        net_return_optimistic=scenario_returns.get("optimistic"),
        net_return_base=scenario_returns.get("base"),
        net_return_conservative=scenario_returns.get("conservative"),
        max_drawdown=drawdown,
        candidate_return=candidate_return,
        cash_return=cash_return,
        exposure_matched_return=exposure_matched_return,
        top1_gross_win_share=trade_stats["top1_gross_win_share"],
        top3_gross_win_share=trade_stats["top3_gross_win_share"],
        ex_top3_gross_win_share=trade_stats["ex_top3_gross_win_share"],
        ex_top3_net_pnl=trade_stats["ex_top3_net_pnl"],
        stability_pass=folds["stability_pass"],
        non_negative_fold_count=folds["non_negative_fold_count"],
        max_fold_net_pnl_share=folds["max_fold_net_pnl_share"],
        cost_monotonic=cost_monotonic,
        risk_limits_ok=risk_ok,
        accounting_and_timing_integrity_ok=integrity_ok,
    )


def evaluate_candles(
    candles: Sequence[CandleData],
    *,
    period_label: str,
    config: EvaluationConfig | None = None,
    cost_scenario_name: str = "base",
) -> dict[str, Any]:
    """Evaluate one synthetic or explicitly authorized candle set deterministically.

    Quarantine and untouched-test labels/dates are rejected before candidate
    execution.  There is no fallback that evaluates all available data.
    Sample-size gate counts are derived exclusively from generated trades; this
    API accepts no caller-supplied sample-size overrides.
    """
    cfg = config or FROZEN_CONFIG
    cfg.validate()
    verify_candidate_contract()
    candle_list = list(candles)
    validate_evaluation_candles(candle_list, period_label=period_label)
    _assert_exact_period(candle_list, period_label)
    if cost_scenario_name != cfg.default_cost_scenario:
        raise ValueError(
            "Stage 3AP primary statistical scenario is frozen at "
            f"{cfg.default_cost_scenario!r}; got {cost_scenario_name!r}"
        )
    adapter = FrozenCandidateAdapter()

    scenario_results: dict[str, RunResult] = {}
    scenario_audits: dict[str, dict[str, Any]] = {}
    for name in COST_ORDER:
        result = adapter.run(
            candle_list,
            scenario=name,
            initial_equity=cfg.initial_equity,
        )
        scenario_results[name] = result
        scenario_audits[name] = ledger_integrity(
            result,
            candle_list,
            cost_scenario(name),
        )

    base = scenario_results[cfg.default_cost_scenario]
    base_costs = cost_scenario(cfg.default_cost_scenario)
    base_audit = scenario_audits[cfg.default_cost_scenario]
    stats = trade_statistics(base.trades, cfg)
    curve = daily_equity_curve(base, candle_list)
    returns = daily_returns(curve)
    portfolio = portfolio_bootstraps(returns, cfg)
    drawdown = max_drawdown(cfg.initial_equity, base)
    folds = fold_statistics(
        [(trade.exit_bar_index, dec(trade.net_pnl)) for trade in base.trades],
        total_bars=len(candle_list),
        config=cfg,
    )
    exposure = exposure_metrics(base)
    benchmarks = build_benchmarks(
        candles=candle_list,
        costs=base_costs,
        initial_equity=cfg.initial_equity,
        candidate_result=base,
    )
    summaries = {
        name: scenario_summary(result, cfg.initial_equity)
        for name, result in scenario_results.items()
    }
    scenario_returns = {name: summaries[name]["net_return"] for name in COST_ORDER}
    monotonicity = verify_cost_monotonicity(scenario_results, cfg.initial_equity)
    all_risk_ok = all(risk_limits_ok(result.trades, cfg) for result in scenario_results.values())
    all_ledgers_ok = all(audit["ok"] for audit in scenario_audits.values())
    integrity_ok = bool(all_ledgers_ok)
    # Actual trade artifacts are the sole source of sample-size gate truth.
    sample_size = _default_sample_size(
        period_label,
        trade_count=len(base.trades),
        entry_quarters=stats["entry_quarter_count"],
    )

    candidate_return = summaries["base"]["net_return"]
    cash_return = float(benchmarks["cash"]["total_return"])
    exposure_matched_return = float(benchmarks["buy_and_hold_risk_matched"]["total_return"])
    gate_metrics = _gate_metrics_for(
        trade_stats=stats,
        portfolio=portfolio,
        drawdown=drawdown,
        scenario_returns=scenario_returns,
        cost_monotonic=monotonicity["monotonic_non_increasing"],
        candidate_return=candidate_return,
        cash_return=cash_return,
        exposure_matched_return=exposure_matched_return,
        folds=folds,
        risk_ok=all_risk_ok,
        integrity_ok=integrity_ok,
        sample_size=sample_size,
    )
    gates, decision, decision_reason = build_gate_table(gate_metrics, cfg)

    start = candle_list[0].open_time.isoformat()
    end_exclusive = (candle_list[-1].open_time + H4).isoformat()
    output: dict[str, Any] = {
        "schema_version": HARNESS_VERSION,
        "harness_version": HARNESS_VERSION,
        "statistics_method_version": STATISTICS_METHOD_VERSION,
        "benchmark_method_version": BENCHMARK_METHOD_VERSION,
        "strategy_id": STRATEGY_ID,
        "strategy_version": STRATEGY_VERSION,
        "preregistration_sha256": PREREGISTRATION_SHA256,
        "config_hash": cfg.config_hash(),
        "repository_commit": current_git_commit(),
        "period": {
            "label": period_label,
            "start": start,
            "end_exclusive": end_exclusive,
            "bars_processed": len(candle_list),
            "authorized_historical_period": period_label in AUTHORIZED_PERIODS,
            "test_period_touched": False,
            "quarantine_touched": False,
        },
        "cost_scenario": cfg.default_cost_scenario,
        "cost_scenarios_bp_per_side": FROZEN_COST_SCENARIOS,
        "config": {
            "initial_equity": fmt(cfg.initial_equity),
            "bootstrap_resamples": cfg.bootstrap_resamples,
            "bootstrap_seed": cfg.bootstrap_seed,
            "block_days": cfg.block_days,
            "block_sensitivity_days": list(cfg.block_sensitivity_days),
            "workers": cfg.workers,
            "ram_target_gb": cfg.ram_target_gb,
            "ram_hard_limit_gb": cfg.ram_hard_limit_gb,
            "splits": {
                name: {
                    "start": split_start.isoformat(),
                    "end_exclusive": split_end.isoformat(),
                    "authorized": name in AUTHORIZED_PERIODS,
                }
                for name, (split_start, split_end) in SPLITS.items()
            },
        },
        "candidate": {
            "initial_equity": base.initial_equity,
            "final_equity": base.final_equity,
            "net_return": candidate_return,
            "bars_processed": base.bars_processed,
            "trade_count": len(base.trades),
            "reconciliation_ok": base.reconciliation_ok,
            "reconciliation_residual": base.reconciliation_residual,
            "trades": list(iter_trade_dicts(base)),
            "events": [dict(event) for event in base.events],
            "mark_to_market_curve": [dict(row) for row in base.equity_curve],
        },
        "daily_equity_curve": curve,
        "ledger_audit": {
            "base": base_audit,
            "by_scenario": {
                name: {
                    "ok": audit["ok"],
                    "trade_count": audit["trade_count"],
                    "errors": audit["errors"],
                }
                for name, audit in scenario_audits.items()
            },
        },
        "gap_stop_report": gap_stop_report(base),
        "regime_analysis": regime_analysis(candle_list, base.trades),
        "statistics": {
            "trade": stats,
            "portfolio_bootstraps": portfolio,
            "daily_return_count": len(returns),
            "max_drawdown": drawdown,
            "folds": folds,
            "exposure": {
                "average_exposure_fraction": float(exposure["average_exposure_fraction"]),
                "max_equity_exposure_fraction": float(exposure["max_equity_exposure_fraction"]),
                "max_entry_notional_fraction": float(exposure["max_entry_notional_fraction"]),
                "bar_weighted_capital_utilization": float(
                    exposure["bar_weighted_capital_utilization"]
                ),
            },
            "risk_limits_ok": all_risk_ok,
            "scenario_summaries": summaries,
            "cost_sensitivity": {
                "net_returns": scenario_returns,
                **monotonicity,
            },
        },
        "benchmarks": benchmarks,
        "gate_metrics": asdict(gate_metrics),
        "gates": [gate.to_dict() for gate in gates],
        "decision": decision,
        "decision_reason": decision_reason,
    }
    return output


def _trade_from_dict(row: dict[str, object]) -> Trade:
    return Trade(**row)  # type: ignore[arg-type]


_TRADE_MONEY_FIELDS = (
    "entry_notional",
    "planned_risk_amount",
    "initial_risk_amount",
    "gross_pnl",
    "fees",
    "entry_fee",
    "exit_fee",
    "spread_cost",
    "slippage_cost",
    "impact_cost",
    "total_cost",
    "net_pnl",
)


def _scale_trade_money(trade: Trade, factor: Decimal) -> Trade:
    """Scale monetary pooled-sample fields to the combined capital base.

    Prices, quantities, realized R, and risk percentages are scale-invariant
    ratios and remain unchanged.  Source-period trade ledgers are untouched
    and remain the authoritative fill/fee accounting records.
    """
    if factor == Decimal("1"):
        return trade
    # Keep full Decimal precision in the derived pooled-analysis rows so the
    # pooled net-PnL sum reproduces the exact chained development/validation
    # ending equity.  Source-period ledgers remain the authoritative 6-dp
    # fill/fee records.
    changes: dict[str, Any] = {
        field: str(dec(getattr(trade, field)) * factor) for field in _TRADE_MONEY_FIELDS
    }
    return replace(trade, **changes)


def _scale_curve_rows(rows: Sequence[dict[str, str]], factor: Decimal) -> list[dict[str, str]]:
    scaled: list[dict[str, str]] = []
    for row in rows:
        scaled.append(
            {
                "timestamp": row["timestamp"],
                "cash": str(q(dec(row["cash"]) * factor)),
                "position_value": str(q(dec(row["position_value"]) * factor)),
                "equity": str(q(dec(row["equity"]) * factor)),
            }
        )
    return scaled


def _max_drawdown_from_curve(initial_equity: Decimal, rows: Sequence[dict[str, str]]) -> float:
    peak = initial_equity
    worst = ZERO
    for row in rows:
        equity = dec(row["equity"])
        if equity > peak:
            peak = equity
        if peak > ZERO:
            worst = max(worst, (peak - equity) / peak)
    return float(worst)


def _validated_source_trades(
    output: dict[str, Any],
    expected_label: str,
    config: EvaluationConfig,
) -> list[dict[str, Any]]:
    """Return structurally validated source trade rows, or raise.

    Source-period counts are derived from these rows only.  A mismatched report
    count, duplicate trade identity, malformed row, period-boundary violation,
    or inconsistent final-equity identity is rejected rather than silently
    normalized.
    """
    candidate = output.get("candidate")
    if not isinstance(candidate, dict):
        raise ValueError(f"{expected_label} artifact is missing candidate data")
    rows = candidate.get("trades")
    if not isinstance(rows, list):
        raise ValueError(f"{expected_label} artifact trades must be a list")
    if candidate.get("trade_count") != len(rows):
        raise ValueError(f"{expected_label} artifact trade_count does not match actual trades")
    statistics = output.get("statistics")
    if not isinstance(statistics, dict):
        raise ValueError(f"{expected_label} artifact is missing statistics")
    reported_trade_stats = statistics.get("trade")
    if not isinstance(reported_trade_stats, dict):
        raise ValueError(f"{expected_label} artifact is missing trade statistics")
    if reported_trade_stats.get("trade_count") != len(rows):
        raise ValueError(
            f"{expected_label} artifact statistics trade_count does not match actual trades"
        )
    period = output.get("period")
    if not isinstance(period, dict):
        raise ValueError(f"{expected_label} artifact is missing period data")
    try:
        period_start = datetime.fromisoformat(str(period["start"]))
        period_end = datetime.fromisoformat(str(period["end_exclusive"]))
        bars_processed = int(period["bars_processed"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"{expected_label} artifact has invalid period metadata") from exc
    if period_end <= period_start or bars_processed <= 0:
        raise ValueError(f"{expected_label} artifact has invalid period metadata")
    required = set(Trade.__dataclass_fields__)
    seen_ids: set[int] = set()
    seen_signatures: set[tuple[Any, ...]] = set()
    net_sum = ZERO
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"{expected_label} trade {index} is not an object")
        if set(row) != required:
            raise ValueError(f"{expected_label} trade {index} fields do not match Trade schema")
        trade_id = row["trade_id"]
        if not isinstance(trade_id, int) or trade_id in seen_ids:
            raise ValueError(f"{expected_label} trade {index} has duplicate/invalid trade_id")
        seen_ids.add(trade_id)
        signature = (
            row["signal_timestamp"],
            row["entry_execution_timestamp"],
            row["exit_execution_timestamp"],
            row["entry_price"],
            row["exit_price"],
            row["quantity"],
            row["net_pnl"],
        )
        if signature in seen_signatures:
            raise ValueError(f"{expected_label} trade {index} duplicates an existing trade")
        seen_signatures.add(signature)
        try:
            signal_index = int(row["signal_bar_index"])
            entry_index = int(row["entry_bar_index"])
            exit_index = int(row["exit_bar_index"])
            entry_time = datetime.fromisoformat(str(row["entry_execution_timestamp"]))
            exit_time = datetime.fromisoformat(str(row["exit_execution_timestamp"]))
            net = dec(row["net_pnl"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"{expected_label} trade {index} has invalid fields") from exc
        if not 0 <= signal_index <= entry_index <= exit_index < bars_processed:
            raise ValueError(f"{expected_label} trade {index} has invalid bar indices")
        if not (period_start <= entry_time < period_end and period_start <= exit_time < period_end):
            raise ValueError(f"{expected_label} trade {index} lies outside its source period")
        net_sum += net
    try:
        initial = dec(candidate["initial_equity"])
        final = dec(candidate["final_equity"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"{expected_label} artifact has invalid equity data") from exc
    if initial != config.initial_equity:
        raise ValueError(f"{expected_label} artifact initial equity does not match frozen config")
    if q(initial + net_sum) != final:
        raise ValueError(f"{expected_label} artifact final equity does not reconcile to trades")
    return rows


def combine_period_results(
    development_output: dict[str, Any],
    validation_output: dict[str, Any],
    *,
    config: EvaluationConfig | None = None,
) -> dict[str, Any]:
    """Combine exact development and validation artifacts into a G2 sample context."""
    cfg = config or FROZEN_CONFIG
    cfg.validate()
    for output, expected_label in (
        (development_output, "development"),
        (validation_output, "validation"),
    ):
        if output.get("period", {}).get("label") != expected_label:
            raise ValueError(f"expected {expected_label} artifact")
        if output.get("preregistration_sha256") != PREREGISTRATION_SHA256:
            raise ValueError("input artifact preregistration hash mismatch")
        if output.get("config_hash") != cfg.config_hash():
            raise ValueError("input artifact config hash mismatch")
        if output.get("decision") not in {"PASS", "FAIL", "INCONCLUSIVE"}:
            raise ValueError("invalid input artifact decision")

    if development_output["period"]["end_exclusive"] != validation_output["period"]["start"]:
        raise ValueError("development must end exactly where validation begins; no overlap/gap")
    dev_rows = _validated_source_trades(development_output, "development", cfg)
    val_rows = _validated_source_trades(validation_output, "validation", cfg)
    dev_trades = [_trade_from_dict(row) for row in dev_rows]
    dev_bars = int(development_output["period"]["bars_processed"])
    val_bars = int(validation_output["period"]["bars_processed"])
    dev_final = dec(development_output["candidate"]["final_equity"])
    val_final = dec(validation_output["candidate"]["final_equity"])
    factor = dev_final / cfg.initial_equity
    val_trades = [
        _scale_trade_money(
            replace(
                _trade_from_dict(row),
                signal_bar_index=int(row["signal_bar_index"]) + dev_bars,
                entry_bar_index=int(row["entry_bar_index"]) + dev_bars,
                exit_bar_index=int(row["exit_bar_index"]) + dev_bars,
            ),
            factor,
        )
        for row in val_rows
    ]
    combined_trades = [
        replace(trade, trade_id=index)
        for index, trade in enumerate(dev_trades + val_trades, start=1)
    ]
    total_bars = dev_bars + val_bars
    dev_curve = list(development_output["candidate"]["mark_to_market_curve"])
    val_curve = _scale_curve_rows(validation_output["candidate"]["mark_to_market_curve"], factor)
    combined_curve = dev_curve + val_curve
    chained_final = q(dev_final * val_final / cfg.initial_equity)
    pooled_net_sum = sum((dec(trade.net_pnl) for trade in combined_trades), ZERO)
    combined_final = q(cfg.initial_equity + pooled_net_sum)
    pooled_reconciles = combined_final == chained_final
    combined_daily: list[dict[str, str]] = []
    for row in combined_curve:
        stamp = row["timestamp"]
        # The 4h bar close timestamps end exactly on the next 4h boundary; map
        # to the bar's UTC date by subtracting the bar interval.
        bar_open = datetime.fromisoformat(stamp) - timedelta(hours=4)
        day = bar_open.date().isoformat()
        equity_row = {
            "date": day,
            "cash": row["cash"],
            "position_value": row["position_value"],
            "equity": row["equity"],
        }
        if combined_daily and combined_daily[-1]["date"] == day:
            combined_daily[-1] = equity_row
        else:
            combined_daily.append(equity_row)

    returns = daily_returns(combined_daily)
    portfolio = portfolio_bootstraps(returns, cfg)
    stats = trade_statistics(combined_trades, cfg)
    dev_fold_points = [(trade.exit_bar_index, dec(trade.net_pnl)) for trade in dev_trades]
    val_fold_points = [(trade.exit_bar_index, dec(trade.net_pnl)) for trade in val_trades]
    folds = fold_statistics(
        dev_fold_points + val_fold_points,
        total_bars=total_bars,
        config=cfg,
    )
    drawdown = _max_drawdown_from_curve(cfg.initial_equity, combined_curve)

    dev_stats = development_output["statistics"]
    val_stats = validation_output["statistics"]
    scenario_returns: dict[str, float] = {}
    for scenario in COST_ORDER:
        dev_return = float(dev_stats["scenario_summaries"][scenario]["net_return"])
        val_return = float(val_stats["scenario_summaries"][scenario]["net_return"])
        scenario_returns[scenario] = (1.0 + dev_return) * (1.0 + val_return) - 1.0
    cost_monotonic = (
        scenario_returns["optimistic"]
        >= scenario_returns["base"]
        >= scenario_returns["conservative"]
    )
    candidate_return = float(combined_final / cfg.initial_equity - Decimal("1"))
    cash_return = 0.0

    def _chain_benchmark(key: str) -> float:
        return float(
            (Decimal("1") + Decimal(str(development_output["benchmarks"][key]["total_return"])))
            * (Decimal("1") + Decimal(str(validation_output["benchmarks"][key]["total_return"])))
            - Decimal("1")
        )

    exposure_matched_return = _chain_benchmark("buy_and_hold_risk_matched")
    full_buy_and_hold_return = _chain_benchmark("buy_and_hold_full")
    risk_ok = bool(
        development_output["statistics"]["risk_limits_ok"]
        and validation_output["statistics"]["risk_limits_ok"]
    )
    integrity_ok = bool(
        development_output["ledger_audit"]["base"]["ok"]
        and validation_output["ledger_audit"]["base"]["ok"]
        and all(
            row["ok"]
            for output in (development_output, validation_output)
            for row in output["ledger_audit"]["by_scenario"].values()
        )
    )
    sample_size = SampleSize(
        total_trades=len(combined_trades),
        validation_trades=len(val_trades),
        entry_quarters=stats["entry_quarter_count"],
    )
    gate_metrics = _gate_metrics_for(
        trade_stats=stats,
        portfolio=portfolio,
        drawdown=drawdown,
        scenario_returns=scenario_returns,
        cost_monotonic=cost_monotonic,
        candidate_return=candidate_return,
        cash_return=cash_return,
        exposure_matched_return=exposure_matched_return,
        folds=folds,
        risk_ok=risk_ok,
        integrity_ok=integrity_ok and pooled_reconciles,
        sample_size=sample_size,
    )
    gates, decision, decision_reason = build_gate_table(gate_metrics, cfg)

    combined = {
        "schema_version": HARNESS_VERSION,
        "harness_version": HARNESS_VERSION,
        "strategy_id": STRATEGY_ID,
        "strategy_version": STRATEGY_VERSION,
        "preregistration_sha256": PREREGISTRATION_SHA256,
        "config_hash": cfg.config_hash(),
        "repository_commit": current_git_commit(),
        "period": {
            "label": "development_validation",
            "start": development_output["period"]["start"],
            "end_exclusive": validation_output["period"]["end_exclusive"],
            "bars_processed": total_bars,
            "authorized_historical_period": True,
            "test_period_touched": False,
            "quarantine_touched": False,
        },
        "source_period_decisions": {
            "development": development_output["decision"],
            "validation": validation_output["decision"],
        },
        "candidate": {
            "initial_equity": fmt(cfg.initial_equity),
            "final_equity": str(combined_final),
            "net_pnl_sum": str(q(pooled_net_sum)),
            "net_return": candidate_return,
            "trade_count": len(combined_trades),
            "development_trade_count": len(dev_trades),
            "validation_trade_count": len(val_trades),
            "trades": [dict(asdict(trade)) for trade in combined_trades],
            "mark_to_market_curve": combined_curve,
        },
        "daily_equity_curve": combined_daily,
        "ledger_audit": {
            "ok": integrity_ok and pooled_reconciles,
            "source_ledgers_ok": integrity_ok,
            "pooled_monetary_reconciles": pooled_reconciles,
            "validation_trade_money_scale_factor": str(factor),
            "validation_errors": validation_output["ledger_audit"]["base"]["errors"],
            "note": (
                "Source-period ledgers remain authoritative for fills/fees. "
                "Pooled validation monetary fields are scaled by development "
                "ending equity / initial equity solely for combined sample "
                "statistics; prices, quantities, and R ratios are unchanged."
            ),
        },
        "gap_stop_report": {
            "development": development_output["gap_stop_report"],
            "validation": validation_output["gap_stop_report"],
            "note": "combined gap report is the sum of the two source period reports",
            "gap_through_stop_count": (
                development_output["gap_stop_report"]["gap_through_stop_count"]
                + validation_output["gap_stop_report"]["gap_through_stop_count"]
            ),
        },
        "statistics": {
            "trade": stats,
            "portfolio_bootstraps": portfolio,
            "daily_return_count": len(returns),
            "max_drawdown": drawdown,
            "folds": folds,
            "risk_limits_ok": risk_ok,
            "scenario_summaries": {
                name: {"net_return": scenario_returns[name]} for name in COST_ORDER
            },
            "cost_sensitivity": {
                "net_returns": scenario_returns,
                "optimistic_ge_base": scenario_returns["optimistic"] >= scenario_returns["base"],
                "base_ge_conservative": scenario_returns["base"]
                >= scenario_returns["conservative"],
                "monotonic_non_increasing": cost_monotonic,
            },
        },
        "regime_analysis": {
            "by_calendar_half_year": half_year_trade_report(combined_trades),
            "period_context_reports": {
                "development": development_output.get("regime_analysis"),
                "validation": validation_output.get("regime_analysis"),
            },
            "note": (
                "Combined half-year report uses entry date; trend/volatility "
                "context reports are retained from each source period because "
                "combined artifacts do not re-read candles."
            ),
        },
        "benchmarks": {
            "definition": (
                "combined benchmarks chain development and validation period "
                "returns from the two frozen artifacts"
            ),
            "cash": {"total_return": cash_return},
            "buy_and_hold_full": {"total_return": full_buy_and_hold_return},
            "buy_and_hold_risk_matched": {"total_return": exposure_matched_return},
            "buy_and_hold_exposure_matched": {"total_return": exposure_matched_return},
        },
        "gate_metrics": asdict(gate_metrics),
        "gates": [gate.to_dict() for gate in gates],
        "decision": decision,
        "decision_reason": decision_reason,
    }
    return copy.deepcopy(combined)


def run_authorized_evaluation(
    *,
    period: str,
    config: EvaluationConfig | None = None,
    cost_scenario_name: str = "base",
) -> dict[str, Any]:
    """Future Stage 3AT entry point; explicit period required, forbidden rejected."""
    cfg = config or FROZEN_CONFIG
    cfg.validate()
    # Reject forbidden periods before any file or hash access.
    start, end_exclusive = assert_period_authorized(period)
    candles = load_authorized_candles(period=period, config=cfg)
    if candles[0].open_time != start:
        raise ValueError("loaded candles do not start at the authorized boundary")
    if candles[-1].open_time + H4 != end_exclusive:
        raise ValueError("loaded candles do not end at the authorized boundary")
    return evaluate_candles(
        candles,
        period_label=period,
        config=cfg,
        cost_scenario_name=cost_scenario_name,
    )


def run_authorized_development_and_validation(
    *, config: EvaluationConfig | None = None
) -> dict[str, Any]:
    """Future explicitly named two-period entry point; no default all-period fallback."""
    cfg = config or FROZEN_CONFIG
    cfg.validate()
    development = run_authorized_evaluation(period="development", config=cfg)
    validation = run_authorized_evaluation(period="validation", config=cfg)
    combined = combine_period_results(development, validation, config=cfg)
    return {
        "development": development,
        "validation": validation,
        "combined": combined,
    }


def reproducibility_manifest(config: EvaluationConfig | None = None) -> dict[str, Any]:
    cfg = config or FROZEN_CONFIG
    cfg.validate()
    verify_candidate_contract()
    return {
        "stage": "3AS",
        "harness_version": HARNESS_VERSION,
        "statistics_method_version": STATISTICS_METHOD_VERSION,
        "benchmark_method_version": BENCHMARK_METHOD_VERSION,
        "frozen_specification": {
            "preregistration_path": "docs/research/stage3ap/preregistration.json",
            "preregistration_sha256": PREREGISTRATION_SHA256,
            "selected_strategy_spec_path": "docs/STAGE3AP_SELECTED_STRATEGY_SPEC.md",
            "evaluation_design_path": "docs/STAGE3AP_PREREGISTRATION.md",
        },
        "candidate": {
            "strategy_id": STRATEGY_ID,
            "strategy_version": STRATEGY_VERSION,
            "stage3aq_implementation_commit": STAGE3AQ_IMPLEMENTATION_COMMIT,
            "stage3aq_audit_correction_commits": list(STAGE3AQ_AUDIT_CORRECTION_COMMITS),
            "stage3ar_test_commits": list(STAGE3AR_TEST_COMMITS),
            "stage3ar_audit_commit": STAGE3AR_AUDIT_COMMIT,
            "implementation_module": SOURCE_PATHS["stage3aq_candidate"],
        },
        "evaluation_config": cfg.canonical_dict(),
        "evaluation_config_hash": cfg.config_hash(),
        "dataset": {
            "path": DATASET_PATH,
            "expected_sha256": DATASET_SHA256,
            "expected_fingerprint": DATASET_FINGERPRINT,
            "expected_total_bars": DATASET_TOTAL_BARS,
            "metadata": dataset_metadata(),
            "historical_rows_loaded_in_stage3as": False,
        },
        "splits": {
            name: {
                "start": start.isoformat(),
                "end_exclusive": end.isoformat(),
                "authorized_for_evaluation": name in AUTHORIZED_PERIODS,
            }
            for name, (start, end) in SPLITS.items()
        },
        "authorized_periods": sorted(AUTHORIZED_PERIODS),
        "forbidden_periods": sorted(FORBIDDEN_PERIODS),
        "cost_scenarios_bp_per_side": FROZEN_COST_SCENARIOS,
        "source_sha256": source_hashes(),
        "runtime": {
            "workers": cfg.workers,
            "ram_target_gb": cfg.ram_target_gb,
            "ram_hard_limit_gb": cfg.ram_hard_limit_gb,
            "docker_build_required": False,
        },
        "authorization": {
            "historical_evaluation_authorized_in_stage3as": False,
            "test_period_access_implemented": False,
            "quarantine_access_implemented": False,
            "explicit_period_selection_required": True,
            "default_all_period_fallback_exists": False,
            "no_historical_performance_evaluation_performed": True,
        },
        "repository_commit": current_git_commit(),
    }
