"""Research-only Stage 3AM evaluation harness for the Stage 3AL candidate.

Stage 3AM audits and freezes the evaluation contract. It does not evaluate the
candidate on any historical development, validation, quarantine, or test data.
The tests use deterministic synthetic candles only.

The historical entry points are guarded so that:

* only ``development`` and ``validation`` can be loaded/evaluated;
* ``quarantine_2024h1_stage3ah_test`` and ``test_untouched`` are always refused;
* there is no test-period authorization mechanism in this version;
* the frozen Stage 3AL candidate is imported, never modified or registered.
"""

from __future__ import annotations

import copy
import math
import random
import subprocess
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_DOWN, Decimal
from pathlib import Path
from typing import Any

from app.schemas.market_data import CandleData
from app.services.backtest.costs import PRICE_QUANTUM, BacktestCosts, apply_slippage
from app.services.backtest.stage3al.btcusdt_4h_donchian_55_20 import (
    DATASET_FINGERPRINT,
    DATASET_SHA256,
    STRATEGY_ID,
    STRATEGY_VERSION,
    TEST_END,
    TEST_START,
    Config,
    file_sha256,
    load_candles,
    run_backtest,
)

HARNESS_VERSION = "1.0.0"
SPEC_VERSION = "1.0.0"
AMENDMENT_VERSION = "1.0.1"
STATISTICS_METHOD_VERSION = "1.0.0"
BENCHMARK_METHOD_VERSION = "1.0.0"
CANDIDATE_IMPLEMENTATION_COMMITS = ("6df5c79", "8e78904")
FROZEN_DATASET_BARS = 12414
BARS_PER_DAY_4H = 6

REPO_ROOT = Path(__file__).resolve().parents[5]
DEFAULT_DATASET_PATH = "backend/data/datasets/BTCUSDT-4h-20210101-20260901.json"
SOURCE_PATHS = {
    "candidate": "backend/app/services/backtest/stage3al/btcusdt_4h_donchian_55_20.py",
    "harness": "backend/app/services/backtest/stage3al/harness.py",
    "test": "backend/tests/test_stage3am_harness_audit.py",
    "machine_config": "docs/research/stage3al/stage3am_harness_config.json",
    "spec_v100": "docs/research/stage3aj/stage3aj_preregistration.json",
    "amendment_v101": (
        "docs/research/stage3aj/stage3aj_preregistration_v1_0_1_amendment.json"
    ),
}

SPLITS: dict[str, tuple[datetime, datetime]] = {
    "development": (
        datetime(2021, 1, 1, tzinfo=UTC),
        datetime(2023, 1, 1, tzinfo=UTC),
    ),
    "validation": (
        datetime(2023, 1, 1, tzinfo=UTC),
        datetime(2024, 1, 1, tzinfo=UTC),
    ),
    "quarantine_2024h1_stage3ah_test": (
        datetime(2024, 1, 1, tzinfo=UTC),
        datetime(2024, 7, 1, tzinfo=UTC),
    ),
    "test_untouched": (TEST_START, TEST_END),
}
AUTHORIZED_PERIODS = frozenset({"development", "validation"})
FORBIDDEN_PERIODS = frozenset({"quarantine_2024h1_stage3ah_test", "test_untouched"})

# Rates are per side. ``adverse_bp`` is the single combined price concession
# (half-spread + slippage + impact) used by the existing BacktestCosts mapping.
COST_SCENARIOS: dict[str, dict[str, Any]] = {
    "optimistic": {
        "fee_bp": 13,
        "half_spread_bp": 2,
        "slippage_bp": 2,
        "impact_bp": 0,
        "adverse_bp": 4,
        "per_side_bp": 17,
        "round_trip_bp": 34,
    },
    "base": {
        "fee_bp": 13,
        "half_spread_bp": 5,
        "slippage_bp": 5,
        "impact_bp": 2,
        "adverse_bp": 12,
        "per_side_bp": 25,
        "round_trip_bp": 50,
    },
    "conservative": {
        "fee_bp": 13,
        "half_spread_bp": 15,
        "slippage_bp": 15,
        "impact_bp": 5,
        "adverse_bp": 35,
        "per_side_bp": 48,
        "round_trip_bp": 96,
    },
}
COST_ORDER = ("optimistic", "base", "conservative")


