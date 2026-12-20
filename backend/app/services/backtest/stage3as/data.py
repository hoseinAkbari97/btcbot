"""Data contracts, authorization boundaries, and input validation for Stage 3AS."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

from app.schemas.market_data import CandleData, Timeframe
from app.services.backtest.stage3aq import validate_candles as validate_candidate_candles

from .config import (
    AUTHORIZED_PERIODS,
    DATASET_FINGERPRINT,
    DATASET_PATH,
    DATASET_SHA256,
    DATASET_TOTAL_BARS,
    EXPECTED_PERIOD_BARS,
    FORBIDDEN_PERIODS,
    H4_INTERVAL_SECONDS,
    SPLITS,
    SYNTHETIC_PERIOD_LABEL,
    EvaluationConfig,
)

REPO_ROOT = Path(__file__).resolve().parents[5]
MANIFEST_PATH = "backend/data/datasets/manifest.json"


def resolve_repo_path(path: str) -> Path:
    candidate = Path(path)
    return candidate if candidate.is_absolute() else REPO_ROOT / candidate


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def dataset_fingerprint(candles: list[CandleData]) -> str:
    """Stage 3AP dataset fingerprint over every row (loader-time only)."""
    digest = hashlib.sha256()
    for candle in candles:
        digest.update(candle.open_time.isoformat().encode())
        digest.update(
            f"{candle.open},{candle.high},{candle.low},{candle.close},{candle.volume}".encode()
        )
    return digest.hexdigest()[:16]


def _overlaps(a_start: datetime, a_end: datetime, b_start: datetime, b_end: datetime) -> bool:
    return a_start < b_end and b_start < a_end


def assert_period_authorized(period: str) -> tuple[datetime, datetime]:
    if period in FORBIDDEN_PERIODS:
        raise ValueError(f"period is forbidden in Stage 3AS harness: {period}")
    if period not in AUTHORIZED_PERIODS:
        raise ValueError(f"unknown or unauthorized period: {period}")
    return SPLITS[period]


def assert_range_authorized(start: datetime, end_exclusive: datetime) -> None:
    if start.tzinfo is None or end_exclusive.tzinfo is None:
        raise ValueError("timestamps must be UTC-aware")
    if start.utcoffset() != timedelta(0) or end_exclusive.utcoffset() != timedelta(0):
        raise ValueError("timestamps must be UTC")
    if end_exclusive <= start:
        raise ValueError("end_exclusive must be after start")
    for name in sorted(FORBIDDEN_PERIODS):
        split_start, split_end = SPLITS[name]
        if _overlaps(start, end_exclusive, split_start, split_end):
            raise ValueError(f"range overlaps forbidden period: {name}")
    dev_start, _ = SPLITS["development"]
    _, val_end = SPLITS["validation"]
    if start < dev_start or end_exclusive > val_end:
        raise ValueError("range outside authorized development/validation envelope")


def assert_candles_authorized(candles: list[CandleData], *, period_label: str) -> None:
    """Reject forbidden calendar coverage regardless of the supplied label."""
    if not candles:
        raise ValueError("evaluation requires at least one candle")
    if period_label in FORBIDDEN_PERIODS:
        raise ValueError(f"period is forbidden in Stage 3AS harness: {period_label}")
    if period_label not in AUTHORIZED_PERIODS and period_label != SYNTHETIC_PERIOD_LABEL:
        raise ValueError(f"unknown or unauthorized period label: {period_label}")

    start = candles[0].open_time
    end_exclusive = candles[-1].open_time + timedelta(hours=4)
    for name in sorted(FORBIDDEN_PERIODS):
        split_start, split_end = SPLITS[name]
        if _overlaps(start, end_exclusive, split_start, split_end):
            raise ValueError(f"candles overlap forbidden period: {name}")

    if period_label in AUTHORIZED_PERIODS:
        split_start, split_end = SPLITS[period_label]
        if start < split_start or end_exclusive > split_end:
            raise ValueError(f"candles lie outside {period_label} split")
    else:
        # A synthetic fixture must not masquerade as a forbidden historical range.
        for name in sorted(FORBIDDEN_PERIODS):
            split_start, split_end = SPLITS[name]
            if _overlaps(start, end_exclusive, split_start, split_end):
                raise ValueError(f"synthetic candles overlap forbidden period: {name}")


def validate_evaluation_candles(candles: list[CandleData], *, period_label: str) -> None:
    """Validate authorization, then the frozen candidate's strict data contract."""
    assert_candles_authorized(candles, period_label=period_label)
    validate_candidate_candles(candles)


def _parse_timestamp(value: object) -> datetime:
    if isinstance(value, int | float):
        seconds = value / 1000 if value > 10**12 else value
        return datetime.fromtimestamp(seconds, tz=UTC)
    return datetime.fromisoformat(str(value).replace("Z", "+00:00")).astimezone(UTC)


