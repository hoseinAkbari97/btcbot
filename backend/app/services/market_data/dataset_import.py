"""Import a named dataset file into a dedicated, reconciled ingestion batch.

The import is deliberately narrow:

* the requested window must pass the Stage 3U development policy *before* any
  byte of the dataset is hashed or decoded;
* the whole-file SHA-256 is checked against the caller's documented value;
* the file is streamed, so no candle population is held in memory;
* rows are written to a source named after the dataset file, never to a provider
  source, so two populations cannot silently mix;
* the quality report stays ``passed=False``/``pending`` until a second, read-only
  pass over the stored rows reproduces the source fingerprint.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.market_data import Candle, DataQualityReport, DataSource
from app.repositories.market_data import MarketDataRepository
from app.schemas.market_data import CandleData, Timeframe
from app.services.data_integrity.policy import (
    DEFAULT_DATA_ACCESS_POLICY,
    DataAccessPolicy,
    enforce_development_interval,
)
from app.services.data_integrity.reconciliation import (
    ReconciliationResult,
    reconcile_candle_population,
)
from app.services.market_data.dataset_file import DatasetWindowReader, sha256_file
from app.services.provenance.dataset import DatasetFingerprintBuilder

logger = logging.getLogger(__name__)

IMPORTER_VERSION = "3v.1"
DATASET_SOURCE_PREFIX = "dataset_file:"
DEFAULT_IMPORT_BATCH_SIZE = 1_000


class DatasetImportError(ValueError):
    """The dataset cannot be imported without violating an integrity control."""


@dataclass(frozen=True)
class DatasetImportResult:
    """Facts about one completed (reconciled) dataset import."""

    source_id: str
    source_name: str
    ingestion_id: str
    symbol: str
    timeframe: str
    interval_start: datetime
    interval_end: datetime
    candle_count: int
    first_open_time: datetime | None
    last_open_time: datetime | None
    missing_intervals: int
    content_fingerprint: str
    fingerprint_version: str
    dataset_file_sha256: str
    reconciliation_status: str
    passed: bool
    reconciliation: ReconciliationResult

    def as_dict(self) -> dict[str, Any]:
        return {
            "source_id": self.source_id,
            "source_name": self.source_name,
            "ingestion_id": self.ingestion_id,
            "symbol": self.symbol,
            "timeframe": self.timeframe,
            "interval_start": self.interval_start.isoformat(),
            "interval_end": self.interval_end.isoformat(),
            "candle_count": self.candle_count,
            "first_open_time": self.first_open_time.isoformat() if self.first_open_time else None,
            "last_open_time": self.last_open_time.isoformat() if self.last_open_time else None,
            "missing_intervals": self.missing_intervals,
            "content_fingerprint": self.content_fingerprint,
            "fingerprint_version": self.fingerprint_version,
            "dataset_file_sha256": self.dataset_file_sha256,
            "reconciliation_status": self.reconciliation_status,
            "passed": self.passed,
            "reconciliation": self.reconciliation.as_dict(),
        }


def dataset_source_name(path: Path) -> str:
    return f"{DATASET_SOURCE_PREFIX}{path.name}"


async def import_dataset_file(
    session: AsyncSession,
    *,
    path: Path,
    symbol: str,
    timeframe: Timeframe,
    start: datetime,
    end: datetime,
    batch_size: int = DEFAULT_IMPORT_BATCH_SIZE,
    expected_sha256: str | None = None,
    policy: DataAccessPolicy | None = DEFAULT_DATA_ACCESS_POLICY,
) -> DatasetImportResult:
    """Import ``[start, end)`` of ``path`` and reconcile the stored rows."""
    if batch_size < 1:
        raise ValueError("batch_size must be positive")
    normalized_symbol = symbol.replace("/", "").upper()

    # The boundary gate runs before the file is read.
    enforce_development_interval(
        requested_start=start, requested_end=end, policy=policy
    )

    if not path.is_file():
        raise DatasetImportError(f"dataset file does not exist: {path}")

    file_sha256 = sha256_file(path)
    if expected_sha256 is not None and file_sha256 != expected_sha256:
        raise DatasetImportError(
            "dataset file SHA-256 does not match the documented fingerprint"
        )

    source_name = dataset_source_name(path)
    metadata = {
        "dataset_file": path.name,
        "dataset_file_sha256": file_sha256,
        "importer_version": IMPORTER_VERSION,
        "market_data_only": True,
    }
    existing_source = await session.scalar(
        select(DataSource).where(DataSource.name == source_name)
    )
    if existing_source is not None:
        if existing_source.provider_type != "dataset_file":
            raise DatasetImportError(
                "a non-dataset source already uses this dataset name"
            )
        if existing_source.metadata_json.get("dataset_file_sha256") != file_sha256:
            raise DatasetImportError(
                "dataset file changed since its dedicated source was created"
            )

    repository = MarketDataRepository(session)
    source, instrument = await repository.ensure_catalog(
        source_name,
        "",
        normalized_symbol,
        provider_type="dataset_file",
        metadata=metadata,
    )

    outside = await session.scalar(
        select(func.count())
        .select_from(Candle)
        .where(
            Candle.source_id == source.id,
            Candle.symbol == normalized_symbol,
            Candle.timeframe == timeframe.value,
            or_(Candle.open_time < start, Candle.open_time >= end),
        )
    )
    if outside:
        raise DatasetImportError(
            "the dedicated source already holds rows outside the import window; "
            "importing would mix populations"
        )

    reader = DatasetWindowReader(
        path,
        symbol=normalized_symbol,
        timeframe=timeframe,
        start=start,
        end=end,
    )
    builder = DatasetFingerprintBuilder(symbol=normalized_symbol, timeframe=timeframe.value)
    batch: list[CandleData] = []
    stored = 0
    for candle in reader:
        builder.add(candle, source.id)
        batch.append(candle)
        if len(batch) >= batch_size:
            stored += await repository.upsert_candles(batch, source.id, instrument.id)
            batch.clear()
    if batch:
        stored += await repository.upsert_candles(batch, source.id, instrument.id)
    identity = builder.build()
    scan = reader.stats

    if stored != scan.candle_count:
        raise DatasetImportError(
            f"stored {stored} rows for {scan.candle_count} source candles"
        )

    issues: list[dict[str, Any]] = []
    if scan.missing_intervals:
        issues.append(
            {
                "code": "missing_interval",
                "message": f"{scan.missing_intervals} expected candles are absent",
                "timestamp": None,
                "severity": "error",
            }
        )

    report = DataQualityReport(
        source_id=source.id,
        symbol=normalized_symbol,
        timeframe=timeframe.value,
        period_start=scan.first_open_time,
        period_end=scan.last_open_time,
        row_count=scan.candle_count,
        duplicate_count=scan.duplicate_open_times,
        missing_count=scan.missing_intervals,
        invalid_count=0,
        anomaly_count=0,
        # Not successful until reconciliation reproduces the fingerprint.
        passed=False,
        issues=issues,
        raw_file=str(path),
        parquet_files=[],
        content_fingerprint=identity.fingerprint,
        fingerprint_version=identity.version,
        dataset_file_sha256=file_sha256,
        import_kind="dataset_file",
        reconciliation_status="pending",
        importer_version=IMPORTER_VERSION,
    )
    session.add(report)
    await session.commit()

    reconciliation = await reconcile_candle_population(
        session,
        symbol=normalized_symbol,
        timeframe=timeframe,
        start=start,
        end=end,
        source_ids=(source.id,),
        expected_fingerprint=identity.fingerprint,
        expected_count=identity.candle_count,
        expected_first=identity.first_open_time,
        expected_last=identity.last_open_time,
        batch_size=batch_size,
    )

    if reconciliation.passed:
        report.passed = scan.missing_intervals == 0
        report.reconciliation_status = "passed" if report.passed else "passed_with_gaps"
    else:
        report.passed = False
        report.reconciliation_status = "failed"
    await session.commit()

    if not reconciliation.passed:
        raise DatasetImportError(
            "imported rows do not reconcile: " + "; ".join(reconciliation.mismatches)
        )

    logger.info(
        "dataset imported and reconciled",
        extra={
            "event": "DATASET_IMPORTED",
            "symbol": normalized_symbol,
            "timeframe": timeframe.value,
            "source_id": source.id,
            "ingestion_id": report.id,
        },
    )
    return DatasetImportResult(
        source_id=source.id,
        source_name=source_name,
        ingestion_id=report.id,
        symbol=normalized_symbol,
        timeframe=timeframe.value,
        interval_start=start,
        interval_end=end,
        candle_count=scan.candle_count,
        first_open_time=scan.first_open_time,
        last_open_time=scan.last_open_time,
        missing_intervals=scan.missing_intervals,
        content_fingerprint=identity.fingerprint,
        fingerprint_version=identity.version,
        dataset_file_sha256=file_sha256,
        reconciliation_status=report.reconciliation_status or "pending",
        passed=report.passed,
        reconciliation=reconciliation,
    )


__all__ = [
    "DATASET_SOURCE_PREFIX",
    "DEFAULT_IMPORT_BATCH_SIZE",
    "IMPORTER_VERSION",
    "DatasetImportError",
    "DatasetImportResult",
    "dataset_source_name",
    "import_dataset_file",
]
