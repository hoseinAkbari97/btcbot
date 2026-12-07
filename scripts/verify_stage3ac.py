#!/usr/bin/env python3
"""Stage 3AC verification suite.

Exits non-zero if any required fact is missing or inconsistent. Uses the real
PostgreSQL database through the normal repository read path. Does not execute
any backtest, evaluation, validation or manifest creation.
"""
from __future__ import annotations

import asyncio
import sys
from datetime import UTC

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

DATABASE_URL = "postgresql+asyncpg://btcbot:btcbot@localhost:5433/btcbot"
EXPECTED_MIGRATION = "20261206_0013"
EXPECTED_HYPOTHESIS_ID = "hy_ccb32310a696440aba1789a651afb8f1"
EXPECTED_FINGERPRINT = "ccb32310a696440aba1789a651afb8f1062cb9d1cad873378ed7a1744cad8868"


async def main() -> int:
    engine = create_async_engine(DATABASE_URL)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    failures: list[str] = []

    async with factory() as session:
        # Migration revision
        revision = (await session.execute(text("SELECT version_num FROM alembic_version"))).scalar_one_or_none()
        if revision != EXPECTED_MIGRATION:
            failures.append(f"migration revision is {revision!r}, expected {EXPECTED_MIGRATION!r}")

        # Hypothesis persistence + immutability
        hyp = (await session.execute(text(
            "SELECT hypothesis_id, current_version, status, latest_fingerprint FROM hypotheses"
        ))).fetchall()
        if len(hyp) != 1:
            failures.append(f"expected exactly 1 hypothesis, found {len(hyp)}")
        else:
            h = hyp[0]
            if h[0] != EXPECTED_HYPOTHESIS_ID:
                failures.append(f"hypothesis_id is {h[0]!r}")
            if h[1] != 1:
                failures.append(f"hypothesis version is {h[1]}, expected 1")
            if h[2] != "draft":
                failures.append(f"hypothesis status is {h[2]!r}, expected 'draft'")
            if h[3] != EXPECTED_FINGERPRINT:
                failures.append("hypothesis fingerprint mismatch")
        versions = (await session.execute(text("SELECT count(*) FROM hypothesis_versions"))).scalar_one()
        if versions != 1:
            failures.append(f"expected 1 hypothesis version, found {versions}")

        # Experiment: required for full readiness. Missing => failure (not a silent pass).
        exp_count = (await session.execute(text("SELECT count(*) FROM experiments"))).scalar_one()
        if exp_count != 1:
            failures.append(f"expected 1 registered experiment, found {exp_count}")

        # No execution artifacts
        for table in ("backtest_runs", "evaluation_reports", "run_manifests"):
            n = (await session.execute(text(f"SELECT count(*) FROM {table}"))).scalar_one()
            if n != 0:
                failures.append(f"{table} has {n} rows, expected 0")
        for table in ("validation_plans", "validation_folds"):
            n = (await session.execute(text(f"SELECT count(*) FROM {table}"))).scalar_one()
            if n != 0:
                failures.append(f"{table} has {n} rows, expected 0")

        # Candle readiness
        candle_count = (await session.execute(text("SELECT count(*) FROM candles WHERE timeframe='1h'"))).scalar_one()
        if candle_count != 30634:
            failures.append(f"expected 30634 development candles, found {candle_count}")
        max_open = (await session.execute(text("SELECT max(open_time) FROM candles WHERE timeframe='1h'"))).scalar_one()
        if max_open is None or max_open >= __import__("datetime").datetime(2024, 7, 1, tzinfo=UTC):
            failures.append("candles extend into or past the reserved interval")
        min_open = (await session.execute(text("SELECT min(open_time) FROM candles WHERE timeframe='1h'"))).scalar_one()
        if min_open != __import__("datetime").datetime(2021, 1, 1, tzinfo=UTC):
            failures.append(f"first candle is {min_open}, expected 2021-01-01")

        # Known gaps: 7 gaps / 14 bars
        rows = (await session.execute(text("SELECT open_time FROM candles WHERE timeframe='1h' ORDER BY open_time"))).scalars().all()
        gap_bars = 0
        gap_count = 0
        prev = None
        for r in rows:
            if prev is not None:
                delta_hours = (r - prev).total_seconds() / 3600.0
                if delta_hours > 1:
                    gap_count += 1
                    gap_bars += int(delta_hours - 1)
            prev = r
        if gap_count != 7 or gap_bars != 14:
            failures.append(f"expected 7 gaps / 14 bars, found {gap_count} gaps / {gap_bars} bars")

        # Source exists
        src = (await session.execute(text("SELECT count(*) FROM data_sources WHERE provider_type='dataset_file'"))).scalar_one()
        if src < 1:
            failures.append("no dataset_file source found")

    await engine.dispose()

    if failures:
        print("STAGE3AC VERIFICATION: FAILED")
        for failure in failures:
            print(f"  - {failure}")
        return 1
    print("STAGE3AC VERIFICATION: PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
PY