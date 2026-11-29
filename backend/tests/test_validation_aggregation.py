from app.models.validation import ValidationFoldRecord
from app.services.validation.aggregation import aggregate_folds


def make_fold(
    index: int, *, status: str = "completed", verified: str = "verified"
) -> ValidationFoldRecord:
    start = f"2024-01-{index + 1:02d}T00:00:00+00:00"
    end = f"2024-01-{index + 2:02d}T00:00:00+00:00"
    return ValidationFoldRecord(
        plan_id="plan-1",
        plan_fingerprint="a" * 64,
        fold_index=index,
        partition={
            "partitions": [
                {"role": "test", "start": start, "end": end, "context_start": None}
            ]
        },
        excluded=[],
        warnings=[],
        dataset_fingerprint="b" * 64,
        configuration_fingerprint="c" * 64,
        strategy_name="buy_and_hold",
        strategy_version="1",
        execution_status=status,
        verification_status=verified,
    )


def make_report(net_return: float, trades: int) -> dict[str, object]:
    return {
        "performance": {
            "net_return_on_capital": net_return,
            "max_drawdown": -0.02 * trades,
        },
        "trades": {
            "trades": trades,
            "wins": trades - 1,
            "losses": 1,
            "net_pnl": net_return * 1000,
            "expectancy": net_return,
            "profit_factor": 2.0 if net_return > 0 else None,
        },
        "sensitivity": {"break_even_multiplier": 1.5},
        "evidence": {"level": "descriptive"},
        "warnings": ["simulation skipped"],
    }


def test_aggregation_exposes_dispersion_without_averaging_ratios() -> None:
    folds = [make_fold(0), make_fold(1)]
    reports = {"r0": make_report(0.01, 3), "r1": make_report(0.05, 5)}
    for fold, report_id in zip(folds, reports, strict=True):
        fold.report_id = report_id

    result = aggregate_folds(folds, reports)
    payload = result.as_dict()

    assert result.executed_folds == 2
    assert result.net_return_min == 0.01
    assert abs((result.net_return_median or 0) - 0.03) < 1e-9
    assert result.net_return_max == 0.05
    assert round(result.net_return_dispersion or 0, 10) == 0.04
    assert result.worst_fold_index == 0
    assert result.median_fold_index in {0, 1}
    assert result.pooled is not None
    assert result.pooled.trade_count == 8
    assert "average_profit_factor" not in payload
    assert any("no single robustness score" in item for item in payload["limitations"])


def test_failed_and_unverified_folds_are_visible_and_block_pooling() -> None:
    folds = [make_fold(0, status="failed", verified="unavailable"), make_fold(1)]
    reports = {"r1": make_report(0.02, 4)}
    folds[1].report_id = "r1"

    result = aggregate_folds(folds, reports)
    assert result.failed_folds == 1
    assert result.unverified_folds == 1
    assert result.executed_folds == 1
    assert result.pooled is None
    assert any("did not complete" in item for item in result.pooling_blockers)
    assert result.per_fold[0].net_return is None


def test_overlapping_windows_block_pooling() -> None:
    first = make_fold(0)
    second = make_fold(1)
    second.partition["partitions"][0]["start"] = first.partition["partitions"][0]["start"]
    for fold, report_id in zip([first, second], ["r0", "r1"], strict=True):
        fold.report_id = report_id
    result = aggregate_folds(
        [first, second], {"r0": make_report(0.01, 2), "r1": make_report(0.02, 2)}
    )
    assert result.pooled is None
    assert any("overlap" in item for item in result.pooling_blockers)


def test_unauthorized_folds_are_counted_without_results() -> None:
    folds = [make_fold(0, status="not_authorized", verified="unavailable")]
    result = aggregate_folds(folds, {})
    assert result.unavailable_folds == 1
    assert result.net_return_median is None
    assert result.pooled is None
