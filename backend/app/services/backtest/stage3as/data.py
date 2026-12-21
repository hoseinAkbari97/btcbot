"""Data contracts, authorization boundaries, and input validation for Stage 3AS."""

from __future__ import annotations

import hashlib
import io
import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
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
    FROZEN_CONFIG,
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


class _JsonRowScanner:
    """Incremental scanner that never decodes values it is only skipping.

    The pinned dataset is a JSON array of flat objects.  This scanner walks the
    byte stream structurally, decodes the top-level ``open_time`` value, and
    skips every other value without converting it.  Authorized row text is
    re-read and parsed with ``json.loads`` only after its timestamp has been
    classified, so forbidden-period OHLCV payloads are never parsed.
    """

    def __init__(self, handle: io.BufferedReader) -> None:
        self._handle = handle

    def _peek(self) -> bytes:
        data = self._handle.peek(1)
        return data[:1] if data else b""

    def _read(self) -> bytes:
        data = self._handle.read(1)
        if not data:
            raise ValueError("unexpected end of pinned dataset JSON")
        return data

    def skip_ws(self) -> None:
        while self._peek() in b" \t\r\n":
            self._read()

    def expect(self, expected: bytes) -> None:
        observed = self._read()
        if observed != expected:
            raise ValueError(f"malformed pinned dataset JSON: expected {expected!r}")

    def _skip_string(self) -> None:
        self.expect(b'"')
        escaped = False
        while True:
            char = self._read()
            if escaped:
                escaped = False
            elif char == b"\\":
                escaped = True
            elif char == b'"':
                return

    def _read_string(self) -> str:
        begin = self._handle.tell()
        self._skip_string()
        end = self._handle.tell()
        self._handle.seek(begin)
        raw = self._handle.read(end - begin)
        self._handle.seek(end)
        value = json.loads(raw.decode("utf-8"))
        if not isinstance(value, str):
            raise ValueError("JSON object key is not a string")
        return value

    def skip_value(self) -> None:
        self._skip_value(capture=False)

    def _capture_value(self) -> str:
        return self._skip_value(capture=True)

    def _skip_value(self, *, capture: bool) -> str:
        self.skip_ws()
        first = self._peek()
        if first == b'"':
            begin = self._handle.tell()
            self._skip_string()
            end = self._handle.tell()
            if capture:
                self._handle.seek(begin)
                raw = self._handle.read(end - begin)
                self._handle.seek(end)
                return raw.decode("utf-8")
            return ""
        if first == b"{":
            self._skip_container(open_byte=b"{", close_byte=b"}", object_mode=True)
            return ""
        if first == b"[":
            self._skip_container(open_byte=b"[", close_byte=b"]", object_mode=False)
            return ""
        begin = self._handle.tell()
        while self._peek() not in b" \t\r\n,]}":
            self._read()
        end = self._handle.tell()
        if begin == end:
            raise ValueError("malformed pinned dataset JSON: empty value")
        if capture:
            self._handle.seek(begin)
            raw = self._handle.read(end - begin)
            self._handle.seek(end)
            return raw.decode("utf-8")
        return ""

    def _skip_container(self, *, open_byte: bytes, close_byte: bytes, object_mode: bool) -> None:
        self.expect(open_byte)
        self.skip_ws()
        if self._peek() == close_byte:
            self._read()
            return
        while True:
            if object_mode:
                self.skip_ws()
                if self._peek() != b'"':
                    raise ValueError("malformed pinned dataset JSON object key")
                self._read_string()
                self.skip_ws()
                self.expect(b":")
            self.skip_value()
            self.skip_ws()
            separator = self._peek()
            if separator == b",":
                self._read()
                continue
            if separator == close_byte:
                self._read()
                return
            raise ValueError("malformed pinned dataset JSON container")

    def scan_row(self) -> tuple[datetime, int, int]:
        self.skip_ws()
        start = self._handle.tell()
        self.expect(b"{")
        open_time_raw: str | None = None
        while True:
            self.skip_ws()
            if self._peek() == b"}":
                self._read()
                break
            key = self._read_string()
            self.skip_ws()
            self.expect(b":")
            if key == "open_time":
                open_time_raw = self._capture_value()
            else:
                self.skip_value()
            self.skip_ws()
            separator = self._peek()
            if separator == b",":
                self._read()
                continue
            if separator == b"}":
                self._read()
                break
            raise ValueError("malformed pinned dataset JSON row")
        end = self._handle.tell()
        if open_time_raw is None:
            raise ValueError("pinned dataset row is missing open_time")
        open_time = _parse_timestamp(json.loads(open_time_raw))
        return open_time, start, end


