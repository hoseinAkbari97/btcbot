"""Deterministic synthetic authoritative-candle helpers for Stage 3BA tests.

Candles are constructed only from synthetic artifact close evidence and are
never loaded from historical OHLCV files.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from app.schemas.market_data import CandleData, Timeframe

H4 = timedelta(hours=4)


def synthetic_candles(
    closes: Sequence[str],
    *,
    start: datetime,
    first_open: str = "245.000000",
) -> list[CandleData]:
    candles: list[CandleData] = []
    for index, close_text in enumerate(closes):
        open_time = start.astimezone(UTC) + H4 * index
        close = Decimal(close_text)
        open_price = Decimal(first_open) if index == 0 else close
        candles.append(
            CandleData(
                symbol="BTCUSDT",
                timeframe=Timeframe.H4,
                open_time=open_time,
                close_time=open_time + H4,
                open=open_price,
                high=max(open_price, close),
                low=min(open_price, close),
                close=close,
                volume=Decimal("1"),
                is_closed=True,
            )
        )
    return candles


def candles_for_artifact(
    artifact: dict[str, Any],
    *,
    label: str | None = None,
) -> list[CandleData]:
    if type(artifact) is not dict:
        raise ValueError("artifact must be an object to derive synthetic candles")
    period = artifact.get("period")
    if type(period) is not dict:
        raise ValueError("artifact period is missing")
    if label is not None and period.get("label") != label:
        raise ValueError("artifact label does not match requested candle label")
    start = datetime.fromisoformat(period["start"]).astimezone(UTC)
    evidence = artifact.get("scenario_evidence")
    if type(evidence) is not dict:
        raise ValueError("artifact scenario_evidence is missing")
    closes = evidence.get("candle_closes")
    if type(closes) is not list or any(type(value) is not str for value in closes):
        raise ValueError("artifact candle_closes is missing or malformed")
    benchmark = artifact.get("benchmarks", {}).get("buy_and_hold_full", {})
    first_open = benchmark.get("entry_reference_price")
    if type(first_open) is not str:
        first_open = "245.000000"
    return synthetic_candles(closes, start=start, first_open=first_open)


def _maybe_candles(artifact: object, *, label: str) -> list[CandleData] | None:
    if not isinstance(artifact, dict):
        return None
    try:
        return candles_for_artifact(artifact, label=label)
    except (KeyError, TypeError, ValueError):
        return None


def validate_with_artifact_candles(
    output: object,
    *,
    expected_label: str,
    candles: Sequence[Any] | None = None,
) -> Any:
    from app.services.backtest.stage3as.integrity import (
        validate_source_artifact as _real_validate_source_artifact,
    )

    resolved = candles
    if resolved is None:
        resolved = _maybe_candles(output, label=expected_label)
    return _real_validate_source_artifact(
        output,
        expected_label=expected_label,
        candles=resolved,
    )


def combine_with_artifact_candles(
    development_output: Any,
    validation_output: Any,
    *,
    config: Any = None,
    development_candles: Sequence[Any] | None = None,
    validation_candles: Sequence[Any] | None = None,
) -> Any:
    from app.services.backtest.stage3as import (
        combine_period_results as _real_combine_period_results,
    )

    if development_candles is None:
        development_candles = _maybe_candles(development_output, label="development")
    if validation_candles is None:
        validation_candles = _maybe_candles(validation_output, label="validation")
    return _real_combine_period_results(
        development_output,
        validation_output,
        config=config,
        development_candles=development_candles,
        validation_candles=validation_candles,
    )
