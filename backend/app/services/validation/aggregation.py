"""Transparent fold aggregation; no robustness score and no pooled inference.

Ratios are never averaged into a headline number. The aggregate exposes each
fold, dispersion across folds, and explicitly withholds pooling when folds are
failed, unverified, overlapping, or not configuration-identical.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import pairwise
from statistics import median
from typing import cast

from app.models.validation import ValidationFoldRecord


@dataclass(frozen=True)
class FoldSummary:
    """One fold's reported facts, or an explicit unavailable placeholder."""

    fold_index: int
    role: str
    execution_status: str
    verification_status: str
    net_return: float | None
    trade_count: int | None
    wins: int | None
    losses: int | None
    net_pnl: float | None
    max_drawdown: float | None
    expectancy: float | None
    profit_factor: float | None
    cost_break_even_multiplier: float | None
    evidence_level: str | None
    warnings: tuple[str, ...]

    def as_dict(self) -> dict[str, object]:
        return {
            "fold_index": self.fold_index,
            "role": self.role,
            "execution_status": self.execution_status,
            "verification_status": self.verification_status,
            "net_return_on_capital": self.net_return,
            "trade_count": self.trade_count,
            "wins": self.wins,
            "losses": self.losses,
            "net_pnl": self.net_pnl,
            "max_drawdown": self.max_drawdown,
            "expectancy": self.expectancy,
            "profit_factor": self.profit_factor,
            "cost_break_even_multiplier": self.cost_break_even_multiplier,
            "evidence_level": self.evidence_level,
            "warnings": list(self.warnings),
        }


@dataclass(frozen=True)
class PooledTradeStats:
    """Sums across folds only when pooling is defensible; still descriptive."""

    trade_count: int
    wins: int
    losses: int
    net_pnl: float

    def as_dict(self) -> dict[str, object]:
        return {
            "trade_count": self.trade_count,
            "wins": self.wins,
            "losses": self.losses,
            "net_pnl": self.net_pnl,
            "interpretation": "descriptive sum only; not evidence of robustness",
        }


@dataclass(frozen=True)
class FoldAggregation:
    total_folds: int
    executed_folds: int
    failed_folds: int
    unavailable_folds: int
    unverified_folds: int
    per_fold: tuple[FoldSummary, ...]
    net_return_min: float | None
    net_return_median: float | None
    net_return_max: float | None
    net_return_dispersion: float | None
    worst_fold_index: int | None
    median_fold_index: int | None
    pooled: PooledTradeStats | None
    pooling_blockers: tuple[str, ...]

    def as_dict(self) -> dict[str, object]:
        return {
            "total_folds": self.total_folds,
            "executed_folds": self.executed_folds,
            "failed_folds": self.failed_folds,
            "unavailable_folds": self.unavailable_folds,
            "unverified_folds": self.unverified_folds,
            "per_fold": [item.as_dict() for item in self.per_fold],
            "net_return_min": self.net_return_min,
            "net_return_median": self.net_return_median,
            "net_return_max": self.net_return_max,
            "net_return_dispersion": self.net_return_dispersion,
            "worst_fold_index": self.worst_fold_index,
            "median_fold_index": self.median_fold_index,
            "pooled_trade_stats": self.pooled.as_dict() if self.pooled else None,
            "pooling_blockers": list(self.pooling_blockers),
            "limitations": (
                "per-fold dispersion is descriptive, not evidence of future performance",
                "integrity verification is not strategy validity or profitability",
                "no single robustness score is computed",
            ),
        }


def _number(value: object) -> float | None:
    return value if isinstance(value, int | float) and not isinstance(value, bool) else None