def _iter_dataset_rows(
    path: Path, start: datetime, end_exclusive: datetime
) -> Iterator[tuple[int, datetime, dict[str, Any] | None]]:
    """Yield dataset rows in order, parsing OHLCV only for authorized timestamps."""
    with path.open("rb") as handle:
        scanner = _JsonRowScanner(handle)
        scanner.skip_ws()
        scanner.expect(b"[")
        index = 0
        while True:
            scanner.skip_ws()
            if scanner._peek() == b"]":
                scanner._read()
                break
            if index > 0:
                scanner.expect(b",")
                scanner.skip_ws()
                if scanner._peek() == b"]":
                    raise ValueError("malformed pinned dataset JSON: trailing comma")
            open_time, row_start, row_end = scanner.scan_row()
            row: dict[str, Any] | None = None
            if start <= open_time < end_exclusive:
                handle.seek(row_start)
                raw = handle.read(row_end - row_start)
                handle.seek(row_end)
                parsed = json.loads(raw.decode("utf-8"))
                if not isinstance(parsed, dict):
                    raise ValueError("dataset rows must be objects")
                if _parse_timestamp(parsed.get("open_time")) != open_time:
                    raise ValueError("dataset row open_time changed between scans")
                row = parsed
            yield index, open_time, row
            index += 1
        trailing = handle.read()
        if trailing.strip():
            raise ValueError("malformed pinned dataset JSON: trailing data")


def load_authorized_candles(
    *,
    period: str,
    config: EvaluationConfig | None = None,
    dataset_path: str = DATASET_PATH,
) -> list[CandleData]:
    """Load one explicitly named authorized split from the pinned dataset.

    Stage 3AS never invokes this function.  Stage 3AT may call it only after
    separate authorization.  Forbidden periods are rejected before any file or
    hash access.  The pinned file SHA-256 is verified first.  Rows outside the
    requested authorized split are skipped by timestamp using an incremental
    structural scanner; their remaining values (including OHLCV) are never
    decoded, converted, or constructed into candles.
    """
    cfg = config or FROZEN_CONFIG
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

    selected: list[CandleData] = []
    previous_open: datetime | None = None
    row_count = 0
    for _index, open_time, row in _iter_dataset_rows(actual_path, start, end_exclusive):
        row_count += 1
        if previous_open is not None:
            delta = (open_time - previous_open).total_seconds()
            if delta == 0:
                raise ValueError("dataset contains duplicate timestamp")
            if delta < 0:
                raise ValueError("dataset timestamps are out of order")
            if delta != H4_INTERVAL_SECONDS:
                raise ValueError("dataset 4h continuity broken")
        previous_open = open_time
        if row is None:
            # Forbidden/out-of-scope row: no OHLCV field was decoded above.
            continue
        try:
            if "close_time" in row and row["close_time"] is not None:
                close_time = _parse_timestamp(row["close_time"])
            else:
                close_time = open_time + timedelta(hours=4)
            candle = CandleData(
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
        except (KeyError, TypeError, ValueError, InvalidOperation) as exc:
            raise ValueError(
                f"invalid authorized candle OHLCV data at dataset row {row_count - 1}"
            ) from exc
        selected.append(candle)
    if row_count != DATASET_TOTAL_BARS:
        raise ValueError(f"dataset row count mismatch: {row_count}")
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