def load_authorized_candles(
    *,
    period: str,
    config: EvaluationConfig | None = None,
    dataset_path: str = DATASET_PATH,
) -> list[CandleData]:
    """Load one explicitly named authorized split from the pinned dataset.

    Stage 3AS never invokes this function.  Stage 3AT may call it only after
    separate authorization.  Forbidden periods are rejected before any file or
    hash access.  The pinned file SHA-256 is verified first; rows outside the
    requested authorized split are skipped after reading only their timestamp
    metadata (never their OHLCV values), and no forbidden-period candle is
    constructed.
    """
    cfg = config or EvaluationConfig()
    cfg.validate()
    start, end_exclusive = assert_period_authorized(period)
    expected_path = (REPO_ROOT / DATASET_PATH).resolve()
    actual_path = resolve_repo_path(dataset_path).resolve()
    if actual_path != expected_path:
        raise ValueError("historical evaluation requires the pinned dataset path")
    if not actual_path.exists():
        raise ValueError("pinned dataset is missing")
    actual_sha = file_sha256(actual_path)
    if actual_sha != DATASET_SHA256:
        raise ValueError(f"dataset sha256 mismatch: {actual_sha}")

    rows: Any = json.loads(actual_path.read_text())
    if not isinstance(rows, list):
        raise ValueError("dataset JSON must be a list of rows")
    if len(rows) != DATASET_TOTAL_BARS:
        raise ValueError(f"dataset row count mismatch: {len(rows)}")
    selected: list[CandleData] = []
    previous_open: datetime | None = None
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("dataset rows must be objects")
        open_time = _parse_timestamp(row["open_time"])
        if previous_open is not None:
            delta = (open_time - previous_open).total_seconds()
            if delta == 0:
                raise ValueError("dataset contains duplicate timestamp")
            if delta < 0:
                raise ValueError("dataset timestamps are out of order")
            if delta != H4_INTERVAL_SECONDS:
                raise ValueError("dataset 4h continuity broken")
        previous_open = open_time
        if not (start <= open_time < end_exclusive):
            # Skip forbidden/out-of-scope rows before touching any OHLCV field.
            continue
        if "close_time" in row and row["close_time"] is not None:
            close_time = _parse_timestamp(row["close_time"])
        else:
            close_time = open_time + timedelta(hours=4)
        selected.append(
            CandleData(
                symbol=str(row.get("symbol", "BTCUSDT")),
                timeframe=Timeframe.H4,
                open_time=open_time,
                close_time=close_time,
                open=Decimal(str(row["open"])),
                high=Decimal(str(row["high"])),
                low=Decimal(str(row["low"])),
                close=Decimal(str(row["close"])),
                volume=Decimal(str(row.get("volume", "0"))),
                is_closed=bool(row.get("is_closed", True)),
            )
        )
    if len(selected) != EXPECTED_PERIOD_BARS[period]:
        raise ValueError(
            "authorized period bar count mismatch: "
            f"{len(selected)} != {EXPECTED_PERIOD_BARS[period]}"
        )
    if selected[0].open_time != start:
        raise ValueError("authorized period does not begin at its boundary")
    if selected[-1].open_time + timedelta(hours=4) != end_exclusive:
        raise ValueError("authorized period does not end at its boundary")
    validate_evaluation_candles(selected, period_label=period)
    return selected


def dataset_metadata() -> dict[str, Any]:
    """Return file metadata and hashes without parsing historical OHLCV rows."""
    path = resolve_repo_path(DATASET_PATH)
    if not path.exists():
        return {
            "path": DATASET_PATH,
            "exists": False,
            "expected_sha256": DATASET_SHA256,
            "expected_fingerprint": DATASET_FINGERPRINT,
            "expected_total_bars": DATASET_TOTAL_BARS,
        }
    actual_sha = file_sha256(path)
    manifest_path = resolve_repo_path(MANIFEST_PATH)
    manifest_entry: dict[str, Any] | None = None
    if manifest_path.exists():
        manifest_rows = json.loads(manifest_path.read_text())
        if isinstance(manifest_rows, list):
            for row in manifest_rows:
                if isinstance(row, dict) and row.get("file") == path.name:
                    manifest_entry = {
                        "symbol": row.get("symbol"),
                        "timeframe": row.get("timeframe"),
                        "start": row.get("start"),
                        "end": row.get("end"),
                        "bars": row.get("bars"),
                        "gap_count": row.get("gap_count"),
                        "sha256": row.get("sha256"),
                    }
                    break
    return {
        "path": DATASET_PATH,
        "exists": True,
        "size_bytes": path.stat().st_size,
        "actual_sha256": actual_sha,
        "expected_sha256": DATASET_SHA256,
        "sha256_matches": actual_sha == DATASET_SHA256,
        "expected_fingerprint": DATASET_FINGERPRINT,
        "expected_total_bars": DATASET_TOTAL_BARS,
        "manifest_entry": manifest_entry,
        "ohlcv_rows_loaded": False,
    }
