"""Read-only catalog of existing research thresholds and assumptions.

Stage 3J does not adopt, relax, or invent a universal threshold. These entries
let a hypothesis cite an existing project fact with its original label intact.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from app.schemas.hypothesis import Criterion, CriterionDirection

ThresholdStatus = Literal[
    "owner_declared", "project_choice", "assumption", "planning_reference"
]


@dataclass(frozen=True)
class ThresholdReference:
    key: str
    metric_path: str
    value: Decimal
    direction: CriterionDirection
    unit: str
    status: ThresholdStatus
    source: str
    note: str


THRESHOLD_REFERENCES: tuple[ThresholdReference, ...] = (
    ThresholdReference(
        key="owner_mme_r",
        metric_path="trades.expectancy",
        value=Decimal("0.10"),
        direction="min",
        unit="R",
        status="owner_declared",
        source="docs/research/stage2o/STAGE2O_OWNER_RESPONSE_RECORD.md",
        note="Owner-declared minimum net effect; not a universal threshold.",
    ),
    ThresholdReference(
        key="alpha",
        metric_path="statistics.alpha",
        value=Decimal("0.05"),
        direction="max",
        unit="fraction",
        status="owner_declared",
        source="docs/research/stage2n/OWNER_DECISION_RESOLUTION_RECORD.md",
        note="Two-sided alpha for hierarchical co-primary testing.",
    ),
    ThresholdReference(
        key="power",
        metric_path="statistics.power",
        value=Decimal("0.80"),
        direction="min",
        unit="fraction",
        status="owner_declared",
        source="docs/research/stage2n/OWNER_DECISION_RESOLUTION_RECORD.md",
        note="Target power for the declared MME.",
    ),
    ThresholdReference(
        key="research_max_drawdown",
        metric_path="performance.max_drawdown",
        value=Decimal("0.15"),
        direction="max",
        unit="fraction",
        status="owner_declared",
        source="docs/research/stage2o/STAGE2O_OWNER_RESPONSE_RECORD.md",
        note="Research-leg only; not a real-capital authorization.",
    ),
    ThresholdReference(
        key="per_trade_loss_r",
        metric_path="tail_risk.worst_trade_r",
        value=Decimal("1.00"),
        direction="max",
        unit="R",
        status="owner_declared",
        source="docs/research/stage2o/STAGE2O_OWNER_RESPONSE_RECORD.md",
        note="Loss cap as a positive magnitude; research leg only.",
    ),
    ThresholdReference(
        key="cvar95_r",
        metric_path="tail_risk.cvar_r",
        value=Decimal("0.50"),
        direction="max",
        unit="R",
        status="owner_declared",
        source="docs/research/stage2o/STAGE2O_OWNER_RESPONSE_RECORD.md",
        note="Tail limit as a positive magnitude; research leg only.",
    ),
    ThresholdReference(
        key="notional_cap",
        metric_path="risk.max_notional",
        value=Decimal("2500"),
        direction="max",
        unit="USDT",
        status="owner_declared",
        source="docs/research/stage2o/STAGE2O_OWNER_RESPONSE_RECORD.md",
        note="Research-leg sizing cap; supports no frequency claim.",
    ),
    ThresholdReference(
        key="cost_r_gate",
        metric_path="sensitivity.cost_r",
        value=Decimal("0.20"),
        direction="max",
        unit="R",
        status="project_choice",
        source="docs/research/stage2zc/STAGE2ZC_COST_ASSUMPTION_RECORD.md",
        note="Frozen project threshold, not owner-derived economic sufficiency.",
    ),
    ThresholdReference(
        key="round_trip_cost_proxy_bp",
        metric_path="cost.round_trip_bp",
        value=Decimal("26"),
        direction="max",
        unit="bp",
        status="assumption",
        source="docs/research/stage2zc/STAGE2ZC_COST_ASSUMPTION_RECORD.md",
        note="Unmeasured Binance proxy; explicitly not a Nobitex measurement.",
    ),
    ThresholdReference(
        key="opportunity_floor",
        metric_path="sample.opportunities",
        value=Decimal("150"),
        direction="min",
        unit="opportunities",
        status="project_choice",
        source="docs/research/stage2m/STATISTICAL_SUFFICIENCY_FRAMEWORK.md",
        note="Stage 2C project choice; not a statistical standard; do not inherit.",
    ),
    ThresholdReference(
        key="planning_reference_349",
        metric_path="sample.independent_observations",
        value=Decimal("349"),
        direction="min",
        unit="observations",
        status="planning_reference",
        source="docs/research/stage2m/STATISTICAL_SUFFICIENCY_FRAMEWORK.md",
        note="Independence-based planning reference; not a requirement.",
    ),
)


def references_for_metric(metric_path: str) -> tuple[ThresholdReference, ...]:
    return tuple(item for item in THRESHOLD_REFERENCES if item.metric_path == metric_path)


def criterion_from_reference(
    key: str,
    *,
    rationale: str,
    status: Literal["proposed", "approved"] = "proposed",
    approval_reference: str | None = None,
) -> Criterion:
    """Create a clearly sourced criterion without changing the catalog."""
    reference = next((item for item in THRESHOLD_REFERENCES if item.key == key), None)
    if reference is None:
        raise ValueError(f"unknown threshold reference {key!r}")
    if status == "approved" and not approval_reference:
        raise ValueError("an approved referenced criterion needs an approval reference")
    return Criterion(
        name=reference.key,
        metric_path=reference.metric_path,
        direction=reference.direction,
        threshold=reference.value,
        unit=reference.unit,
        status=status,
        approval_reference=approval_reference,
        rationale=rationale,
        source=reference.source,
        decisive=False if reference.status == "planning_reference" else True,
    )
