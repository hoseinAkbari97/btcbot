"""Resolve the exact source and ingestion identity an experiment pins.

The resolver refuses to infer an identity. A run must name both the source and
the ingestion report it was defined against; a missing, disabled, mismatched or
unfingerprinted ingestion is a hard error. Historical quality reports have a
null fingerprint and therefore cannot be used as an identity.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.market_data import DataQualityReport, DataSource
from app.schemas.market_data import Timeframe
from app.services.provenance.dataset import DATASET_FINGERPRINT_VERSION


class SourceIdentityError(ValueError):
    """The requested source or ingestion identity cannot be established."""


def _as_utc(value: datetime) -> datetime:
    """SQLite drops tzinfo on read; stored candle and report times are UTC."""
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


@dataclass(frozen=True)
class IngestionIdentity:
    """Immutable facts about one accepted candle population."""

    ingestion_id: str
    source_id: str
    source_name: str
    provider_type: str
    symbol: str
    timeframe: str
    import_kind: str | None
    content_fingerprint: str
    fingerprint_version: str
    dataset_file_sha256: str | None
    period_start: datetime | None
    period_end: datetime | None
    row_count: int

    def as_dict(self) -> dict[str, Any]:
        return {
            "ingestion_id": self.ingestion_id,
            "source_id": self.source_id,
            "source_name": self.source_name,
            "provider_type": self.provider_type,
            "symbol": self.symbol,
            "timeframe": self.timeframe,
            "import_kind": self.import_kind,
            "content_fingerprint": self.content_fingerprint,
            "fingerprint_version": self.fingerprint_version,
            "dataset_file_sha256": self.dataset_file_sha256,
            "period_start": self.period_start.isoformat() if self.period_start else None,
            "period_end": self.period_end.isoformat() if self.period_end else None,
            "row_count": self.row_count,
        }


async def resolve_ingestion_identity(
    session: AsyncSession,
    *,
    source_id: str,
    ingestion_id: str,
    symbol: str,
    timeframe: Timeframe,
    requested_start: datetime,
    requested_end: datetime,
) -> IngestionIdentity:
    """Return the pinned identity, or raise if any part is unavailable.

    ``requested_end`` is exclusive. The report must cover the last expected bar,
    not merely the instant of the exclusive end.
    """
    source_token = source_id.strip()
    ingestion_token = ingestion_id.strip()
    if not source_token:
        raise SourceIdentityError("source_id is required")
    if not ingestion_token:
        raise SourceIdentityError("ingestion_id is required")

    source = await session.scalar(select(DataSource).where(DataSource.id == source_token))
    if source is None:
        raise SourceIdentityError("pinned source does not exist")
    if not source.enabled:
        raise SourceIdentityError("pinned source is disabled")

    report = await session.scalar(
        select(DataQualityReport).where(DataQualityReport.id == ingestion_token)
    )
    if report is None:
        raise SourceIdentityError("pinned ingestion report does not exist")
    if report.source_id != source.id:
        raise SourceIdentityError("ingestion report belongs to a different source")
    if report.symbol != symbol:
        raise SourceIdentityError("ingestion report symbol does not match the experiment")
    if report.timeframe != timeframe.value:
        raise SourceIdentityError("ingestion report timeframe does not match the experiment")
    if not report.passed:
        raise SourceIdentityError(
            "pinned ingestion report did not pass quality checks"
        )

    fingerprint = report.content_fingerprint
    if not isinstance(fingerprint, str) or len(fingerprint) != 64:
        raise SourceIdentityError(
            "ingestion report has no canonical content fingerprint; "
            "an unverified historical report cannot identify a run"
        )
    if report.fingerprint_version != DATASET_FINGERPRINT_VERSION:
        raise SourceIdentityError(
            "ingestion report fingerprint version is not the supported version"
        )
    if report.import_kind == "dataset_file" and report.reconciliation_status not in {
        "passed",
        "passed_with_gaps",
    }:
        raise SourceIdentityError(
            "dataset-file ingestion has not been reconciled against the stored rows"
        )

    required_start = requested_start
    required_end = requested_end - timedelta(seconds=timeframe.seconds)
    period_start = _as_utc(report.period_start) if report.period_start else None
    period_end = _as_utc(report.period_end) if report.period_end else None
    if period_start is None or period_start > required_start:
        raise SourceIdentityError("ingestion report does not cover the requested start")
    if period_end is None or period_end < required_end:
        raise SourceIdentityError("ingestion report does not cover the requested end")

    return IngestionIdentity(
        ingestion_id=report.id,
        source_id=source.id,
        source_name=source.name,
        provider_type=source.provider_type,
        symbol=report.symbol,
        timeframe=report.timeframe,
        import_kind=report.import_kind,
        content_fingerprint=fingerprint,
        fingerprint_version=report.fingerprint_version,
        dataset_file_sha256=report.dataset_file_sha256,
        period_start=period_start,
        period_end=period_end,
        row_count=report.row_count,
    )


__all__ = [
    "IngestionIdentity",
    "SourceIdentityError",
    "resolve_ingestion_identity",
]
