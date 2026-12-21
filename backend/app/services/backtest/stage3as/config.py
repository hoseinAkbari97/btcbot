"""Frozen Stage 3AS evaluation configuration.

The values here are copied from the authoritative Stage 3AP preregistration
``a63a17f51c5ddd3c10c4380ba1fd61d13a2e03ba3a3358b5fdfc3922d995c484``.
No value may be relaxed at runtime.

Stage 3AW hardens the trust boundary: validation is performed by module-level
functions that first require an exact ``EvaluationConfig`` instance, never by
calling caller-overridable instance methods on a possibly forged subclass.
"""

from __future__ import annotations

import copy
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


class FrozenConfigurationError(ValueError):
    """Raised when an evaluation configuration differs from the frozen identity."""


FROZEN_INITIAL_EQUITY = Decimal("1000")
FROZEN_PRIMARY_COST_SCENARIO = "base"

# Authoritative Stage 3AS/Stage 3AP frozen configuration values.  The canonical
# identity is built from these explicit literals, never from dataclass defaults,
# so mutating class defaults cannot silently move the frozen baseline.
_FROZEN_CONFIG_FIELDS: dict[str, Any] = {
    "initial_equity": FROZEN_INITIAL_EQUITY,
    "default_cost_scenario": FROZEN_PRIMARY_COST_SCENARIO,
    "bootstrap_resamples": 10000,
    "bootstrap_seed": 20240101,
    "confidence_level": Decimal("0.95"),
    "block_days": 28,
    "block_sensitivity_days": (14, 28, 56),
    "sample_admissibility_min_total": 40,
    "sample_admissibility_min_validation": 15,
    "sample_pass_min_total": 60,
    "sample_pass_min_validation": 20,
    "sample_pass_min_entry_quarters": 8,
    "gross_edge_floor_bp": Decimal("96"),
    "gross_ci_floor_bp": Decimal("50"),
    "max_drawdown": Decimal("0.40"),
    "max_top1_gross_win_share": Decimal("0.50"),
    "stability_folds": 4,
    "min_non_negative_folds": 2,
    "max_fold_net_pnl_share": Decimal("0.75"),
    "workers": 1,
    "ram_target_gb": 4,
    "ram_hard_limit_gb": 6,
    "historical_evaluation_enabled": False,
    "test_period_authorization_enabled": False,
}


def _frozen_splits_dict() -> dict[str, dict[str, str]]:
    return {
        name: {"start": start.isoformat(), "end_exclusive": end.isoformat()}
        for name, (start, end) in SPLITS.items()
    }


def _frozen_canonical_dict() -> dict[str, Any]:
    data: dict[str, Any] = dict(_FROZEN_CONFIG_FIELDS)
    data["cost_scenarios_bp_per_side"] = copy.deepcopy(FROZEN_COST_SCENARIOS)
    data["splits"] = _frozen_splits_dict()
    data["authorized_periods"] = sorted(AUTHORIZED_PERIODS)
    data["forbidden_periods"] = sorted(FORBIDDEN_PERIODS)
    data["preregistration_sha256"] = PREREGISTRATION_SHA256
    return data


def _serialize_canonical(data: dict[str, Any]) -> str:
    return json.dumps(
        data,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )


_FROZEN_CANONICAL_JSON = _serialize_canonical(_frozen_canonical_dict())
FROZEN_CONFIG_HASH = hashlib.sha256(_FROZEN_CANONICAL_JSON.encode()).hexdigest()


def _require_exact_config_type(config: object) -> EvaluationConfig:
    # ``type(x) is ...`` never invokes a subclass property or ``__class__``.
    if type(config) is not EvaluationConfig:
        raise FrozenConfigurationError(
            "evaluation configuration must be an exact EvaluationConfig instance; "
            "subclasses and proxy objects are rejected"
        )
    return config


def _canonical_dict_for_exact_config(config: EvaluationConfig) -> dict[str, Any]:
    # Only called after ``_require_exact_config_type``.  Using ``asdict`` on the
    # exact dataclass avoids attacker-controlled attribute descriptors.
    data = asdict(config)
    data["cost_scenarios_bp_per_side"] = copy.deepcopy(FROZEN_COST_SCENARIOS)
    data["splits"] = _frozen_splits_dict()
    data["authorized_periods"] = sorted(AUTHORIZED_PERIODS)
    data["forbidden_periods"] = sorted(FORBIDDEN_PERIODS)
    data["preregistration_sha256"] = PREREGISTRATION_SHA256
    return data


