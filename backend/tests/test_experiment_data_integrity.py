"""Stage 3U: the experiment path cannot execute without a clean preflight.

These tests use the synthetic fixture only. They assert that missing identity,
policy boundaries, gaps and truncation stop execution before the runner, and
that a successful run records the policy, ingestion and preflight facts.
"""

from __future__ import annotations

import inspect
from datetime import UTC, datetime, timedelta

import pytest
from conftest import make_candle
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from test_experiment_pipeline import (
    INGESTION_ID,
    SOURCE_ID,
    START,
    client_for,
    payload,
    seed_experiment_identity,
)

from app.models.backtest import BacktestRunRecord
from app.models.market_data import Candle, DataQualityReport, DataSource, Instrument
from app.repositories.market_data import MarketDataRepository
from app.repositories.provenance import RunManifestRepository
from app.services.data_integrity.policy import DATA_POLICY_VERSION
from app.services.experiment import service as experiment_service


async def submit(client, **changes):
    return await client.post("/api/v1/experiments", json=payload(**changes))


@pytest.fixture
async def experiment_db(db_session: AsyncSession) -> AsyncSession:
    await seed_experiment_identity(db_session)
    return db_session


async def assert_rejected(response, stage: str) -> dict:
    assert response.status_code == 422, response.text
    detail = response.json()["detail"]
    assert detail["stage"] == stage, detail
    return detail


async def test_missing_source_or_ingestion_blocks_before_any_run(
    experiment_db: AsyncSession,
) -> None:
    async with client_for(experiment_db) as client:
        no_source = await submit(client, source_id=None)
        no_ingestion = await submit(client, ingestion_id=None)

    source_detail = await assert_rejected(no_source, "data")
    ingestion_detail = await assert_rejected(no_ingestion, "data")
    assert "source_id is required" in source_detail["reason"]
    assert "ingestion_id is required" in ingestion_detail["reason"]
    assert await experiment_db.scalar(select(func.count(BacktestRunRecord.id))) == 0


async def test_ambiguous_or_unverified_ingestion_is_refused(
    experiment_db: AsyncSession,
) -> None:
    await experiment_db.execute(
        update(DataQualityReport)
        .where(DataQualityReport.id == INGESTION_ID)
        .values(content_fingerprint=None)
    )
    await experiment_db.commit()

    async with client_for(experiment_db) as client:
        response = await submit(client)

    detail = await assert_rejected(response, "data")
    assert "no canonical content fingerprint" in detail["reason"]


async def test_interval_crossing_the_reserved_boundary_is_refused(
    experiment_db: AsyncSession,
) -> None:
    crossing_end = datetime(2024, 7, 1, 0, 0, 1, tzinfo=UTC)
    async with client_for(experiment_db) as client:
        response = await submit(client, end=crossing_end.isoformat())

    detail = await assert_rejected(response, "policy")
    assert "ends after the authorized development interval" in detail["reason"]


async def test_warmup_crossing_the_lower_boundary_is_refused(
    experiment_db: AsyncSession,
) -> None:
    async with client_for(experiment_db) as client:
        response = await submit(
            client,
            start=datetime(2021, 1, 1, tzinfo=UTC).isoformat(),
            end=datetime(2021, 1, 2, tzinfo=UTC).isoformat(),
            warmup_bars=1,
        )

    detail = await assert_rejected(response, "policy")
    assert "warm-up interval starts before" in detail["reason"]


async def test_policy_is_checked_before_data_identity(
    experiment_db: AsyncSession,
) -> None:
    """A boundary violation must not be masked by a missing source."""
    async with client_for(experiment_db) as client:
        response = await submit(
            client,
            source_id=None,
            ingestion_id=None,
            end=datetime(2024, 7, 2, tzinfo=UTC).isoformat(),
        )

    detail = await assert_rejected(response, "policy")
    assert "ends after" in detail["reason"]


async def test_a_gap_stops_execution_and_never_calls_the_runner(
    experiment_db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def forbidden_runner(*args, **kwargs):
        raise AssertionError("runner must not be invoked after a preflight failure")

    monkeypatch.setattr(experiment_service, "run_backtest", forbidden_runner)
    await experiment_db.execute(
        delete(Candle).where(
            Candle.source_id == SOURCE_ID,
            Candle.open_time == START + timedelta(minutes=10),
        )
    )
    await experiment_db.commit()

    async with client_for(experiment_db) as client:
        response = await submit(client)

    detail = await assert_rejected(response, "data")
    assert "missing 1 expected candle interval" in detail["reason"]
    assert await experiment_db.scalar(select(func.count(BacktestRunRecord.id))) == 0


async def test_an_over_limit_window_is_refused_instead_of_truncated(
    experiment_db: AsyncSession,
) -> None:
    async with client_for(experiment_db) as client:
        response = await submit(client, max_candles=100)

    detail = await assert_rejected(response, "data")
    assert "refusing to truncate" in detail["reason"]


async def test_successful_run_records_policy_ingestion_and_preflight(
    experiment_db: AsyncSession,
) -> None:
    async with client_for(experiment_db) as client:
        response = await submit(client)
    assert response.status_code == 201, response.text

    run_id = response.json()["backtest_run_id"]
    manifest = await RunManifestRepository(experiment_db).get_for_run(run_id)
    assert manifest is not None
    integrity = manifest.manifest["market"]["data_integrity"]
    assert integrity["policy"]["version"] == DATA_POLICY_VERSION
    assert integrity["ingestion"]["ingestion_id"] == INGESTION_ID
    assert integrity["ingestion"]["source_id"] == SOURCE_ID
    assert integrity["preflight"]["status"] == "passed"
    assert integrity["preflight"]["max_candles"] == 1000
    assert integrity["preflight"]["observed_total_count"] == 400
    assert integrity["preflight"]["evaluation_count"] == 400
    assert len(integrity["preflight"]["dataset_fingerprint"]) == 64


async def test_declared_warmup_is_loaded_and_counted_separately(
    experiment_db: AsyncSession,
) -> None:
    repository = MarketDataRepository(experiment_db)
    source = await experiment_db.scalar(
        select(DataSource).where(DataSource.id == SOURCE_ID)
    )
    instrument = await experiment_db.scalar(
        select(Instrument).where(Instrument.symbol == "BTCUSDT")
    )
    assert source is not None and instrument is not None
    await repository.upsert_candles(
        [make_candle(-5 * offset) for offset in range(5, 0, -1)],
        source.id,
        instrument.id,
    )
    await experiment_db.commit()

    async with client_for(experiment_db) as client:
        response = await submit(client, warmup_bars=5)
    assert response.status_code == 201, response.text

    run_id = response.json()["backtest_run_id"]
    manifest = await RunManifestRepository(experiment_db).get_for_run(run_id)
    assert manifest is not None
    preflight = manifest.manifest["market"]["data_integrity"]["preflight"]
    assert preflight["warmup_bars"] == 5
    assert preflight["warmup_count"] == 5
    assert preflight["evaluation_count"] == 400
    assert preflight["observed_total_count"] == 405


def test_experiment_service_has_no_alternate_unpinned_loader() -> None:
    """Guard against a future edit reintroducing the silent legacy loader."""
    source = inspect.getsource(experiment_service)
    assert "load_candle_selection(" not in source
    assert "load_experiment_selection(" in source
    assert "run_preflight(" in source
    assert "enforce_development_interval(" in source
