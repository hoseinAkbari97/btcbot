"""Frozen Stage 3AS evaluation configuration.

The values here are copied from the authoritative Stage 3AP preregistration
``a63a17f51c5ddd3c10c4380ba1fd61d13a2e03ba3a3358b5fdfc3922d995c484``.
No value may be relaxed at runtime.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from app.services.backtest.stage3aq import (
    BASE_COSTS,
    CONSERVATIVE_COSTS,
    OPTIMISTIC_COSTS,
    PREREGISTRATION_SHA256,
    STRATEGY_ID,
    STRATEGY_VERSION,
)

HARNESS_VERSION = "1.0.0"
STATISTICS_METHOD_VERSION = "1.0.0"
BENCHMARK_METHOD_VERSION = "1.0.0"

STAGE3AQ_IMPLEMENTATION_COMMIT = "f99bff43bee7906aaae047034a1a2745553fd0a6"
STAGE3AQ_AUDIT_CORRECTION_COMMITS = (
    "8d91f2fede5ffd4f8cbcb343e901e3bc882bdaba",
    "ed402ef0caf38aff981fa1af759eb1a71498a211",
)
STAGE3AR_TEST_COMMITS = (
    "b17f259c6c425593b17c781c70e756d81a043366",
    "fc5411fab792f340d7eaa1290f5717596a685907",
)
STAGE3AR_AUDIT_COMMIT = "b08516d5bfee9591f65fa395e4553abc65f514dc"

DATASET_PATH = "backend/data/datasets/BTCUSDT-4h-20210101-20260901.json"
DATASET_SHA256 = "35455c60128b536cfb44bdad0228655659aee0a916deda4f0a3eb30ccc24d0aa"
DATASET_FINGERPRINT = "eceb7971a62d7101"
DATASET_TOTAL_BARS = 12414
DATASET_EXPECTED_FIRST_OPEN = datetime(2021, 1, 1, tzinfo=UTC)
DATASET_EXPECTED_LAST_CLOSE = datetime(2026, 9, 1, tzinfo=UTC)

H4_INTERVAL_SECONDS = 4 * 60 * 60

SPLITS: dict[str, tuple[datetime, datetime]] = {
    "development": (
        datetime(2021, 1, 1, tzinfo=UTC),
        datetime(2023, 1, 1, tzinfo=UTC),
    ),
    "validation": (
        datetime(2023, 1, 1, tzinfo=UTC),
        datetime(2024, 1, 1, tzinfo=UTC),
    ),
    "quarantine": (
        datetime(2024, 1, 1, tzinfo=UTC),
        datetime(2024, 7, 1, tzinfo=UTC),
    ),
    "test_untouched": (
        datetime(2024, 7, 1, tzinfo=UTC),
        datetime(2026, 9, 1, tzinfo=UTC),
    ),
}
AUTHORIZED_PERIODS = frozenset({"development", "validation"})
FORBIDDEN_PERIODS = frozenset({"quarantine", "test_untouched"})
SYNTHETIC_PERIOD_LABEL = "synthetic"
EXPECTED_PERIOD_BARS = {"development": 4380, "validation": 2190}

# The cost scenarios are imported from the frozen Stage 3AQ candidate so the
# harness consumes exactly the same execution contract.  The values are also
# pinned here and checked at import time; the harness never lowers a cost.
FROZEN_COST_SCENARIOS: dict[str, dict[str, str]] = {
    "optimistic": {
        "fee_bp": "13",
        "half_spread_bp": "2",
        "slippage_bp": "2",
        "impact_bp": "0",
        "adverse_bp": "4",
        "round_trip_bp": "34",
    },
    "base": {
        "fee_bp": "13",
        "half_spread_bp": "5",
        "slippage_bp": "5",
        "impact_bp": "2",
        "adverse_bp": "12",
        "round_trip_bp": "50",
    },
    "conservative": {
        "fee_bp": "13",
        "half_spread_bp": "15",
        "slippage_bp": "15",
        "impact_bp": "5",
        "adverse_bp": "35",
        "round_trip_bp": "96",
    },
}
COST_ORDER = ("optimistic", "base", "conservative")


def _assert_frozen_candidate_contract() -> None:
    if STRATEGY_ID != "btcusdt_4h_trend_pullback_continuation_v1":
        raise RuntimeError("frozen strategy id mismatch")
    if STRATEGY_VERSION != "1.0.0":
        raise RuntimeError("frozen strategy version mismatch")
    if PREREGISTRATION_SHA256 != (
        "a63a17f51c5ddd3c10c4380ba1fd61d13a2e03ba3a3358b5fdfc3922d995c484"
    ):
        raise RuntimeError("frozen preregistration hash mismatch")
    actual = {
        "optimistic": OPTIMISTIC_COSTS,
        "base": BASE_COSTS,
        "conservative": CONSERVATIVE_COSTS,
    }
    for name in COST_ORDER:
        scenario = actual[name]
        expected = FROZEN_COST_SCENARIOS[name]
        observed = {
            "fee_bp": str(scenario.fee_bp),
            "half_spread_bp": str(scenario.half_spread_bp),
            "slippage_bp": str(scenario.slippage_bp),
            "impact_bp": str(scenario.impact_bp),
            "adverse_bp": str(scenario.half_spread_bp + scenario.slippage_bp + scenario.impact_bp),
            "round_trip_bp": str(scenario.round_trip_bp),
        }
        if observed != expected:
            raise RuntimeError(f"frozen cost scenario mismatch for {name}: {observed}")
        if scenario.name != name:
            raise RuntimeError(f"frozen cost scenario name mismatch: {scenario.name}")
    if set(actual) != set(COST_ORDER):
        raise RuntimeError("frozen cost scenario set mismatch")


_assert_frozen_candidate_contract()


@dataclass(frozen=True)
class EvaluationConfig:
    """All thresholds and deterministic settings for one evaluation."""

    initial_equity: Decimal = Decimal("1000")
    default_cost_scenario: str = "base"
    bootstrap_resamples: int = 10000
    bootstrap_seed: int = 20240101
    confidence_level: Decimal = Decimal("0.95")
    block_days: int = 28
    block_sensitivity_days: tuple[int, ...] = (14, 28, 56)
    sample_admissibility_min_total: int = 40
    sample_admissibility_min_validation: int = 15
    sample_pass_min_total: int = 60
    sample_pass_min_validation: int = 20
    sample_pass_min_entry_quarters: int = 8
    gross_edge_floor_bp: Decimal = Decimal("96")
    gross_ci_floor_bp: Decimal = Decimal("50")
    max_drawdown: Decimal = Decimal("0.40")
    max_top1_gross_win_share: Decimal = Decimal("0.50")
    stability_folds: int = 4
    min_non_negative_folds: int = 2
    max_fold_net_pnl_share: Decimal = Decimal("0.75")
    workers: int = 1
    ram_target_gb: int = 4
    ram_hard_limit_gb: int = 6
    historical_evaluation_enabled: bool = False
    test_period_authorization_enabled: bool = False

    def validate(self) -> None:
        if not self.initial_equity.is_finite() or self.initial_equity <= 0:
            raise ValueError("initial_equity must be finite and positive")
        if self.initial_equity != Decimal("1000"):
            raise ValueError("initial_equity is frozen at 1000 USDT")
        if self.default_cost_scenario not in COST_ORDER:
            raise ValueError("unknown default cost scenario")
        if self.default_cost_scenario != "base":
            raise ValueError("Stage 3AP primary cost scenario is frozen at 'base'")
        if self.bootstrap_resamples != 10000:
            raise ValueError("bootstrap resamples are frozen at 10000")
        if self.bootstrap_seed != 20240101:
            raise ValueError("bootstrap seed is frozen at 20240101")
        if self.confidence_level != Decimal("0.95"):
            raise ValueError("confidence level is frozen at 0.95")
        if self.block_days != 28:
            raise ValueError("primary block length is frozen at 28 days")
        if tuple(self.block_sensitivity_days) != (14, 28, 56):
            raise ValueError("block sensitivity days are frozen at 14/28/56")
        if self.sample_admissibility_min_total != 40:
            raise ValueError("admissibility total-trade floor cannot change")
        if self.sample_admissibility_min_validation != 15:
            raise ValueError("admissibility validation-trade floor cannot change")
        if self.sample_pass_min_total != 60:
            raise ValueError("PASS total-trade floor cannot change")
        if self.sample_pass_min_validation != 20:
            raise ValueError("PASS validation-trade floor cannot change")
        if self.sample_pass_min_entry_quarters != 8:
            raise ValueError("PASS entry-quarter floor cannot change")
        if self.gross_edge_floor_bp != Decimal("96"):
            raise ValueError("gross edge floor is frozen at 96 bp")
        if self.gross_ci_floor_bp != Decimal("50"):
            raise ValueError("gross CI floor is frozen at 50 bp")
        if self.max_drawdown != Decimal("0.40"):
            raise ValueError("maximum drawdown threshold is frozen at 40%")
        if self.max_top1_gross_win_share != Decimal("0.50"):
            raise ValueError("top-1 concentration limit is frozen at 50%")
        if self.stability_folds != 4:
            raise ValueError("stability folds are frozen at 4")
        if self.min_non_negative_folds != 2:
            raise ValueError("minimum non-negative folds is frozen at 2")
        if self.max_fold_net_pnl_share != Decimal("0.75"):
            raise ValueError("maximum fold net P&L share is frozen at 75%")
        if self.workers != 1:
            raise ValueError("Stage 3AS harness is single-worker only")
        if self.ram_target_gb > 4 or self.ram_hard_limit_gb > 6:
            raise ValueError("RAM limits exceed Stage 3AS ceilings")
        if self.ram_target_gb > self.ram_hard_limit_gb:
            raise ValueError("RAM target exceeds hard limit")
        if self.historical_evaluation_enabled:
            raise ValueError("Stage 3AS does not enable historical evaluation")
        if self.test_period_authorization_enabled:
            raise ValueError("test-period authorization is forbidden")
        if self.canonical_json() != _FROZEN_CANONICAL_JSON:
            raise ValueError(
                "evaluation configuration does not match the frozen Stage 3AP "
                "canonical identity; rebuild the exact frozen configuration"
            )

    def canonical_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["cost_scenarios_bp_per_side"] = FROZEN_COST_SCENARIOS
        data["splits"] = {
            name: {"start": start.isoformat(), "end_exclusive": end.isoformat()}
            for name, (start, end) in SPLITS.items()
        }
        data["authorized_periods"] = sorted(AUTHORIZED_PERIODS)
        data["forbidden_periods"] = sorted(FORBIDDEN_PERIODS)
        data["preregistration_sha256"] = PREREGISTRATION_SHA256
        return data

    def canonical_json(self) -> str:
        return json.dumps(
            self.canonical_dict(),
            sort_keys=True,
            separators=(",", ":"),
            default=str,
        )

    def config_hash(self) -> str:
        return hashlib.sha256(self.canonical_json().encode()).hexdigest()


# The canonical identity is generated from fresh class defaults and immutable
# module constants.  It is deliberately serialized once and compared as JSON so
# every field, nested tuple/list, and serialized Decimal form participates.
_FROZEN_CANONICAL_JSON = EvaluationConfig().canonical_json()
FROZEN_CONFIG_HASH = hashlib.sha256(_FROZEN_CANONICAL_JSON.encode()).hexdigest()

FROZEN_CONFIG = EvaluationConfig()
FROZEN_CONFIG.validate()
if FROZEN_CONFIG.config_hash() != FROZEN_CONFIG_HASH:
    raise RuntimeError("frozen evaluation configuration hash mismatch")

