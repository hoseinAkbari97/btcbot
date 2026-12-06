"""Stream a single-file candle dataset without materializing it.

The approved datasets are one-line JSON arrays of candle objects. ``json.load``
would decode every record, including the reserved interval, and hold the whole
population in memory. This module streams the array element by element, parses
only records inside the requested window, and stops reading as soon as a record
falls at or after the exclusive end.

Stopping early is a governance control, not an optimisation: the reserved
interval must not be decoded, validated, fingerprinted or imported. A record at
the boundary is inspected only far enough to read its ``open_time`` token; its
candle fields are never parsed.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import IO

from app.schemas.market_data import CandleData, Timeframe

DEFAULT_CHUNK_SIZE = 65_536

_OPEN_TIME_RE = re.compile(r'"open_time"\s*:\s*"([^"]+)"')


class DatasetFileError(ValueError):
    """The dataset file cannot be read as an ordered candle array."""


@dataclass(frozen=True)
class DatasetWindowScan:
    """What one bounded streaming pass over a dataset window observed."""

    path: Path
    requested_start: datetime
    requested_end: datetime
    candle_count: int
    first_open_time: datetime | None
    last_open_time: datetime | None
    duplicate_open_times: int
    missing_intervals: int
    skipped_before_start: int
    first_record_open_time: datetime | None
    covered_through_end: bool


def sha256_file(path: Path, *, chunk_size: int = 1 << 20) -> str:
    """File-level identity only; no record is decoded from the digest."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def iter_json_array_records(
    stream: IO[str], *, chunk_size: int = DEFAULT_CHUNK_SIZE
) -> Iterator[str]:
    """Yield each top-level element of a JSON array as raw text.

    Only the array structure and string boundaries are tracked; elements are
    handed back unparsed so the caller can decide whether a record may be
    decoded at all.
    """
    depth = 0
    in_string = False
    escaped = False
    started = False
    finished = False
    buffer: list[str] = []

    while True:
        chunk = stream.read(chunk_size)
        if not chunk:
            break
        for char in chunk:
            if in_string:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == '"':
                    in_string = False
                if depth > 0:
                    buffer.append(char)
                continue

            if char == '"':
                in_string = True
                if depth > 0:
                    buffer.append(char)
                continue

            if depth == 0:
                if not started:
                    if char in " \t\r\n":
                        continue
                    if char != "[":
                        raise DatasetFileError("dataset file is not a JSON array")
                    started = True
                    continue
                if char in " \t\r\n,":
                    continue
                if char == "]":
                    finished = True
                    break
                if char == "{":
                    depth = 1
                    buffer = ["{"]
                    continue
                raise DatasetFileError("unexpected character between dataset records")

            buffer.append(char)
            if char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    yield "".join(buffer)
                    buffer = []
        if finished:
            break

    if in_string or depth != 0 or not started or not finished:
        raise DatasetFileError("dataset JSON array is truncated")