def _integer(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


_ROLE_ORDER = ("development", "test", "validation", "oos")


def _role(fold: ValidationFoldRecord) -> str:
    partitions = fold.partition.get("partitions", [fold.partition])
    roles = [str(item.get("role", "")) for item in partitions]
    if roles and all(role in _ROLE_ORDER for role in roles):
        return max(roles, key=lambda role: _ROLE_ORDER.index(role))
    return "unknown"


def fold_summary(
    fold: ValidationFoldRecord, report: Mapping[str, object] | None
) -> FoldSummary:
    """Extract reported facts without inventing values for missing folds."""
    performance = report.get("performance", {}) if report else {}
    trades = report.get("trades", {}) if report else {}
    sensitivity = report.get("sensitivity", {}) if report else {}
    evidence = report.get("evidence", {}) if report else {}
    performance = performance if isinstance(performance, dict) else {}
    trades = trades if isinstance(trades, dict) else {}
    sensitivity = sensitivity if isinstance(sensitivity, dict) else {}
    evidence = evidence if isinstance(evidence, dict) else {}
    raw_warnings = report.get("warnings", []) if report else []
    warnings = tuple(
        str(item) for item in cast(Sequence[object], raw_warnings)
    )

    return FoldSummary(
        fold_index=fold.fold_index,
        role=_role(fold),
        execution_status=fold.execution_status,
        verification_status=fold.verification_status,
        net_return=_number(performance.get("net_return_on_capital")),
        trade_count=_integer(trades.get("trades")),
        wins=_integer(trades.get("wins")),
        losses=_integer(trades.get("losses")),
        net_pnl=_number(trades.get("net_pnl")),
        max_drawdown=_number(performance.get("max_drawdown")),
        expectancy=_number(trades.get("expectancy")),
        profit_factor=_number(trades.get("profit_factor")),
        cost_break_even_multiplier=_number(
            sensitivity.get("break_even_multiplier")
        ),
        evidence_level=(
            str(evidence["level"]) if isinstance(evidence.get("level"), str) else None
        ),
        warnings=warnings,
    )


def _pooled(
    folds: Sequence[ValidationFoldRecord],
    summaries: Sequence[FoldSummary],
) -> tuple[PooledTradeStats | None, tuple[str, ...]]:
    blockers: list[str] = []
    if any(item.execution_status != "completed" for item in summaries):
        blockers.append("at least one fold did not complete")
    if any(item.verification_status != "verified" for item in summaries):
        blockers.append("at least one fold is not fully verified")
    if any(
        item.trade_count is None
        or item.wins is None
        or item.losses is None
        or item.net_pnl is None
        for item in summaries
    ):
        blockers.append("at least one fold has no trade statistics")
    identities = {
        (
            item.strategy_name,
            item.configuration_fingerprint,
            item.dataset_fingerprint,
            item.plan_fingerprint,
        )
        for item in folds
    }
    if len(identities) != 1:
        blockers.append("fold identities are not identical")
    windows: list[tuple[str, str, str]] = []
    for fold in folds:
        partitions = fold.partition.get("partitions", [fold.partition])
        for item in partitions:
            windows.append(
                (
                    str(item.get("role", "")),
                    str(item.get("start", "")),
                    str(item.get("end", "")),
                )
            )
    windows.sort(key=lambda item: str(item[1]))
    for left, right in pairwise(windows):
        if left[2] > right[1]:
            blockers.append("fold windows overlap")
            break
    if blockers:
        return None, tuple(blockers)
    return (
        PooledTradeStats(
            trade_count=sum(item.trade_count or 0 for item in summaries),
            wins=sum(item.wins or 0 for item in summaries),
            losses=sum(item.losses or 0 for item in summaries),
            net_pnl=sum(item.net_pnl or 0.0 for item in summaries),
        ),
        (),
    )


def aggregate_folds(
    folds: Sequence[ValidationFoldRecord],
    reports: Mapping[str, Mapping[str, object]],
) -> FoldAggregation:
    """Aggregate folds with explicit failure visibility and no ratio averaging."""
    summaries = tuple(fold_summary(item, reports.get(item.report_id or "")) for item in folds)
    executed = [item for item in summaries if item.execution_status == "completed"]
    returns = [item.net_return for item in executed if item.net_return is not None]
    pooled, blockers = _pooled(folds, summaries)

    worst_index = None
    median_index = None
    if returns:
        worst = min(returns)
        worst_index = next(
            item.fold_index for item in executed if item.net_return == worst
        )
        middle = median(returns)
        median_index = min(
            (item for item in executed if item.net_return is not None),
            key=lambda item: abs(item.net_return - middle),  # type: ignore[operator]
        ).fold_index

    return FoldAggregation(
        total_folds=len(folds),
        executed_folds=len(executed),
        failed_folds=sum(1 for item in summaries if item.execution_status == "failed"),
        unavailable_folds=sum(
            1 for item in summaries if item.execution_status == "not_authorized"
        ),
        unverified_folds=sum(
            1 for item in summaries if item.verification_status != "verified"
        ),
        per_fold=summaries,
        net_return_min=min(returns) if returns else None,
        net_return_median=median(returns) if returns else None,
        net_return_max=max(returns) if returns else None,
        net_return_dispersion=(max(returns) - min(returns)) if returns else None,
        worst_fold_index=worst_index,
        median_fold_index=median_index,
        pooled=pooled,
        pooling_blockers=blockers,
    )
