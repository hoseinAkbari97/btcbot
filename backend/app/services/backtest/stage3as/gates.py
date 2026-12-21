"""Machine-readable Stage 3AP gate table and decision logic for Stage 3AS."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Literal

from .config import EvaluationConfig, validate_config

GateStatus = Literal["PASS", "FAIL", "INCONCLUSIVE"]


@dataclass(frozen=True)
class GateResult:
    gate_id: str
    description: str
    required_threshold: str
    observed_value: Any
    status: GateStatus
    explanation: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class GateMetrics:
    trade_count: int | None
    validation_trade_count: int | None
    entry_quarter_count: int | None
    gross_expectancy_bp: float | None
    gross_expectancy_ci_low_bp: float | None
    net_expectancy_r: float | None
    net_expectancy_ci_low_r: float | None
    net_expectancy_ci_high_r: float | None
    portfolio_block_mean: float | None
    portfolio_block_ci_low: float | None
    portfolio_block_ci_high: float | None
    net_return_optimistic: float | None
    net_return_base: float | None
    net_return_conservative: float | None
    max_drawdown: float | None
    candidate_return: float | None
    cash_return: float | None
    exposure_matched_return: float | None
    top1_gross_win_share: float | None
    top3_gross_win_share: float | None
    ex_top3_gross_win_share: float | None
    ex_top3_net_pnl: str | None
    stability_pass: bool | None
    non_negative_fold_count: int | None
    max_fold_net_pnl_share: float | None
    cost_monotonic: bool | None
    risk_limits_ok: bool | None
    accounting_and_timing_integrity_ok: bool | None


def _sign(value: float) -> str:
    if value > 0:
        return "positive"
    if value < 0:
        return "negative"
    return "zero"


def _significance(mean: float, low: float | None, high: float | None) -> str:
    if low is not None and low > 0:
        return "significant_positive"
    if high is not None and high < 0:
        return "significant_negative"
    return "not_significant"


def _format_number(value: float | None) -> str:
    return "null" if value is None else f"{value:.6f}"


def build_gate_table(
    metrics: GateMetrics, config: EvaluationConfig
) -> tuple[list[GateResult], str, str]:
    # Gate thresholds are part of the frozen configuration identity.  Validate
    # here as well so direct calls cannot use a modified config to relax G2 or
    # any economic threshold.
    validate_config(config)
    gates: list[GateResult] = []

    # G1 — data integrity and no-lookahead audit.
    g1_observed = metrics.accounting_and_timing_integrity_ok
    if g1_observed is None:
        g1 = GateResult(
            "G1",
            "Data integrity and no-lookahead audit pass",
            "observed is true",
            None,
            "INCONCLUSIVE",
            "Timing/lookahead integrity evidence is missing.",
        )
    elif g1_observed:
        g1 = GateResult(
            "G1",
            "Data integrity and no-lookahead audit pass",
            "observed is true",
            True,
            "PASS",
            "Authorization, schema validation, timestamp ordering, entry latency, "
            "and execution chronology checks passed.",
        )
    else:
        g1 = GateResult(
            "G1",
            "Data integrity and no-lookahead audit pass",
            "observed is true",
            False,
            "FAIL",
            "One or more data integrity, timing, or no-lookahead invariants failed.",
        )
    gates.append(g1)

    # G2 — sample-size floors (never FAIL, always INCONCLUSIVE when unmet).
    g2_observed = {
        "total_dev_val_trades": metrics.trade_count,
        "validation_trades": metrics.validation_trade_count,
        "entry_quarters": metrics.entry_quarter_count,
    }
    if (
        metrics.trade_count is None
        or metrics.validation_trade_count is None
        or metrics.entry_quarter_count is None
    ):
        g2 = GateResult(
            "G2",
            "Sample size: >=60 total dev+val trades, >=20 validation trades, >=8 entry quarters",
            "total>=60 and validation>=20 and entry_quarters>=8",
            g2_observed,
            "INCONCLUSIVE",
            "Combined development+validation sample context is incomplete; "
            "the preregistered sample floor cannot be certified.",
        )
    elif (
        metrics.trade_count < config.sample_admissibility_min_total
        or metrics.validation_trade_count < config.sample_admissibility_min_validation
    ):
        g2 = GateResult(
            "G2",
            "Sample size: >=60 total dev+val trades, >=20 validation trades, >=8 entry quarters",
            "total>=60 and validation>=20 and entry_quarters>=8",
            g2_observed,
            "INCONCLUSIVE",
            "Below admissibility: total<40 or validation<15.",
        )
    elif (
        metrics.trade_count < config.sample_pass_min_total
        or metrics.validation_trade_count < config.sample_pass_min_validation
        or metrics.entry_quarter_count < config.sample_pass_min_entry_quarters
    ):
        g2 = GateResult(
            "G2",
            "Sample size: >=60 total dev+val trades, >=20 validation trades, >=8 entry quarters",
            "total>=60 and validation>=20 and entry_quarters>=8",
            g2_observed,
            "INCONCLUSIVE",
            "Admissible but below PASS floor: 40-59 total, 15-19 validation, "
            "or fewer than 8 entry quarters.",
        )
    else:
        g2 = GateResult(
            "G2",
            "Sample size: >=60 total dev+val trades, >=20 validation trades, >=8 entry quarters",
            "total>=60 and validation>=20 and entry_quarters>=8",
            g2_observed,
            "PASS",
            "Sample-size floors met.",
        )
    gates.append(g2)

    # G3 — gross expectancy point estimate.
    g3_value = metrics.gross_expectancy_bp
    g3_status: GateStatus
    if g3_value is None:
        g3_status = "INCONCLUSIVE"
        g3_explanation = "Gross expectancy is unavailable."
    elif g3_value >= float(config.gross_edge_floor_bp):
        g3_status = "PASS"
        g3_explanation = "Gross expectancy point estimate meets or exceeds 96 bp."
    else:
        g3_status = "FAIL"
        g3_explanation = "Gross expectancy point estimate is below 96 bp."
    gates.append(
        GateResult(
            "G3",
            "Gross expectancy point estimate >= 96 bp per round trip",
            ">= 96 bp",
            g3_value,
            g3_status,
            g3_explanation,
        )
    )

    # G4 — gross expectancy lower 95% CI.
    g4_value = metrics.gross_expectancy_ci_low_bp
    g4_status: GateStatus
    if g4_value is None:
        g4_status = "INCONCLUSIVE"
        g4_explanation = "Gross lower confidence bound is unavailable."
    elif g4_value > float(config.gross_ci_floor_bp):
        g4_status = "PASS"
        g4_explanation = "Gross lower 95% confidence bound is strictly above 50 bp."
    else:
        g4_status = "FAIL"
        g4_explanation = "Gross lower 95% confidence bound is not strictly above 50 bp."
    gates.append(
        GateResult(
            "G4",
            "Gross expectancy lower 95% confidence bound > 50 bp",
            "> 50 bp",
            g4_value,
            g4_status,
            g4_explanation,
        )
    )

    # G5 — base net expectancy point estimate and lower CI.
    g5_mean = metrics.net_expectancy_r
    g5_low = metrics.net_expectancy_ci_low_r
    g5_observed = {"net_expectancy_r": g5_mean, "net_expectancy_ci_low_r": g5_low}
    g5_status: GateStatus
    if g5_mean is None or g5_low is None:
        g5_status = "INCONCLUSIVE"
        g5_explanation = "Base net expectancy or confidence bound is unavailable."
    elif g5_mean > 0 and g5_low > 0:
        g5_status = "PASS"
        g5_explanation = "Base net expectancy and its lower 95% confidence bound are both > 0."
    else:
        g5_status = "FAIL"
        g5_explanation = "Base net expectancy or its lower 95% confidence bound is not > 0."
    gates.append(
        GateResult(
            "G5",
            "Net expectancy > 0 and lower 95% CI > 0 at base cost",
            "mean > 0 R and lower CI > 0 R",
            g5_observed,
            g5_status,
            g5_explanation,
        )
    )

    # G6 — base and conservative net return.
    g6_base = metrics.net_return_base
    g6_cons = metrics.net_return_conservative
    g6_observed = {"base": g6_base, "conservative": g6_cons}
    g6_status: GateStatus
    if g6_base is None or g6_cons is None:
        g6_status = "INCONCLUSIVE"
        g6_explanation = "Base or conservative net return is unavailable."
    elif g6_base > 0 and g6_cons > 0:
        g6_status = "PASS"
        g6_explanation = "Net return is positive at both base and conservative costs."
    else:
        g6_status = "FAIL"
        g6_explanation = "Net return is not positive at both base and conservative costs."
    gates.append(
        GateResult(
            "G6",
            "Net return > 0 at base and conservative costs",
            "base>0 and conservative>0",
            g6_observed,
            g6_status,
            g6_explanation,
        )
    )

    # G7 — drawdown.
    g7_value = metrics.max_drawdown
    g7_status: GateStatus
    if g7_value is None:
        g7_status = "INCONCLUSIVE"
        g7_explanation = "Drawdown is unavailable."
    elif g7_value <= float(config.max_drawdown):
        g7_status = "PASS"
        g7_explanation = "Maximum drawdown is at or below 40%."
    else:
        g7_status = "FAIL"
        g7_explanation = "Maximum drawdown exceeds 40%."
    gates.append(
        GateResult(
            "G7",
            "Maximum drawdown <= 40%",
            "<= 0.40",
            g7_value,
            g7_status,
            g7_explanation,
        )
    )

    # G8 — exposure, risk, position, direction, leverage limits.
    g8_value = metrics.risk_limits_ok
    g8_status: GateStatus
    if g8_value is None:
        g8_status = "INCONCLUSIVE"
        g8_explanation = "Risk-limit evidence is unavailable."
    elif g8_value:
        g8_status = "PASS"
        g8_explanation = (
            "Exposure <= 50% of signal equity, entry risk <= 1%, one position, "
            "long-only, and no leverage verified from the ledger."
        )
    else:
        g8_status = "FAIL"
        g8_explanation = "One or more frozen risk or position limits failed."
    gates.append(
        GateResult(
            "G8",
            "Exposure <= 50% of signal equity, risk/trade <= 1%, one position, "
            "long-only, no leverage",
            "all risk limits true",
            g8_value,
            g8_status,
            g8_explanation,
        )
    )

    # G9 — benchmarks.
    g9_observed = {
        "candidate_net_return": metrics.candidate_return,
        "cash_return": metrics.cash_return,
        "buy_and_hold_exposure_matched_net_return": metrics.exposure_matched_return,
    }
    g9_status: GateStatus
    if (
        metrics.candidate_return is None
        or metrics.cash_return is None
        or metrics.exposure_matched_return is None
    ):
        g9_status = "INCONCLUSIVE"
        g9_explanation = "Benchmark comparison evidence is unavailable."
    elif (
        metrics.candidate_return > metrics.cash_return
        and metrics.candidate_return > metrics.exposure_matched_return
    ):
        g9_status = "PASS"
        g9_explanation = (
            "Candidate net return beats both cash and exposure-matched BTC "
            "buy-and-hold net of costs."
        )
    else:
        g9_status = "FAIL"
        g9_explanation = (
            "Candidate net return does not beat both cash and exposure-matched "
            "BTC buy-and-hold net of costs."
        )
    gates.append(
        GateResult(
            "G9",
            "Beats cash and exposure-matched BTC buy-and-hold net of costs",
            "candidate > cash and candidate > exposure-matched benchmark",
            g9_observed,
            g9_status,
            g9_explanation,
        )
    )

    # G10 — dependence robustness.
    block_mean = metrics.portfolio_block_mean
    block_low = metrics.portfolio_block_ci_low
    block_high = metrics.portfolio_block_ci_high
    cluster_mean = metrics.net_expectancy_r
    cluster_low = metrics.net_expectancy_ci_low_r
    cluster_high = metrics.net_expectancy_ci_high_r
    g10_observed: dict[str, Any] = {
        "block_mean": block_mean,
        "block_ci_low": block_low,
        "block_ci_high": block_high,
        "cluster_mean": cluster_mean,
        "cluster_ci_low": cluster_low,
        "cluster_ci_high": cluster_high,
    }
    g10_status: GateStatus
    if block_mean is None or block_low is None or cluster_mean is None or cluster_low is None:
        g10_status = "INCONCLUSIVE"
        g10_explanation = "Block or clustered bootstrap evidence is unavailable."
    else:
        block_sign = _sign(block_mean)
        cluster_sign = _sign(cluster_mean)
        block_significance = _significance(block_mean, block_low, block_high)
        cluster_significance = _significance(cluster_mean, cluster_low, cluster_high)
        agree = block_sign == cluster_sign and block_significance == cluster_significance
        if agree:
            g10_status = "PASS"
            g10_explanation = (
                "Block portfolio bootstrap and entry-quarter clustered bootstrap "
                "agree on sign and significance."
            )
        else:
            g10_status = "INCONCLUSIVE"
            g10_explanation = (
                "Block and episode-clustered bootstraps disagree on sign or "
                "significance; preregistration requires INCONCLUSIVE."
            )
        g10_observed["block_sign"] = block_sign
        g10_observed["cluster_sign"] = cluster_sign
        g10_observed["block_significance"] = block_significance
        g10_observed["cluster_significance"] = cluster_significance
        g10_observed["agree"] = agree
    gates.append(
        GateResult(
            "G10",
            "Block and episode-clustered bootstrap agree on sign and significance",
            "bootstrap sign and significance agree",
            g10_observed,
            g10_status,
            g10_explanation,
        )
    )

    # G11 — concentration.
    g11_value = metrics.top1_gross_win_share
    g11_observed = {
        "top1_gross_win_share": metrics.top1_gross_win_share,
        "top3_gross_win_share": metrics.top3_gross_win_share,
        "ex_top3_gross_win_share": metrics.ex_top3_gross_win_share,
        "ex_top3_net_pnl": metrics.ex_top3_net_pnl,
    }
    g11_status: GateStatus
    if g11_value is None:
        g11_status = "INCONCLUSIVE"
        g11_explanation = "No positive gross wins are available to measure concentration."
    elif g11_value <= float(config.max_top1_gross_win_share):
        g11_status = "PASS"
        g11_explanation = (
            "No single trade exceeds 50% of gross winning dollars; top-3 and ex-top-3 are reported."
        )
    else:
        g11_status = "FAIL"
        g11_explanation = "A single trade exceeds 50% of gross winning dollars."
    gates.append(
        GateResult(
            "G11",
            "No single trade > 50% of gross winning dollars; top-3 and ex-top-3 reported",
            "top1_gross_win_share <= 0.50",
            g11_observed,
            g11_status,
            g11_explanation,
        )
    )

    # G12 — fold stability.
    g12_value = metrics.stability_pass
    g12_observed = {
        "stability_pass": metrics.stability_pass,
        "non_negative_fold_count": metrics.non_negative_fold_count,
        "max_fold_net_pnl_share": metrics.max_fold_net_pnl_share,
    }
    g12_status: GateStatus
    if g12_value is None:
        g12_status = "INCONCLUSIVE"
        g12_explanation = "Fold stability evidence is unavailable."
    elif g12_value:
        g12_status = "PASS"
        g12_explanation = (
            "At least 2 of 4 folds are non-negative and no fold exceeds 75% of total net P&L."
        )
    else:
        g12_status = "FAIL"
        g12_explanation = (
            "Fewer than 2 folds are non-negative, total net P&L is not positive, "
            "or one fold exceeds 75% of total net P&L."
        )
    gates.append(
        GateResult(
            "G12",
            ">=2 of 4 folds non-negative and no fold > 75% of total net P&L",
            "non_negative_folds>=2 and max_fold_share<=0.75",
            g12_observed,
            g12_status,
            g12_explanation,
        )
    )

    # G13 — cost monotonicity.
    g13_value = metrics.cost_monotonic
    g13_observed = {
        "optimistic": metrics.net_return_optimistic,
        "base": metrics.net_return_base,
        "conservative": metrics.net_return_conservative,
    }
    g13_status: GateStatus
    if g13_value is None:
        g13_status = "INCONCLUSIVE"
        g13_explanation = "Cost-scenario returns are unavailable."
    elif g13_value:
        g13_status = "PASS"
        g13_explanation = "Net return is non-increasing optimistic >= base >= conservative."
    else:
        g13_status = "FAIL"
        g13_explanation = "Net return is not non-increasing as round-trip costs rise."
    gates.append(
        GateResult(
            "G13",
            "Net return non-increasing optimistic -> base -> conservative",
            "optimistic>=base>=conservative",
            g13_observed,
            g13_status,
            g13_explanation,
        )
    )

    # G14 — accounting/fill/fee/metric identities.
    g14_value = metrics.accounting_and_timing_integrity_ok
    g14_status: GateStatus
    if g14_value is None:
        g14_status = "INCONCLUSIVE"
        g14_explanation = "Accounting identity evidence is unavailable."
    elif g14_value:
        g14_status = "PASS"
        g14_explanation = (
            "Independent ledger audit reproduced accounting, fill, fee, and "
            "metric identities for every trade and equity row."
        )
    else:
        g14_status = "FAIL"
        g14_explanation = "One or more accounting or fill identities failed."
    gates.append(
        GateResult(
            "G14",
            "Independent audit reproduces accounting, fill, fee and metric identities",
            "all identities reproduce exactly",
            g14_value,
            g14_status,
            g14_explanation,
        )
    )

    by_id = {gate.gate_id: gate.status for gate in gates}
    if by_id["G1"] == "FAIL" or by_id["G14"] == "FAIL":
        decision = "FAIL"
        reason = "Critical data integrity, timing, or accounting identity gate failed."
    elif by_id["G2"] != "PASS":
        decision = "INCONCLUSIVE"
        reason = (
            "Preregistered sample-size floor is not met; insufficient sample is "
            "INCONCLUSIVE even if point estimates look favorable."
        )
    elif any(status == "FAIL" for status in by_id.values()):
        decision = "FAIL"
        failed = [gate_id for gate_id, status in by_id.items() if status == "FAIL"]
        reason = "At least one preregistered gate failed: " + ", ".join(failed)
    elif any(status == "INCONCLUSIVE" for status in by_id.values()):
        decision = "INCONCLUSIVE"
        inconclusive = [gate_id for gate_id, status in by_id.items() if status == "INCONCLUSIVE"]
        reason = "No hard gate failed, but evidence is inconclusive: " + ", ".join(inconclusive)
    else:
        decision = "PASS"
        reason = "All G1-G14 preregistered gates passed."
    return gates, decision, reason