@dataclass(frozen=True)
class HarnessConfig:
    dataset_path: str = DEFAULT_DATASET_PATH
    expected_sha256: str = DATASET_SHA256
    expected_fingerprint: str = DATASET_FINGERPRINT
    initial_equity: Decimal = Decimal("1000")
    candidate_config: Config = field(default_factory=Config)
    default_cost_scenario: str = "base"
    bootstrap_resamples: int = 10000
    bootstrap_seed: int = 20240101
    block_days: int = 28
    block_sensitivity_days: tuple[int, ...] = (14, 28, 56)
    min_trades_for_pass: int = 15
    min_dev_val_trades_for_pass: int = 25
    max_gross_drawdown: Decimal = Decimal("0.40")
    max_single_trade_profit_share: Decimal = Decimal("0.50")
    gross_edge_floor_bp: Decimal = Decimal("96")
    gross_ci_floor_bp: Decimal = Decimal("50")
    fold_count: int = 4
    min_positive_folds: int = 2
    max_fold_net_pnl_share: Decimal = Decimal("0.75")
    workers: int = 1
    ram_target_gb: int = 4
    ram_hard_limit_gb: int = 6

    def validate(self) -> None:
        self.candidate_config.validate()
        if self.candidate_config.allow_test_period:
            raise ValueError("harness config cannot allow test-period access")
        if self.default_cost_scenario not in COST_SCENARIOS:
            raise ValueError(f"unknown cost scenario: {self.default_cost_scenario}")
        if self.bootstrap_resamples < 1 or self.block_days < 1:
            raise ValueError("bootstrap settings must be positive")
        if self.block_days not in self.block_sensitivity_days:
            raise ValueError("primary block length must be in sensitivity set")
        if any(days < 1 for days in self.block_sensitivity_days):
            raise ValueError("block sensitivity days must be positive")
        if self.min_trades_for_pass < 1 or self.min_dev_val_trades_for_pass < 1:
            raise ValueError("sample-size thresholds must be positive")
        if self.min_trades_for_pass < 15 or self.min_dev_val_trades_for_pass < 25:
            raise ValueError("sample-size floor cannot be lowered")
        if self.gross_edge_floor_bp < Decimal("96"):
            raise ValueError("96 bp gross floor cannot be lowered")
        if self.gross_ci_floor_bp < Decimal("50"):
            raise ValueError("50 bp gross CI floor cannot be lowered")
        if self.max_gross_drawdown > Decimal("0.40"):
            raise ValueError("40% drawdown limit cannot be relaxed")
        if self.max_single_trade_profit_share > Decimal("0.50"):
            raise ValueError("50% concentration limit cannot be relaxed")
        if self.fold_count < 2 or self.min_positive_folds < 1:
            raise ValueError("fold settings must be positive")
        if self.min_positive_folds < 2:
            raise ValueError("stability floor cannot be lowered")
        if self.max_fold_net_pnl_share > Decimal("0.75"):
            raise ValueError("75% fold concentration limit cannot be relaxed")
        if self.workers != 1:
            raise ValueError("Stage 3AM harness is single-worker only")
        if self.ram_target_gb > self.ram_hard_limit_gb:
            raise ValueError("RAM target exceeds hard limit")


def current_git_commit() -> str | None:
    """Best-effort repository commit hash for output provenance."""
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=REPO_ROOT,
            capture_output=True,
            check=True,
            text=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return result.stdout.strip() or None


def resolve_dataset_path(path: str) -> Path:
    candidate = Path(path)
    if candidate.is_absolute():
        return candidate
    repo_candidate = REPO_ROOT / candidate
    return repo_candidate if repo_candidate.exists() else candidate


def resolve_repo_path(path: str) -> Path:
    candidate = Path(path)
    return candidate if candidate.is_absolute() else REPO_ROOT / candidate


def source_hashes() -> dict[str, str]:
    """SHA-256 of every frozen input that affects an evaluation."""
    return {name: file_sha256(resolve_repo_path(path)) for name, path in SOURCE_PATHS.items()}


def assert_pinned_dataset(config: HarnessConfig) -> None:
    expected = (REPO_ROOT / DEFAULT_DATASET_PATH).resolve()
    actual = resolve_dataset_path(config.dataset_path).resolve()
    if actual != expected:
        raise ValueError("historical evaluations require the pinned dataset path")
    if config.expected_sha256 != DATASET_SHA256:
        raise ValueError("historical evaluations require the pinned dataset SHA-256")
    if config.expected_fingerprint != DATASET_FINGERPRINT:
        raise ValueError("historical evaluations require the pinned dataset fingerprint")


def _overlaps(
    a_start: datetime, a_end: datetime, b_start: datetime, b_end: datetime
) -> bool:
    return a_start < b_end and b_start < a_end


def assert_period_authorized(period: str) -> tuple[datetime, datetime]:
    if period in FORBIDDEN_PERIODS:
        raise ValueError(f"period is forbidden in Stage 3AM harness: {period}")
    if period not in AUTHORIZED_PERIODS:
        raise ValueError(f"unknown/unauthorized period: {period}")
    return SPLITS[period]


def assert_range_authorized(start: datetime, end_exclusive: datetime) -> None:
    if start.tzinfo is None or end_exclusive.tzinfo is None:
        raise ValueError("timestamps must be UTC-aware")
    if end_exclusive <= start:
        raise ValueError("end_exclusive must be after start")
    for name in sorted(FORBIDDEN_PERIODS):
        split_start, split_end = SPLITS[name]
        if _overlaps(start, end_exclusive, split_start, split_end):
            raise ValueError(f"range overlaps forbidden period {name}")
    dev_start, _ = SPLITS["development"]
    _, val_end = SPLITS["validation"]
    if start < dev_start or end_exclusive > val_end:
        raise ValueError("range outside authorized development/validation envelope")


def assert_candles_authorized(
    candles: list[CandleData], *, period_label: str = "synthetic"
) -> None:
    """Reject forbidden calendar coverage even if a label claims synthetic."""
    if not candles:
        raise ValueError("evaluation requires candles")
    if period_label in FORBIDDEN_PERIODS:
        raise ValueError(f"period is forbidden in Stage 3AM harness: {period_label}")
    start = candles[0].open_time
    end_exclusive = candles[-1].open_time + timedelta(hours=4)
    for name in sorted(FORBIDDEN_PERIODS):
        split_start, split_end = SPLITS[name]
        if _overlaps(start, end_exclusive, split_start, split_end):
            raise ValueError(f"candles overlap forbidden period {name}")
    if period_label in SPLITS:
        assert_range_authorized(start, end_exclusive)
    if any(TEST_START <= c.open_time < TEST_END for c in candles):
        raise ValueError("test period touched but harness forbids it")