def _validate_exact_config_fields(config: EvaluationConfig) -> None:
    if type(config.initial_equity) is not Decimal:
        raise FrozenConfigurationError("initial_equity must be a Decimal")
    if not config.initial_equity.is_finite() or config.initial_equity <= 0:
        raise FrozenConfigurationError("initial_equity must be finite and positive")
    if config.initial_equity != FROZEN_INITIAL_EQUITY:
        raise FrozenConfigurationError(
            f"initial_equity is frozen at {FROZEN_INITIAL_EQUITY} USDT; got {config.initial_equity}"
        )
    if (
        type(config.default_cost_scenario) is not str
        or config.default_cost_scenario not in COST_ORDER
    ):
        raise FrozenConfigurationError(
            f"unknown default cost scenario: {config.default_cost_scenario!r}"
        )
    if config.default_cost_scenario != FROZEN_PRIMARY_COST_SCENARIO:
        raise FrozenConfigurationError(
            "Stage 3AP primary cost scenario is frozen at "
            f"{FROZEN_PRIMARY_COST_SCENARIO!r}; got {config.default_cost_scenario!r}"
        )
    if type(config.bootstrap_resamples) is not int or config.bootstrap_resamples != 10000:
        raise FrozenConfigurationError("bootstrap resamples are frozen at 10000")
    if type(config.bootstrap_seed) is not int or config.bootstrap_seed != 20240101:
        raise FrozenConfigurationError("bootstrap seed is frozen at 20240101")
    if type(config.confidence_level) is not Decimal or config.confidence_level != Decimal("0.95"):
        raise FrozenConfigurationError("confidence level is frozen at 0.95")
    if type(config.block_days) is not int or config.block_days != 28:
        raise FrozenConfigurationError("primary block length is frozen at 28 days")
    sensitivity = config.block_sensitivity_days
    if type(sensitivity) is not tuple or any(type(day) is not int for day in sensitivity):
        raise FrozenConfigurationError("block sensitivity days are frozen at 14/28/56")
    if sensitivity != (14, 28, 56):
        raise FrozenConfigurationError("block sensitivity days are frozen at 14/28/56")
    if (
        type(config.sample_admissibility_min_total) is not int
        or config.sample_admissibility_min_total != 40
    ):
        raise FrozenConfigurationError("admissibility total-trade floor cannot change")
    if (
        type(config.sample_admissibility_min_validation) is not int
        or config.sample_admissibility_min_validation != 15
    ):
        raise FrozenConfigurationError("admissibility validation-trade floor cannot change")
    if type(config.sample_pass_min_total) is not int or config.sample_pass_min_total != 60:
        raise FrozenConfigurationError("PASS total-trade floor cannot change")
    if (
        type(config.sample_pass_min_validation) is not int
        or config.sample_pass_min_validation != 20
    ):
        raise FrozenConfigurationError("PASS validation-trade floor cannot change")
    if (
        type(config.sample_pass_min_entry_quarters) is not int
        or config.sample_pass_min_entry_quarters != 8
    ):
        raise FrozenConfigurationError("PASS entry-quarter floor cannot change")
    if type(config.gross_edge_floor_bp) is not Decimal or config.gross_edge_floor_bp != Decimal(
        "96"
    ):
        raise FrozenConfigurationError("gross edge floor is frozen at 96 bp")
    if type(config.gross_ci_floor_bp) is not Decimal or config.gross_ci_floor_bp != Decimal("50"):
        raise FrozenConfigurationError("gross CI floor is frozen at 50 bp")
    if type(config.max_drawdown) is not Decimal or config.max_drawdown != Decimal("0.40"):
        raise FrozenConfigurationError("maximum drawdown threshold is frozen at 40%")
    if type(config.max_top1_gross_win_share) is not Decimal or (
        config.max_top1_gross_win_share != Decimal("0.50")
    ):
        raise FrozenConfigurationError("top-1 concentration limit is frozen at 50%")
    if type(config.stability_folds) is not int or config.stability_folds != 4:
        raise FrozenConfigurationError("stability folds are frozen at 4")
    if type(config.min_non_negative_folds) is not int or config.min_non_negative_folds != 2:
        raise FrozenConfigurationError("minimum non-negative folds is frozen at 2")
    if type(config.max_fold_net_pnl_share) is not Decimal or (
        config.max_fold_net_pnl_share != Decimal("0.75")
    ):
        raise FrozenConfigurationError("maximum fold net P&L share is frozen at 75%")
    if type(config.workers) is not int or config.workers != 1:
        raise FrozenConfigurationError("Stage 3AS harness is single-worker only")
    if type(config.ram_target_gb) is not int or type(config.ram_hard_limit_gb) is not int:
        raise FrozenConfigurationError("RAM limits must be integers")
    if config.ram_target_gb > 4 or config.ram_hard_limit_gb > 6:
        raise FrozenConfigurationError("RAM limits exceed Stage 3AS ceilings")
    if config.ram_target_gb > config.ram_hard_limit_gb:
        raise FrozenConfigurationError("RAM target exceeds hard limit")
    if type(config.historical_evaluation_enabled) is not bool or (
        config.historical_evaluation_enabled
    ):
        raise FrozenConfigurationError("Stage 3AS does not enable historical evaluation")
    if type(config.test_period_authorization_enabled) is not bool or (
        config.test_period_authorization_enabled
    ):
        raise FrozenConfigurationError("test-period authorization is forbidden")


