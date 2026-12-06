"""Synthetic tests for pinned source and ingestion identity resolution."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.market_data import DataQualityReport, DataSource
from app.schemas.market_data import Timeframe
from app.services.provenance.dataset import DATASET_FINGERPRINT_VERSION
from app.services.provenance.source import (
    SourceIdentityError,
    resolve_ingestion_identity,
)

START = datetime(2024, 1, 1, tzinfo=UTC)
END = START + timedelta(minutes=10)
FINGERPRINT = "a" * 64


async def seed_identity(
    session: AsyncSession,
    *,
    source_id: str = "source-a",
    enabled: bool = True,
    report_source_id: str = "source-a",
    symbol: str = "BTCUSDT",
    timeframe: str = "5m",
    period_start: datetime | None = START,
    period_end: datetime | None = END - timedelta(minutes=5),
    fingerprint: str | None = FINGERPRINT,
    fingerprint_version: str | None = DATASET_FINGERPRINT_VERSION,
    passed: bool = True,
    import_kind: str | None = "provider",
    reconciliation_status: str | None = None,
) -> str:
    source = DataSource(
        id=source_id,
        name=f"name-{source_id}",
        provider_type="exchange",
        enabled=enabled,
    )
    session.add(source)
    report = DataQualityReport(
        id="ingestion-a",
        source_id=report_source_id,
        symbol=symbol,
        timeframe=timeframe,
        period_start=period_start,
        period_end=period_end,
        row_count=2,
        passed=passed,
        content_fingerprint=fingerprint,
        fingerprint_version=fingerprint_version,
        import_kind=import_kind,
        reconciliation_status=reconciliation_status,
    )
    session.add(report)
    await session.flush()
    return report.id


async def resolve(session: AsyncSession, **changes: object):
    values: dict[str, object] = {
        "source_id": "source-a",
        "ingestion_id": "ingestion-a",
        "symbol": "BTCUSDT",
        "timeframe": Timeframe.M5,
        "requested_start": START,
        "requested_end": END,
    }
    values.update(changes)
    return await resolve_ingestion_identity(session, **values)  # type: ignore[arg-type]


async def test_valid_identity_is_resolved_without_inference(
    db_session: AsyncSession,
) -> None:
    await seed_identity(db_session)
    identity = await resolve(db_session)
    assert identity.source_id == "source-a"
    assert identity.ingestion_id == "ingestion-a"
    assert identity.content_fingerprint == FINGERPRINT
    assert identity.dataset_file_sha256 is None
    assert identity.as_dict()["import_kind"] == "provider"


async def test_missing_or_disabled_source_fails(db_session: AsyncSession) -> None:
    with pytest.raises(SourceIdentityError, match="does not exist"):
        await resolve(db_session)

    await seed_identity(db_session, enabled=False)
    with pytest.raises(SourceIdentityError, match="disabled"):
        await resolve(db_session)


async def test_missing_or_foreign_ingestion_fails(db_session: AsyncSession) -> None:
    await seed_identity(db_session)
    with pytest.raises(SourceIdentityError, match="report does not exist"):
        await resolve(db_session, ingestion_id="ingestion-missing")
    await db_session.rollback()
    await seed_identity(db_session, report_source_id="source-b")
    with pytest.raises(SourceIdentityError, match="different source"):
        await resolve(db_session)


async def test_symbol_and_timeframe_must_match(db_session: AsyncSession) -> None:
    await seed_identity(db_session)
    with pytest.raises(SourceIdentityError, match="symbol"):
        await resolve(db_session, symbol="ETHUSDT")
    with pytest.raises(SourceIdentityError, match="timeframe"):
        await resolve(db_session, timeframe=Timeframe.H1)


async def test_unfingerprinted_history_and_version_mismatch_fail(
    db_session: AsyncSession,
) -> None:
    await seed_identity(db_session, fingerprint=None, fingerprint_version=None)
    with pytest.raises(SourceIdentityError, match="no canonical content fingerprint"):
        await resolve(db_session)

    await db_session.rollback()
    await seed_identity(db_session, fingerprint_version="0.0.0")
    with pytest.raises(SourceIdentityError, match="version"):
        await resolve(db_session)


async def test_a_failed_quality_report_cannot_identify_a_run(
    db_session: AsyncSession,
) -> None:
    await seed_identity(db_session, passed=False)
    with pytest.raises(SourceIdentityError, match="did not pass quality checks"):
        await resolve(db_session)


async def test_report_must_cover_the_requested_interval(
    db_session: AsyncSession,
) -> None:
    await seed_identity(db_session, period_start=START + timedelta(minutes=5))
    with pytest.raises(SourceIdentityError, match="requested start"):
        await resolve(db_session)

    await db_session.rollback()
    await seed_identity(db_session, period_end=END - timedelta(minutes=10))
    with pytest.raises(SourceIdentityError, match="requested end"):
        await resolve(db_session)


async def test_unreconciled_dataset_import_cannot_be_pinned(
    db_session: AsyncSession,
) -> None:
    await seed_identity(
        db_session,
        import_kind="dataset_file",
        reconciliation_status="pending",
    )

    with pytest.raises(SourceIdentityError, match="not been reconciled"):
        await resolve(db_session)


async def test_reconciled_dataset_import_can_be_pinned(
    db_session: AsyncSession,
) -> None:
    await seed_identity(
        db_session,
        import_kind="dataset_file",
        reconciliation_status="passed",
    )

    identity = await resolve(db_session)

    assert identity.import_kind == "dataset_file"