def costs_from_scenario(name: str) -> BacktestCosts:
    if name not in COST_SCENARIOS:
        raise ValueError(f"unknown cost scenario: {name}")
    scenario = COST_SCENARIOS[name]
    return BacktestCosts(
        fee_rate=Decimal(scenario["fee_bp"]) / Decimal("10000"),
        spread_rate=Decimal(scenario["adverse_bp"]) / Decimal("10000"),
        slippage_rate=Decimal("0"),
        latency_bars=1,
    )


def load_authorized_candles(
    *, period: str, config: HarnessConfig | None = None
) -> list[CandleData]:
    """Load only development/validation candles from the pinned dataset."""
    cfg = config or HarnessConfig()
    cfg.validate()
    start, end_exclusive = assert_period_authorized(period)
    assert_pinned_dataset(cfg)
    return load_candles(
        resolve_dataset_path(cfg.dataset_path),
        expected_sha256=cfg.expected_sha256,
        allow_test_period=False,
        start=start,
        end_exclusive=end_exclusive,
    )


def _q(value: Decimal) -> Decimal:
    return value.quantize(PRICE_QUANTUM)


def _dec(value: object) -> Decimal:
    return value if isinstance(value, Decimal) else Decimal(str(value))


def _fmt(value: Decimal) -> str:
    return str(_q(value))


def _clamp(value: int, low: int, high: int) -> int:
    return max(low, min(value, high))


def _percentile(sorted_values: list[float], quantile: float) -> float:
    if not sorted_values:
        return math.nan
    idx = (len(sorted_values) - 1) * quantile
    lower = math.floor(idx)
    upper = math.ceil(idx)
    if lower == upper:
        return sorted_values[lower]
    weight = idx - lower
    return sorted_values[lower] * (1 - weight) + sorted_values[upper] * weight


def stationary_block_bootstrap_ci(
    values: list[float],
    *,
    block_length: int,
    resamples: int,
    seed: int,
) -> dict[str, float | None]:
    """Deterministic two-sided 95% CI for a mean using a stationary bootstrap."""
    if not values:
        return {"mean": None, "low": None, "high": None}
    mean = sum(values) / len(values)
    if len(values) < 2 or block_length < 1 or resamples < 1:
        return {"mean": mean, "low": mean, "high": mean}
    rng = random.Random(seed)
    n = len(values)
    effective_block = _clamp(block_length, 1, n)
    max_length = max(effective_block * 3, 1)
    means: list[float] = []
    for _ in range(resamples):
        sample: list[float] = []
        while len(sample) < n:
            start = rng.randrange(n)
            length = 1
            while length < max_length and rng.random() > 1 / effective_block:
                length += 1
            for offset in range(length):
                sample.append(values[(start + offset) % n])
                if len(sample) == n:
                    break
        means.append(sum(sample) / n)
    means.sort()
    return {
        "mean": mean,
        "low": _percentile(means, 0.025),
        "high": _percentile(means, 0.975),
    }


def cluster_bootstrap_ci(
    values: list[float],
    clusters: list[str],
    *,
    resamples: int,
    seed: int,
) -> dict[str, float | None]:
    """Deterministic two-sided 95% CI for a mean with cluster resampling."""
    if not values or len(values) != len(clusters):
        return {"mean": None, "low": None, "high": None}
    mean = sum(values) / len(values)
    groups: dict[str, list[float]] = defaultdict(list)
    for value, cluster in zip(values, clusters, strict=True):
        groups[cluster].append(value)
    keys = sorted(groups)
    if len(keys) < 2 or resamples < 1:
        return {"mean": mean, "low": mean, "high": mean}
    rng = random.Random(seed)
    means: list[float] = []
    for _ in range(resamples):
        sample: list[float] = []
        for _key in range(len(keys)):
            sample.extend(groups[keys[rng.randrange(len(keys))]])
        means.append(sum(sample) / len(sample))
    means.sort()
    return {
        "mean": mean,
        "low": _percentile(means, 0.025),
        "high": _percentile(means, 0.975),
    }


def _trade_cluster(trade: Any) -> str:
    stamp = datetime.fromisoformat(str(trade.entry_time))
    return f"{stamp.year:04d}-Q{(stamp.month - 1) // 3 + 1}"


def build_equity_curve(result: Any, candles: list[CandleData]) -> list[dict[str, Any]]:
    """Per-bar marked-to-market equity: realized plus unrealized P&L."""
    initial = _dec(result.initial_equity)
    exits: dict[int, list[Any]] = defaultdict(list)
    for trade in result.trades:
        exits[trade.exit_bar_index].append(trade)
    realized = Decimal("0")
    active: Any = None
    curve: list[dict[str, Any]] = []
    for index, bar in enumerate(candles):
        for trade in exits.get(index, []):
            realized += _dec(trade.net_pnl)
        if active is not None and active.exit_bar_index <= index:
            active = None
        if active is None:
            for trade in result.trades:
                if trade.entry_bar_index == index and trade.exit_bar_index > index:
                    active = trade
                    break
        equity = initial + realized
        if active is not None:
            size = _dec(active.size)
            entry_fill = _dec(active.entry_fill)
            entry_fee = _dec(active.entry_fee)
            equity += size * (bar.close - entry_fill) - entry_fee
        curve.append({"time": bar.open_time.isoformat(), "equity": _fmt(equity)})
    if curve and _dec(curve[-1]["equity"]) != _dec(result.final_equity):
        curve[-1] = {
            "time": candles[-1].open_time.isoformat(),
            "equity": _fmt(_dec(result.final_equity)),
        }
    return curve