def _parse_timestamp(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as error:
        raise DatasetFileError(f"invalid candle timestamp {value!r}") from error
    if parsed.tzinfo is None:
        raise DatasetFileError("candle timestamps must carry a timezone")
    return parsed.astimezone(UTC)


class DatasetWindowReader:
    """Stream one window of a dataset in bounded memory.

    Iterating yields decoded in-window candles and stops at the first record at
    or after ``end``. After the iterator is exhausted, :attr:`stats` holds what
    the pass observed. Errors are raised from the iterator, not silently stored.
    """

    def __init__(
        self,
        path: Path,
        *,
        symbol: str,
        timeframe: Timeframe,
        start: datetime,
        end: datetime,
        chunk_size: int = DEFAULT_CHUNK_SIZE,
    ) -> None:
        if start.tzinfo is None or end.tzinfo is None:
            raise DatasetFileError("window boundaries must carry a timezone")
        if start >= end:
            raise DatasetFileError("window start must be before window end")
        self.path = path
        self.symbol = symbol
        self.timeframe = timeframe
        self.start = start.astimezone(UTC)
        self.end = end.astimezone(UTC)
        self.chunk_size = chunk_size
        self._stats: DatasetWindowScan | None = None

    @property
    def stats(self) -> DatasetWindowScan:
        if self._stats is None:
            raise RuntimeError("the window must be fully iterated before reading stats")
        return self._stats

    def __iter__(self) -> Iterator[CandleData]:
        expected_start = self.start
        expected_end = self.end
        step = self.timeframe.seconds
        count = 0
        skipped = 0
        duplicates = 0
        missing = 0
        first_open: datetime | None = None
        last_open: datetime | None = None
        first_record: datetime | None = None

        with self.path.open("r", encoding="utf-8") as stream:
            for raw in iter_json_array_records(stream, chunk_size=self.chunk_size):
                match = _OPEN_TIME_RE.search(raw)
                if match is None:
                    raise DatasetFileError("dataset record has no open_time")
                open_time = _parse_timestamp(match.group(1))
                if first_record is None:
                    first_record = open_time

                if open_time >= expected_end:
                    # Do not decode or validate this record: it belongs to the
                    # window the importer is not authorized to read.
                    break
                if open_time < expected_start:
                    skipped += 1
                    continue

                try:
                    payload = json.loads(raw)
                except json.JSONDecodeError as error:
                    raise DatasetFileError(
                        f"malformed dataset record at {open_time}"
                    ) from error
                candle = CandleData.model_validate(payload)
                if candle.symbol != self.symbol:
                    raise DatasetFileError(
                        f"dataset symbol {candle.symbol!r} does not match {self.symbol!r}"
                    )
                if candle.timeframe != self.timeframe:
                    raise DatasetFileError(
                        f"dataset timeframe {candle.timeframe.value!r} does not match "
                        f"{self.timeframe.value!r}"
                    )

                if last_open is not None:
                    if open_time == last_open:
                        duplicates += 1
                    elif open_time < last_open:
                        raise DatasetFileError(
                            f"dataset open_time goes backwards at {open_time}"
                        )
                    else:
                        gap = int((open_time - last_open).total_seconds())
                        if gap % step != 0:
                            raise DatasetFileError(
                                f"misaligned dataset interval at {open_time}"
                            )
                        missing += gap // step - 1

                if first_open is None:
                    first_open = open_time
                    if open_time != expected_start:
                        raise DatasetFileError(
                            f"dataset window starts at {open_time}, expected {expected_start}"
                        )
                last_open = open_time
                count += 1
                yield candle

        if last_open is None:
            raise DatasetFileError("dataset contains no records in the requested window")
        covered = last_open.timestamp() + step == expected_end.timestamp()
        if not covered:
            raise DatasetFileError(
                f"dataset window ends at {last_open}, does not cover {expected_end}"
            )
        if duplicates:
            raise DatasetFileError(f"dataset contains {duplicates} duplicate open times")

        self._stats = DatasetWindowScan(
            path=self.path,
            requested_start=expected_start,
            requested_end=expected_end,
            candle_count=count,
            first_open_time=first_open,
            last_open_time=last_open,
            duplicate_open_times=duplicates,
            missing_intervals=missing,
            skipped_before_start=skipped,
            first_record_open_time=first_record,
            covered_through_end=covered,
        )


def scan_dataset_window(
    path: Path,
    *,
    symbol: str,
    timeframe: Timeframe,
    start: datetime,
    end: datetime,
    on_candle: Callable[[CandleData], None] | None = None,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
) -> DatasetWindowScan:
    """Scan ``[start, end)`` of ``path``, decoding only in-window records."""
    reader = DatasetWindowReader(
        path,
        symbol=symbol,
        timeframe=timeframe,
        start=start,
        end=end,
        chunk_size=chunk_size,
    )
    for candle in reader:
        if on_candle is not None:
            on_candle(candle)
    return reader.stats


__all__ = [
    "DatasetFileError",
    "DatasetWindowReader",
    "DatasetWindowScan",
    "iter_json_array_records",
    "scan_dataset_window",
    "sha256_file",
]
