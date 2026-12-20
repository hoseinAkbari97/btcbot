"""Stage 3AS isolated evaluation harness package.

Research-only.  Not connected to production, DEMO, LIVE, database, or Docker.
"""

from app.services.backtest.stage3aq import PREREGISTRATION_SHA256
from app.services.backtest.stage3as.config import (
    AUTHORIZED_PERIODS,
    COST_ORDER,
    DATASET_FINGERPRINT,
    DATASET_PATH,
    DATASET_SHA256,
    DATASET_TOTAL_BARS,
    FORBIDDEN_PERIODS,
    FROZEN_CONFIG,
    FROZEN_CONFIG_HASH,
    FROZEN_COST_SCENARIOS,
    HARNESS_VERSION,
    SPLITS,
    EvaluationConfig,
)
from app.services.backtest.stage3as.data import (
    assert_candles_authorized,
    assert_period_authorized,
    assert_range_authorized,
    dataset_metadata,
    load_authorized_candles,
    validate_evaluation_candles,
)
from app.services.backtest.stage3as.execution import (
    FrozenCandidateAdapter,
    verify_candidate_contract,
)
from app.services.backtest.stage3as.gates import GateMetrics, GateResult, build_gate_table
from app.services.backtest.stage3as.harness import (
    SampleSize,
    combine_period_results,
    evaluate_candles,
    reproducibility_manifest,
    run_authorized_development_and_validation,
    run_authorized_evaluation,
    source_hashes,
)
from app.services.backtest.stage3as.metrics import (
    cluster_bootstrap_ci,
    daily_equity_curve,
    daily_returns,
    fold_statistics,
    gap_stop_report,
    ledger_integrity,
    max_drawdown,
    portfolio_bootstraps,
    stationary_block_bootstrap_ci,
    trade_statistics,
)

__all__ = [
    "AUTHORIZED_PERIODS",
    "COST_ORDER",
    "DATASET_FINGERPRINT",
    "DATASET_PATH",
    "DATASET_SHA256",
    "DATASET_TOTAL_BARS",
    "FORBIDDEN_PERIODS",
    "FROZEN_CONFIG",
    "FROZEN_CONFIG_HASH",
    "FROZEN_COST_SCENARIOS",
    "HARNESS_VERSION",
    "PREREGISTRATION_SHA256",
    "SPLITS",
    "EvaluationConfig",
    "FrozenCandidateAdapter",
    "GateMetrics",
    "GateResult",
    "SampleSize",
    "assert_candles_authorized",
    "assert_period_authorized",
    "assert_range_authorized",
    "build_gate_table",
    "cluster_bootstrap_ci",
    "combine_period_results",
    "daily_equity_curve",
    "daily_returns",
    "dataset_metadata",
    "evaluate_candles",
    "fold_statistics",
    "gap_stop_report",
    "ledger_integrity",
    "load_authorized_candles",
    "max_drawdown",
    "portfolio_bootstraps",
    "reproducibility_manifest",
    "run_authorized_development_and_validation",
    "run_authorized_evaluation",
    "source_hashes",
    "stationary_block_bootstrap_ci",
    "trade_statistics",
    "validate_evaluation_candles",
    "verify_candidate_contract",
]