def validate_config(config: EvaluationConfig | None = None) -> EvaluationConfig:
    """Validate and return an exact frozen ``EvaluationConfig`` instance.

    The check is deliberately a module-level function.  Calling
    ``config.validate()`` on a forged subclass can execute the subclass's
    override; public trust boundaries never do that.
    """

    cfg = FROZEN_CONFIG if config is None else config
    exact = _require_exact_config_type(cfg)
    _validate_exact_config_fields(exact)
    observed_json = _serialize_canonical(_canonical_dict_for_exact_config(exact))
    observed_hash = hashlib.sha256(observed_json.encode()).hexdigest()
    if observed_json != _FROZEN_CANONICAL_JSON or observed_hash != FROZEN_CONFIG_HASH:
        raise FrozenConfigurationError(
            "evaluation configuration does not match the frozen Stage 3AP "
            f"identity: expected config hash {FROZEN_CONFIG_HASH}, got "
            f"{observed_hash}; rebuild the exact frozen configuration"
        )
    return exact


def canonical_dict_for_config(config: EvaluationConfig | None = None) -> dict[str, Any]:
    exact = validate_config(config)
    return _canonical_dict_for_exact_config(exact)


def canonical_json_for_config(config: EvaluationConfig | None = None) -> str:
    exact = validate_config(config)
    return _serialize_canonical(_canonical_dict_for_exact_config(exact))


def config_hash_for_config(config: EvaluationConfig | None = None) -> str:
    return hashlib.sha256(canonical_json_for_config(config).encode()).hexdigest()


def artifact_config_dict(config: EvaluationConfig | None = None) -> dict[str, Any]:
    """Return the complete, JSON-friendly embedded configuration for an artifact.

    The canonical hash identity is unchanged (``FROZEN_CONFIG_HASH``); this
    representation includes every frozen field plus authorization metadata so
    downstream combination can validate the complete actual configuration.
    """

    exact = validate_config(config)
    canonical = _canonical_dict_for_exact_config(exact)
    artifact = copy.deepcopy(canonical)
    for name in (
        "initial_equity",
        "confidence_level",
        "gross_edge_floor_bp",
        "gross_ci_floor_bp",
        "max_drawdown",
        "max_top1_gross_win_share",
        "max_fold_net_pnl_share",
    ):
        value = canonical[name]
        artifact[name] = f"{value:.6f}" if name == "initial_equity" else str(value)
    artifact["block_sensitivity_days"] = list(canonical["block_sensitivity_days"])
    artifact["splits"] = {
        name: {
            "start": start.isoformat(),
            "end_exclusive": end.isoformat(),
            "authorized": name in AUTHORIZED_PERIODS,
        }
        for name, (start, end) in SPLITS.items()
    }
    return artifact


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
        # Direct calls on the frozen object remain supported.  Public entry
        # points use ``validate_config`` so an overridden method is never
        # trusted.
        validate_config(self)

    def canonical_dict(self) -> dict[str, Any]:
        exact = _require_exact_config_type(self)
        return _canonical_dict_for_exact_config(exact)

    def canonical_json(self) -> str:
        return _serialize_canonical(self.canonical_dict())

    def config_hash(self) -> str:
        return hashlib.sha256(self.canonical_json().encode()).hexdigest()


# Build the frozen configuration and its identity from explicit literals.  The
# defaults are not trusted as the frozen source of truth; if a class default
# drifts from the frozen field map, FROZEN_CONFIG fails validation at import.
FROZEN_CONFIG = EvaluationConfig(**_FROZEN_CONFIG_FIELDS)
validate_config(FROZEN_CONFIG)
if _serialize_canonical(_canonical_dict_for_exact_config(FROZEN_CONFIG)) != _FROZEN_CANONICAL_JSON:
    raise RuntimeError("frozen evaluation configuration canonical mismatch")
if FROZEN_CONFIG.config_hash() != FROZEN_CONFIG_HASH:
    raise RuntimeError("frozen evaluation configuration hash mismatch")
