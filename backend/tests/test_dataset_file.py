"""Synthetic tests for the streaming dataset-file reader.

No test reads the real dataset. The fixtures are small JSON arrays shaped like
the recorded Binance export, so the reader's window and decoding controls can
be checked without market data.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.schemas.market_data import CandleData, Timeframe
from app.services.market_data.dataset_file import (
    DatasetFileError,
    DatasetWindowReader,
    iter_json_array_records,
    scan_dataset_window,
    sha256_file,
)

START = datetime(2021, 1, 1, tzinfo=UTC)
END = datetime(2021, 1, 1, 6, tzinfo=UTC)
RESERVED = datetime(2024, 7, 1, tzinfo=UTC)


def _row(open_time: datetime, **overrides: object) -> dict[str, object]:
    close_time = open_time + timedelta(hours=1) - timedelta(milliseconds=1)
    row: dict[str, object] = {
        "symbol": "BTCUSDT",
        "timeframe": "1h",
        "open_time": open_time.isoformat(sep=" "),
        "close_time": close_time.isoformat(sep=" "),
        "open": "100",
        "high": "101",
        "low": "99",
        "close": "100.5",
        "volume": "10",
        "quote_volume": "1000",
        "trade_count": "10",
        "taker_buy_base_volume": "5",
        "taker_buy_quote_volume": "500",
        "is_closed": "True",
    }
    row.update(overrides)
    return row


def _write(tmp_path: Path, rows: list[dict[str, object]], *, name: str = "d.json") -> Path:
    path = tmp_path / name
    path.write_text(json.dumps(rows), encoding="utf-8")
    return path


def test_scans_only_the_requested_window(tmp_path: Path) -> None:
    rows = [_row(START + timedelta(hours=hour)) for hour in range(8)]
    path = _write(tmp_path, rows)
    seen: list[CandleData] = []

    scan = scan_dataset_window(
        path,
        symbol="BTCUSDT",
        timeframe=Timeframe.H1,
        start=START,
        end=END,
        on_candle=seen.append,
    )

    assert scan.candle_count == 6
    assert [c.open_time for c in seen] == [START + timedelta(hours=hour) for hour in range(6)]
    assert scan.first_open_time == START
    assert scan.last_open_time == END - timedelta(hours=1)
    assert scan.skipped_before_start == 0
    assert scan.missing_intervals == 0
    assert scan.covered_through_end is True


def test_records_before_the_window_are_skipped_not_decoded(tmp_path: Path) -> None:
    rows = [
        _row(START - timedelta(hours=2), open="not-a-number"),
        _row(START - timedelta(hours=1)),
        *[_row(START + timedelta(hours=hour)) for hour in range(6)],
    ]
    path = _write(tmp_path, rows)

    scan = scan_dataset_window(
        path, symbol="BTCUSDT", timeframe=Timeframe.H1, start=START, end=END
    )

    assert scan.skipped_before_start == 2
    assert scan.candle_count == 6


def test_stops_before_decoding_the_first_reserved_record(tmp_path: Path) -> None:
    rows = [
        *[_row(START + timedelta(hours=hour)) for hour in range(6)],
        # Valid JSON, invalid candle: decoding it would raise.
        _row(END, open="not-a-number", close="also-not-a-number"),
        _row(END + timedelta(hours=1)),
    ]
    path = _write(tmp_path, rows)

    scan = scan_dataset_window(
        path, symbol="BTCUSDT", timeframe=Timeframe.H1, start=START, end=END
    )

    assert scan.candle_count == 6


def test_unordered_records_are_rejected(tmp_path: Path) -> None:
    rows = [_row(START), _row(START + timedelta(hours=2)), _row(START + timedelta(hours=1))]
    path = _write(tmp_path, rows)

    with pytest.raises(DatasetFileError, match="goes backwards"):
        scan_dataset_window(path, symbol="BTCUSDT", timeframe=Timeframe.H1, start=START, end=END)


def test_duplicate_open_times_are_rejected(tmp_path: Path) -> None:
    rows = [_row(START), _row(START), _row(START + timedelta(hours=1))]
    rows.extend(_row(START + timedelta(hours=hour)) for hour in range(2, 6))
    path = _write(tmp_path, rows)

    with pytest.raises(DatasetFileError, match="duplicate"):
        scan_dataset_window(path, symbol="BTCUSDT", timeframe=Timeframe.H1, start=START, end=END)


def test_missing_intervals_are_counted(tmp_path: Path) -> None:
    rows = [
        _row(START),
        _row(START + timedelta(hours=3)),
        _row(START + timedelta(hours=4)),
        _row(START + timedelta(hours=5)),
    ]
    path = _write(tmp_path, rows)

    scan = scan_dataset_window(
        path, symbol="BTCUSDT", timeframe=Timeframe.H1, start=START, end=END
    )

    assert scan.missing_intervals == 2


def test_wrong_symbol_is_rejected(tmp_path: Path) -> None:
    rows = [_row(START + timedelta(hours=hour), symbol="ETHUSDT") for hour in range(6)]
    path = _write(tmp_path, rows)

    with pytest.raises(DatasetFileError, match="symbol"):
        scan_dataset_window(path, symbol="BTCUSDT", timeframe=Timeframe.H1, start=START, end=END)


def test_window_must_start_at_the_first_available_bar(tmp_path: Path) -> None:
    rows = [_row(START + timedelta(hours=hour)) for hour in range(1, 7)]
    path = _write(tmp_path, rows)

    with pytest.raises(DatasetFileError, match="window starts"):
        scan_dataset_window(path, symbol="BTCUSDT", timeframe=Timeframe.H1, start=START, end=END)


def test_uncovered_window_is_rejected(tmp_path: Path) -> None:
    rows = [_row(START + timedelta(hours=hour)) for hour in range(3)]
    path = _write(tmp_path, rows)

    with pytest.raises(DatasetFileError, match="does not cover"):
        scan_dataset_window(path, symbol="BTCUSDT", timeframe=Timeframe.H1, start=START, end=END)


def test_truncated_file_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "truncated.json"
    path.write_text('[{"open_time": "2021-01-01 00:00:00+00:00"', encoding="utf-8")

    with pytest.raises(DatasetFileError, match="truncated"):
        list(iter_json_array_records(path.open(encoding="utf-8")))


def test_malformed_in_window_record_is_rejected(tmp_path: Path) -> None:
    rows = [_row(START + timedelta(hours=hour)) for hour in range(6)]
    rows[2] = {**rows[2], "close": "not-a-decimal"}
    path = _write(tmp_path, rows)

    with pytest.raises(ValueError):
        scan_dataset_window(path, symbol="BTCUSDT", timeframe=Timeframe.H1, start=START, end=END)


def test_reader_works_with_tiny_chunks(tmp_path: Path) -> None:
    rows = [_row(START + timedelta(hours=hour)) for hour in range(6)]
    path = _write(tmp_path, rows)

    scan = scan_dataset_window(
        path,
        symbol="BTCUSDT",
        timeframe=Timeframe.H1,
        start=START,
        end=END,
        chunk_size=7,
    )

    assert scan.candle_count == 6


def test_sha256_file_matches_bytes(tmp_path: Path) -> None:
    path = _write(tmp_path, [_row(START)])

    assert sha256_file(path) == hashlib.sha256(path.read_bytes()).hexdigest()


def test_reader_is_a_streaming_iterator_with_stats(tmp_path: Path) -> None:
    rows = [_row(START + timedelta(hours=hour)) for hour in range(6)]
    path = _write(tmp_path, rows)

    reader = DatasetWindowReader(
        path, symbol="BTCUSDT", timeframe=Timeframe.H1, start=START, end=END
    )
    candles = list(reader)

    assert len(candles) == 6
    assert reader.stats.candle_count == 6