def daily_equity_curve(curve: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Last mark of each UTC day, the input to the stationary block bootstrap."""
    by_day: dict[date, dict[str, Any]] = {}
    for point in curve:
        stamp = datetime.fromisoformat(str(point["time"]))
        by_day[stamp.date()] = {
            "date": stamp.date().isoformat(),
            "equity": point["equity"],
        }
    return [by_day[key] for key in sorted(by_day)]


def _returns(curve: list[dict[str, Any]]) -> list[float]:
    values = [_dec(point["equity"]) for point in curve]
    return [
        float((values[i] - values[i - 1]) / values[i - 1])
        for i in range(1, len(values))
        if values[i - 1] > 0
    ]


def max_drawdown(curve: list[dict[str, Any]]) -> float:
    """Positive drawdown fraction, including initial equity and liquidation."""
    if not curve:
        return math.nan
    peak = _dec(curve[0]["equity"])
    worst = Decimal("0")
    for point in curve:
        equity = _dec(point["equity"])
        if equity > peak:
            peak = equity
        if peak > 0:
            worst = max(worst, (peak - equity) / peak)
    return float(worst)


def benchmark_cash(
    *, initial_equity: Decimal, candles: list[CandleData]
) -> dict[str, Any]:
    return {
        "name": "cash",
        "exposure_fraction": 0.0,
        "initial_equity": _fmt(initial_equity),
        "final_equity": _fmt(initial_equity),
        "total_return": 0.0,
        "max_drawdown": 0.0,
        "cost_total": "0.000000",
        "start": candles[0].open_time.isoformat(),
        "end": candles[-1].open_time.isoformat(),
    }


def candidate_capital_utilization(result: Any) -> Decimal:
    """Bar-weighted deployed notional / initial equity, capped at 1.0."""
    if result.bars_processed <= 0:
        return Decimal("0")
    deployed = Decimal("0")
    for trade in result.trades:
        bars = max(1, trade.exit_bar_index - trade.entry_bar_index + 1)
        deployed += _dec(trade.notional) * Decimal(bars)
    equity = _dec(result.initial_equity)
    if equity <= 0:
        return Decimal("0")
    utilization = deployed / (equity * Decimal(result.bars_processed))
    return min(Decimal("1"), utilization)


def benchmark_buy_and_hold(
    *,
    candles: list[CandleData],
    costs: BacktestCosts,
    initial_equity: Decimal,
    exposure_fraction: Decimal,
    name: str,
) -> dict[str, Any]:
    """Long-only spot B&H with next-open entry and final-close liquidation."""
    if not candles:
        raise ValueError("benchmark requires candles")
    if exposure_fraction < 0 or exposure_fraction > 1:
        raise ValueError("exposure_fraction must be within [0, 1]")
    raw_entry = candles[0].open
    entry_fill = apply_slippage(raw_entry, "buy", costs)
    allocated = initial_equity * exposure_fraction
    size = (allocated / (entry_fill * (Decimal("1") + costs.fee_rate))).quantize(
        PRICE_QUANTUM, rounding=ROUND_DOWN
    )
    entry_notional = size * entry_fill
    entry_fee = entry_notional * costs.fee_rate
    cash = initial_equity - entry_notional - entry_fee
    raw_exit = candles[-1].close
    exit_fill = apply_slippage(raw_exit, "sell", costs)
    exit_notional = size * exit_fill
    exit_fee = exit_notional * costs.fee_rate
    final_equity = cash + exit_notional - exit_fee
    gross = size * (raw_exit - raw_entry)
    adverse_cost = size * ((entry_fill - raw_entry) + (raw_exit - exit_fill))
    return {
        "name": name,
        "exposure_fraction": float(exposure_fraction),
        "initial_equity": _fmt(initial_equity),
        "final_equity": _fmt(final_equity),
        "gross_pnl": _fmt(gross),
        "cost_total": _fmt(entry_fee + exit_fee + adverse_cost),
        "total_return": float(final_equity / initial_equity - Decimal("1")),
        "entry_fill": _fmt(entry_fill),
        "exit_fill": _fmt(exit_fill),
        "size": _fmt(size),
        "start": candles[0].open_time.isoformat(),
        "end": candles[-1].open_time.isoformat(),
    }


def _raw_exit_price(trade: Any, candles: list[CandleData]) -> Decimal:
    bar = candles[trade.exit_bar_index]
    if trade.exit_reason == "stop_loss":
        stop = _dec(trade.stop_price)
        return bar.open if bar.open <= stop else stop
    if trade.exit_reason == "channel_exit":
        return bar.open
    return bar.close


def trade_cost_decomposition(
    trade: Any, candles: list[CandleData], costs: BacktestCosts
) -> tuple[Decimal, Decimal, Decimal]:
    """Return (gross before all costs, explicit fees, adverse price concession).

    The frozen Stage 3AL ``gross_pnl`` is derived from already-adverse fills.
    The harness reconstructs the preregistered before-cost gross from the raw
    bar prices without changing the frozen implementation.
    """
    size = _dec(trade.size)
    entry_fill = _dec(trade.entry_fill)
    exit_fill = _dec(trade.exit_fill)
    raw_entry = candles[trade.entry_bar_index].open
    raw_exit = _raw_exit_price(trade, candles)
    adverse = size * ((entry_fill - raw_entry) + (raw_exit - exit_fill))
    fees = _dec(trade.entry_fee) + _dec(trade.exit_fee)
    gross_before_costs = _dec(trade.net_pnl) + fees + adverse
    return gross_before_costs, fees, adverse


def trade_statistics(
    result: Any,
    *,
    config: HarnessConfig,
    candles: list[CandleData] | None = None,
    costs: BacktestCosts | None = None,
) -> dict[str, Any]:
    trades = result.trades if hasattr(result, "trades") else result
    if not trades:
        return {
            "trade_count": 0,
            "gross_expectancy_bp": None,
            "gross_expectancy_ci_low_bp": None,
            "gross_expectancy_ci_high_bp": None,
            "net_expectancy_r": None,
            "net_expectancy_ci_low_r": None,
            "net_expectancy_ci_high_r": None,
            "profit_concentration": None,
            "top3_gross_win_share": None,
            "ex_top3_gross_win_share": None,
            "win_rate": None,
            "total_cost": "0.000000",
            "total_gross_pnl_before_costs": "0.000000",
            "total_fee_cost": "0.000000",
            "total_adverse_cost": "0.000000",
        }
    gross_bp: list[float] = []
    net_r: list[float] = []
    clusters: list[str] = []
    net_pnls: list[Decimal] = []
    gross_wins: list[Decimal] = []
    total_fees = Decimal("0")
    total_adverse = Decimal("0")
    total_modeled_cost = Decimal("0")
    total_gross = Decimal("0")
    for trade in trades:
        if candles is not None and costs is not None:
            gross, fees, adverse = trade_cost_decomposition(trade, candles, costs)
        else:
            gross = _dec(trade.gross_pnl)
            fees = _dec(trade.total_cost)
            adverse = Decimal("0")
        notional = _dec(trade.notional)
        planned_risk = _dec(trade.planned_risk_amount)
        gross_bp.append(float(gross / notional * Decimal("10000")) if notional else math.nan)
        net_r.append(
            float(_dec(trade.net_pnl) / planned_risk) if planned_risk > 0 else 0.0
        )
        clusters.append(_trade_cluster(trade))
        net_pnls.append(_dec(trade.net_pnl))
        if gross > 0:
            gross_wins.append(gross)
        total_gross += gross
        total_fees += fees
        total_adverse += adverse
        total_modeled_cost += fees + adverse
    gross_ci = cluster_bootstrap_ci(
        gross_bp,
        clusters,
        resamples=config.bootstrap_resamples,
        seed=config.bootstrap_seed,
    )
    net_ci = cluster_bootstrap_ci(
        net_r,
        clusters,
        resamples=config.bootstrap_resamples,
        seed=config.bootstrap_seed,
    )
    gross_win_total = sum(gross_wins, Decimal("0"))
    ranked_wins = sorted(gross_wins, reverse=True)
    top3 = sum(ranked_wins[:3], Decimal("0"))
    concentration = None
    top3_share = None
    ex_top3_share = None
    if gross_win_total > 0:
        concentration = float(max(ranked_wins) / gross_win_total)
        top3_share = float(top3 / gross_win_total)
        ex_top3_share = float((gross_win_total - top3) / gross_win_total)
    wins = sum((1 for pnl in net_pnls if pnl > 0), 0)
    return {
        "trade_count": len(trades),
        "gross_expectancy_bp": gross_ci["mean"],
        "gross_expectancy_ci_low_bp": gross_ci["low"],
        "gross_expectancy_ci_high_bp": gross_ci["high"],
        "net_expectancy_r": net_ci["mean"],
        "net_expectancy_ci_low_r": net_ci["low"],
        "net_expectancy_ci_high_r": net_ci["high"],
        "profit_concentration": concentration,
        "top3_gross_win_share": top3_share,
        "ex_top3_gross_win_share": ex_top3_share,
        "win_rate": wins / len(trades),
        "total_cost": _fmt(total_modeled_cost),
        "total_gross_pnl_before_costs": _fmt(total_gross),
        "total_fee_cost": _fmt(total_fees),
        "total_adverse_cost": _fmt(total_adverse),
    }


def fold_statistics(
    result: Any, candles: list[CandleData], *, config: HarnessConfig
) -> dict[str, Any]:
    """Four consecutive folds; stability uses net P&L attributed to exit bar."""
    count = config.fold_count
    total_bars = len(candles)
    by_fold = [Decimal("0") for _ in range(count)]
    for trade in result.trades:
        fold = min(count - 1, trade.exit_bar_index * count // max(total_bars, 1))
        by_fold[fold] += _dec(trade.net_pnl)
    total_net = sum(by_fold, Decimal("0"))
    shares = [fold / total_net for fold in by_fold] if total_net > 0 else []
    positive_folds = sum((1 for fold in by_fold if fold >= 0), 0) if result.trades else 0
    max_share = max(shares) if shares else None
    stability_pass = (
        bool(result.trades)
        and positive_folds >= config.min_positive_folds
        and max_share is not None
        and max_share <= config.max_fold_net_pnl_share
    )
    return {
        "fold_count": count,
        "fold_boundaries": [total_bars * i // count for i in range(count + 1)],
        "fold_net_pnl": [_fmt(fold) for fold in by_fold],
        "positive_fold_count": positive_folds,
        "max_fold_net_pnl_share": float(max_share) if max_share is not None else None,
        "stability_pass": stability_pass,
    }


def decision_from_metrics(metrics: dict[str, Any]) -> str:
    """Apply the v1.0.0 G1-G14 gate; missing or small samples cannot pass."""
    required = [
        "trade_count",
        "dev_val_trade_count",
        "gross_expectancy_bp",
        "gross_expectancy_ci_low_bp",
        "net_expectancy_r",
        "net_expectancy_ci_low_r",
        "portfolio_net_ci_low",
        "profit_concentration",
        "top3_gross_win_share",
        "ex_top3_gross_win_share",
        "max_drawdown",
        "stability_pass",
        "net_return_base",
        "net_return_conservative",
        "cost_monotonic",
        "benchmarks_favor_candidate",
        "risk_limits_ok",
        "block_cluster_agree",
    ]
    if any(metrics.get(key) is None for key in required):
        return "INCONCLUSIVE"
    if int(metrics["trade_count"]) < 15:
        return "INCONCLUSIVE"
    if int(metrics["dev_val_trade_count"]) < 25:
        return "INCONCLUSIVE"
    if metrics["gross_expectancy_bp"] < 96:
        return "FAIL"
    if metrics["gross_expectancy_ci_low_bp"] <= 50:
        return "FAIL"
    if metrics["net_expectancy_r"] <= 0 or metrics["net_expectancy_ci_low_r"] <= 0:
        return "FAIL"
    if metrics["portfolio_net_ci_low"] <= 0:
        return "FAIL"
    if metrics["net_return_base"] <= 0 or metrics["net_return_conservative"] <= 0:
        return "FAIL"
    if metrics["max_drawdown"] > 0.40:
        return "FAIL"
    if metrics["profit_concentration"] > 0.50:
        return "FAIL"
    if not metrics["stability_pass"]:
        return "FAIL"
    if not metrics["cost_monotonic"]:
        return "FAIL"
    if not metrics["benchmarks_favor_candidate"]:
        return "FAIL"
    if not metrics["risk_limits_ok"]:
        return "FAIL"
    if not metrics["block_cluster_agree"]:
        return "INCONCLUSIVE"
    return "PASS"


def _run_candidate(
    candles: list[CandleData], *, costs: BacktestCosts, config: HarnessConfig
) -> Any:
    result = run_backtest(
        candles,
        costs=costs,
        config=config.candidate_config,
        initial_equity=config.initial_equity,
    )
    if result.test_period_touched:
        raise ValueError("test period touched but harness forbids it")
    return result


def _risk_limits_ok(result: Any, config: HarnessConfig) -> bool:
    equity = config.initial_equity
    for trade in result.trades:
        if _dec(trade.size) <= 0:
            return False
        if _dec(trade.notional) > equity * Decimal("0.50") + Decimal("0.000001"):
            return False
        if _dec(trade.effective_risk_at_entry_pct) > Decimal("0.01") + Decimal("0.000001"):
            return False
    spans = sorted((t.entry_bar_index, t.exit_bar_index) for t in result.trades)
    return all(spans[i][1] < spans[i + 1][0] for i in range(len(spans) - 1))


def evaluate_candles(
    candles: list[CandleData],
    *,
    config: HarnessConfig | None = None,
    cost_scenario: str = "base",
    period_label: str = "synthetic",
    dev_val_trade_count: int | None = None,
) -> dict[str, Any]:
    """Run one deterministic evaluation on an explicitly supplied candle set.

    Stage 3AM calls this only with synthetic candles. Later authorized stages
    may pass candles from ``load_authorized_candles``; there is no test-period
    path in this version.
    """
    cfg = config or HarnessConfig()
    cfg.validate()
    assert_candles_authorized(candles, period_label=period_label)
    if cost_scenario not in COST_SCENARIOS:
        raise ValueError(f"unknown cost scenario: {cost_scenario}")

    costs = costs_from_scenario(cost_scenario)
    result = _run_candidate(candles, costs=costs, config=cfg)
    curve = build_equity_curve(result, candles)
    daily_curve = daily_equity_curve(curve)
    daily_returns = _returns(daily_curve)
    block_cis = {
        str(days): stationary_block_bootstrap_ci(
            daily_returns,
            block_length=days,
            resamples=cfg.bootstrap_resamples,
            seed=cfg.bootstrap_seed,
        )
        for days in cfg.block_sensitivity_days
    }
    portfolio_ci = block_cis[str(cfg.block_days)]
    stats = trade_statistics(result, config=cfg, candles=candles, costs=costs)
    folds = fold_statistics(result, candles, config=cfg)
    utilization = candidate_capital_utilization(result)

    benchmarks = {
        "cash": benchmark_cash(initial_equity=cfg.initial_equity, candles=candles),
        "buy_and_hold_full": benchmark_buy_and_hold(
            candles=candles,
            costs=costs,
            initial_equity=cfg.initial_equity,
            exposure_fraction=Decimal("1"),
            name="buy_and_hold_full",
        ),
        "buy_and_hold_risk_matched": benchmark_buy_and_hold(
            candles=candles,
            costs=costs,
            initial_equity=cfg.initial_equity,
            exposure_fraction=utilization,
            name="buy_and_hold_risk_matched",
        ),
    }

    scenario_results = {cost_scenario: result}
    for name in COST_ORDER:
        if name not in scenario_results:
            scenario_results[name] = _run_candidate(
                candles, costs=costs_from_scenario(name), config=cfg
            )
    scenario_returns = {
        name: float(
            _dec(scenario_results[name].final_equity) / cfg.initial_equity - Decimal("1")
        )
        for name in COST_ORDER
    }
    net_returns = [scenario_returns[name] for name in COST_ORDER]
    cost_monotonic = net_returns[0] >= net_returns[1] >= net_returns[2]

    candidate_return = float(_dec(result.final_equity) / cfg.initial_equity - Decimal("1"))
    cash_return = float(benchmarks["cash"]["total_return"])
    matched_return = float(benchmarks["buy_and_hold_risk_matched"]["total_return"])
    benchmarks_favor_candidate = (
        candidate_return > cash_return and candidate_return > matched_return
    )
    block_mean = portfolio_ci["mean"]
    block_low = portfolio_ci["low"]
    block_sign = block_mean > 0 if block_mean is not None else None
    block_significant = block_low is not None and block_low > 0
    net_mean = stats["net_expectancy_r"]
    net_low = stats["net_expectancy_ci_low_r"]
    cluster_sign = net_mean > 0 if net_mean is not None else None
    cluster_significant = net_low is not None and net_low > 0
    block_cluster_agree = (
        stats["trade_count"] > 0
        and block_sign is not None
        and cluster_sign is not None
        and block_sign == cluster_sign
        and block_significant == cluster_significant
    )
    sensitivities = {
        days: {
            "mean": ci["mean"],
            "low": ci["low"],
            "high": ci["high"],
        }
        for days, ci in block_cis.items()
    }
    sensitivity_signs = {
        ci["mean"] > 0 if ci["mean"] is not None else None for ci in block_cis.values()
    }

    gate_metrics = {
        "trade_count": stats["trade_count"],
        "dev_val_trade_count": dev_val_trade_count,
        "gross_expectancy_bp": stats["gross_expectancy_bp"],
        "gross_expectancy_ci_low_bp": stats["gross_expectancy_ci_low_bp"],
        "net_expectancy_r": stats["net_expectancy_r"],
        "net_expectancy_ci_low_r": stats["net_expectancy_ci_low_r"],
        "portfolio_net_ci_low": block_low,
        "profit_concentration": stats["profit_concentration"],
        "top3_gross_win_share": stats["top3_gross_win_share"],
        "ex_top3_gross_win_share": stats["ex_top3_gross_win_share"],
        "max_drawdown": max_drawdown(curve),
        "stability_pass": folds["stability_pass"],
        "net_return_base": scenario_returns["base"],
        "net_return_conservative": scenario_returns["conservative"],
        "cost_monotonic": cost_monotonic,
        "benchmarks_favor_candidate": benchmarks_favor_candidate,
        "risk_limits_ok": _risk_limits_ok(result, cfg),
        "block_cluster_agree": block_cluster_agree,
        "small_sample_policy": (
            "INCONCLUSIVE if test trades < 15 or dev+val trades < 25"
        ),
        "missing_metric_representation": None,
    }
    decision = decision_from_metrics(gate_metrics)

    return {
        "schema_version": HARNESS_VERSION,
        "strategy_id": STRATEGY_ID,
        "strategy_version": STRATEGY_VERSION,
        "spec_version": SPEC_VERSION,
        "amendment_version": AMENDMENT_VERSION,
        "candidate_implementation_commits": list(CANDIDATE_IMPLEMENTATION_COMMITS),
        "harness_version": HARNESS_VERSION,
        "statistics_method_version": STATISTICS_METHOD_VERSION,
        "benchmark_method_version": BENCHMARK_METHOD_VERSION,
        "repository_commit": current_git_commit(),
        "period": {
            "label": period_label,
            "start": candles[0].open_time.isoformat(),
            "end_exclusive": (candles[-1].open_time + timedelta(hours=4)).isoformat(),
            "test_period_touched": False,
        },
        "dataset": {
            "path": cfg.dataset_path,
            "expected_sha256": cfg.expected_sha256,
            "expected_fingerprint": cfg.expected_fingerprint,
        },
        "cost_scenario": cost_scenario,
        "cost_scenarios_bp": COST_SCENARIOS,
        "config": {
            "initial_equity": _fmt(cfg.initial_equity),
            "candidate_config": {k: str(v) for k, v in asdict(cfg.candidate_config).items()},
            "workers": cfg.workers,
            "ram_target_gb": cfg.ram_target_gb,
            "ram_hard_limit_gb": cfg.ram_hard_limit_gb,
        },
        "candidate": {
            "final_equity": result.final_equity,
            "total_return": candidate_return,
            "max_drawdown": gate_metrics["max_drawdown"],
            "capital_utilization": float(utilization),
            "summary": {
                "trades": len(result.trades),
                "gross_pnl_before_costs": stats["total_gross_pnl_before_costs"],
                "net_pnl": str(_q(sum((_dec(t.net_pnl) for t in result.trades), Decimal("0")))),
                "modeled_total_cost": stats["total_cost"],
                "test_period_touched": result.test_period_touched,
            },
            "trades": [asdict(trade) for trade in result.trades],
        },
        "statistics": {
            "trade": stats,
            "portfolio_block_bootstrap_days": sensitivities,
            "portfolio_block_bootstrap_primary": portfolio_ci,
            "primary_block_days": cfg.block_days,
            "block_sensitivity_days": list(cfg.block_sensitivity_days),
            "block_sensitivity_sign_consensus": (
                len(sensitivity_signs) == 1 and next(iter(sensitivity_signs)) is not None
            ),
            "bootstrap_resamples": cfg.bootstrap_resamples,
            "bootstrap_seed": cfg.bootstrap_seed,
            "folds": folds,
            "cost_sensitivity_net_returns": scenario_returns,
            "cost_monotonic": cost_monotonic,
        },
        "benchmarks": benchmarks,
        "gate": gate_metrics,
        "decision": decision,
    }


def run_authorized_evaluation(
    *,
    period: str,
    config: HarnessConfig | None = None,
    cost_scenario: str = "base",
) -> dict[str, Any]:
    """Evaluate only an explicitly named dev/val period.

    Stage 3AM never calls this on real data. Quarantine and untouched-test
    periods are rejected before any data load.
    """
    cfg = config or HarnessConfig()
    cfg.validate()
    start, end_exclusive = assert_period_authorized(period)
    candles = load_authorized_candles(period=period, config=cfg)
    if candles[0].open_time != start:
        raise ValueError("loaded candles do not start at the authorized boundary")
    if candles[-1].open_time + timedelta(hours=4) != end_exclusive:
        raise ValueError("loaded candles do not end at the authorized boundary")
    return evaluate_candles(
        candles,
        config=cfg,
        cost_scenario=cost_scenario,
        period_label=period,
    )


def combine_authorized_period_results(
    development_output: dict[str, Any],
    validation_output: dict[str, Any],
    *,
    config: HarnessConfig | None = None,
) -> dict[str, Any]:
    """Add the G2 dev+val trade count and recompute the decision."""
    cfg = config or HarnessConfig()
    cfg.validate()
    for output in (development_output, validation_output):
        if output["period"]["label"] not in AUTHORIZED_PERIODS:
            raise ValueError("only development/validation outputs can be combined")
        if output["decision"] not in {"PASS", "FAIL", "INCONCLUSIVE"}:
            raise ValueError("invalid input decision")
    combined = copy.deepcopy(validation_output)
    combined["period"] = {
        "label": "development_validation",
        "start": development_output["period"]["start"],
        "end_exclusive": validation_output["period"]["end_exclusive"],
        "test_period_touched": False,
    }
    count = (
        int(development_output["candidate"]["summary"]["trades"])
        + int(validation_output["candidate"]["summary"]["trades"])
    )
    combined["gate"]["dev_val_trade_count"] = count
    combined["statistics"]["dev_val_trade_count"] = count
    combined["statistics"]["development_decision"] = development_output["decision"]
    combined["statistics"]["validation_decision"] = validation_output["decision"]
    combined["decision"] = decision_from_metrics(combined["gate"])
    return combined


def reproducibility_manifest(config: HarnessConfig | None = None) -> dict[str, Any]:
    cfg = config or HarnessConfig()
    cfg.validate()
    return {
        "harness_version": HARNESS_VERSION,
        "statistics_method_version": STATISTICS_METHOD_VERSION,
        "benchmark_method_version": BENCHMARK_METHOD_VERSION,
        "candidate": {
            "strategy_id": STRATEGY_ID,
            "strategy_version": STRATEGY_VERSION,
            "spec_version": SPEC_VERSION,
            "amendment_version": AMENDMENT_VERSION,
            "implementation_module": SOURCE_PATHS["candidate"],
            "implementation_commits": list(CANDIDATE_IMPLEMENTATION_COMMITS),
            "config": {k: str(v) for k, v in asdict(cfg.candidate_config).items()},
        },
        "dataset_path": cfg.dataset_path,
        "dataset_sha256": cfg.expected_sha256,
        "dataset_sha256_actual": file_sha256(resolve_dataset_path(cfg.dataset_path)),
        "dataset_fingerprint": cfg.expected_fingerprint,
        "frozen_dataset_bars": FROZEN_DATASET_BARS,
        "source_sha256": source_hashes(),
        "authorized_periods": sorted(AUTHORIZED_PERIODS),
        "forbidden_periods": sorted(FORBIDDEN_PERIODS),
        "splits": {
            name: {"start": start.isoformat(), "end_exclusive": end.isoformat()}
            for name, (start, end) in SPLITS.items()
        },
        "cost_scenarios": COST_SCENARIOS,
        "statistics": {
            "bootstrap_resamples": cfg.bootstrap_resamples,
            "bootstrap_seed": cfg.bootstrap_seed,
            "portfolio_block_days": cfg.block_days,
            "block_sensitivity_days": list(cfg.block_sensitivity_days),
            "trade_cluster": "calendar quarter of entry",
            "min_test_trades_for_pass": cfg.min_trades_for_pass,
            "min_dev_val_trades_for_pass": cfg.min_dev_val_trades_for_pass,
        },
        "benchmarks": [
            "cash",
            "buy_and_hold_full",
            "buy_and_hold_risk_matched",
            "candidate",
        ],
        "runtime": {
            "workers": cfg.workers,
            "ram_target_gb": cfg.ram_target_gb,
            "ram_hard_limit_gb": cfg.ram_hard_limit_gb,
        },
        "initial_equity": _fmt(cfg.initial_equity),
        "test_period_access_implemented": False,
        "stage3am_historical_evaluation_performed": False,
        "repository_commit": current_git_commit(),
    }
