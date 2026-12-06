"""Synthetic tests for the dataset-file importer.

Every test uses a temporary JSON file shaped like the recorded export and an
in-memory SQLite database. No test reads market data or PostgreSQL.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.market_data import Candle, DataQualityReport, DataSource
from app.schemas.market_data import Timeframe
from app.services.data_integrity.policy import RESERVED_START, DataPolicyError
from app.services.market_data.dataset_import import (
    IMPORTER_VERSION,
    DatasetImportError,
    import_dataset_file,
)

START = datetime(2021, 1, 1, tzinfo=UTC)
END = START + timedelta(hours=6)


def _row(open_time: datetime) -> dict[str, object]:
    return {
        "symbol": "BTCUSDT",
        "timeframe": "1h",
        "open_time": open_time.isoformat(sep=" "),
        "close_time": (open_time + timedelta(hours=1) - timedelta(milliseconds=1)).isoformat(
            sep=" "
        ),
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


def _write(tmp_path: Path, rows: list[dict[str, object]], *, name: str = "d.json") -> Path:
    path = tmp_path / name
    path.write_text(json.dumps(rows), encoding="utf-8")
    return path


def _file(tmp_path: Path, *, href: int = 8, name: str = "d.json") -> Path:
    return _write(
        tmp_path,
        [_row(START + timedelta(hours=hour)) for hour in range(href)],
        name=name,
    )


async def _import(session: AsyncSession, path: Path, **overrides: object):
    return await import_dataset_file(
        session,
        path=path,
        symbol="BTCUSDT",
        timeframe=Timeframe.H1,
        start=START,
        end=END,
        batch_size=2,
        **overrides,
    )


async def test_import_creates_dedicated_source_and_reconciles(
    db_session: AsyncSession, tmp_path: Path
) -> None:
    result = await _import(db_session, _file(tmp_path))

    assert result.passed is True
    assert result.reconciliation_status == "passed"
    assert result.candle_count == 6
    assert result.reconciliation.observed_fingerprint == result.content_fingerprint

    source = await db_session.get(DataSource, result.source_id)
    report = await db_session.get(DataQualityReport, result.ingestion_id)
    assert source is not None and report is not None
    assert source.provider_type == "dataset_file"
    assert source.name == "dataset_file:d.json"
    assert report.import_kind == "dataset_file"
    assert report.importer_version == IMPORTER_VERSION
    assert report.passed is True
    assert report.row_count == 6
    assert report.dataset_file_sha256 == result.dataset_file_sha256
    assert report.content_fingerprint == result.content_fingerprint

    count = await db_session.scalar(
        select(func.count()).select_from(Candle).where(Candle.source_id == result.source_id)
    )
    assert count == 6


async def test_reimport_is_idempotent(
    db_session: AsyncSession, tmp_path: Path
) -> None:
    path = _file(tmp_path)
    first = await _import(db_session, path)
    second = await _import(db_session, path)

    assert second.content_fingerprint == first.content_fingerprint
    assert second.candle_count == first.candle_count
    count = await db_session.scalar(
        select(func.count()).select_from(Candle).where(Candle.source_id == first.source_id)
    )
    assert count == 6
    reports = await db_session.scalar(
        select(func.count())
        .select_from(DataQualityReport)
        .where(DataQualityReport.source_id == first.source_id)
    )
    assert reports == 2


async def test_documented_fingerprint_mismatch_blocks_import(
    db_session: AsyncSession, tmp_path: Path
) -> None:
    with pytest.raises(DatasetImportError, match="SHA-256"):
        await _import(db_session, _file(tmp_path), expected_sha256="0" * 64)

    assert await db_session.scalar(select(func.count()).select_from(DataSource)) == 0


async def test_reserved_interval_is_refused_before_reading(
    db_session: AsyncSession, tmp_path: Path
) -> None:
    with pytest.raises(DataPolicyError):
        await import_dataset_file(
            db_session,
            path=_file(tmp_path),
            symbol="BTCUSDT",
            timeframe=Timeframe.H1,
            start=START,
            end=RESERVED_START + timedelta(hours=1),
        )

    assert await db_session.scalar(select(func.count()).select_from(DataSource)) == 0


async def test_import_into_a_different_window_would_mix_populations(
    db_session: AsyncSession, tmp_path: Path
) -> None:
    path = _file(tmp_path, href=13)
    await _import(db_session, path)

    with pytest.raises(DatasetImportError, match="outside the import window"):
        await import_dataset_file(
            db_session,
            path=path,
            symbol="BTCUSDT",
            timeframe=Timeframe.H1,
            start=START + timedelta(hours=6),
            end=START + timedelta(hours=12),
        )


async def test_changed_file_is_refused_for_an_existing_source(
    db_session: AsyncSession, tmp_path: Path
) -> None:
    path = _file(tmp_path)
    await _import(db_session, path)
    rows = json.loads(path.read_text(encoding="utf-8"))
    rows[0]["close"] = "100.25"
    path.write_text(json.dumps(rows), encoding="utf-8")

    with pytest.raises(DatasetImportError, match="changed"):
        await _import(db_session, path)


async def test_gaps_are_recorded_and_block_passing(
    db_session: AsyncSession, tmp_path: Path
) -> None:
    rows = [_row(START), _row(START + timedelta(hours=1))]
    rows += [_row(START + timedelta(hours=hour)) for hour in range(3, 6)]
    path = _write(tmp_path, rows)

    result = await _import(db_session, path)

    assert result.missing_intervals == 1
    assert result.reconciliation_status == "passed_with_gaps"
    assert result.passed is False
    report = await db_session.get(DataQualityReport, result.ingestion_id)
    assert report is not None and report.passed is False
    assert report.missing_count == 1
    assert any(issue["code"] == "missing_interval" for issue in report.issues)
