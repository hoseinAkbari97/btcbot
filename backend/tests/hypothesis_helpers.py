"""Synthetic Stage 3J fixtures.

Every value here is fabricated for tests only and must never be presented as
research evidence.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

HYPOTHESIS_PAYLOAD: dict[str, Any] = {
    "title": "Synthetic liquidity continuation",
    "statement": (
        "Synthetic fixture: continuation after deep liquidity persists over the "
        "observed development sample."
    ),
    "market": "spot",
    "instrument_scope": "SYNTHETIC/USDT",
    "timeframe": "5m",
    "regime_condition": "synthetic regime filter",
    "expected_behavior": "Synthetic positive expectancy after costs.",
    "mechanism": "Synthetic mechanism for framework testing only.",
    "expected_holding_period": "1 synthetic bar",
    "entry_assumptions": "Synthetic entry on fixture signal.",
    "exit_assumptions": "Synthetic fixed-hold exit.",
    "expected_direction": "positive",
    "expected_performance": "Synthetic positive net expectancy.",
    "cost_assumptions": "Synthetic 26 bp proxy assumption.",
    "risk_assumptions": "Synthetic 1R per-trade loss cap.",
    "supporting_observations": "None; synthetic fixture.",
    "known_counterarguments": "All facts are synthetic.",
    "failure_conditions": "Negative synthetic expectancy.",
    "research_family": "synthetic_family",
    "criteria": [
        {
            "name": "mme_r",
            "metric_path": "trades.expectancy",
            "direction": "min",
            "threshold": "0.10",
            "unit": "R",
            "status": "approved",
            "approval_reference": "synthetic-owner-reference",
            "rationale": "Synthetic approved criterion for lifecycle tests.",
            "source": "synthetic fixture",
            "decisive": True,
        },
        {
            "name": "opportunity_floor",
            "metric_path": "sample.opportunities",
            "direction": "min",
            "threshold": "150",
            "unit": "opportunities",
            "status": "proposed",
            "rationale": "Synthetic proposed criterion must stay descriptive.",
            "source": "synthetic fixture",
            "decisive": True,
        },
    ],
    "alternative_explanations": [
        {
            "kind": "confounder",
            "description": "Synthetic selection effect.",
            "distinguishing_experiment": "Synthetic pre-registered rerun.",
        }
    ],
    "selection_disclosure": {
        "variants_tested": 1,
        "selected_after_inspection": False,
        "validation_used_for_selection": False,
        "oos_partition_exposed": False,
        "note": "synthetic fixture",
    },
    "created_at": datetime(2026, 11, 29, tzinfo=UTC).isoformat(),
}


def synthetic_report(*, expectancy: float = 0.12, trades: int = 200) -> dict[str, Any]:
    """Return a fabricated evaluation report with the persisted report shape."""
    return {
        "report_version": "3g.0",
        "method_version": "3d.1",
        "config": {},
        "config_fingerprint": "c" * 64,
        "input_fingerprint": "i" * 64,
        "generated_at": None,
        "provenance": {"run": {"run_id": "synthetic-run"}},
        "performance": {"net_return_on_capital": 0.02, "max_drawdown": -0.05},
        "trades": {
            "trades": trades,
            "expectancy": expectancy,
            "profit_factor": 1.2,
        },
        "tail_risk": {"cvar_r": -0.3, "worst_trade_r": -0.8},
        "sensitivity": {"break_even_multiplier": 1.8},
        "simulation": None,
        "segments": None,
        "evidence": {"level": "descriptive"},
        "ledger": {},
        "reconciliation": {"status": "passed"},
        "warnings": [],
    }
