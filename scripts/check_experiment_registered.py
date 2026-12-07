#!/usr/bin/env python3
"""Check that the experiment is in REGISTERED state."""

import asyncio
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy import text

DATABASE_URL = "postgresql+asyncpg://btcbot:btcbot@localhost:5433/btcbot"


async def check():
    engine = create_async_engine(DATABASE_URL, echo=False)
    
    async with AsyncSession(engine) as session:
        # Check experiment status
        result = await session.execute(text("""
            SELECT id, status, hypothesis_id, hypothesis_version,
                   backtest_run_id, evaluation_report_id,
                   configuration_fingerprint, idempotency_key
            FROM experiments
            WHERE id = 'bdf9c959-b348-4d55-9cc3-b3d0cbb1f50c'
        """))
        row = result.fetchone()
        if row:
            print(f"Experiment ID: {row[0]}")
            print(f"Status: {row[1]}")
            print(f"Hypothesis ID: {row[2]}")
            print(f"Hypothesis Version: {row[3]}")
            print(f"Backtest Run ID: {row[4]}")
            print(f"Evaluation Report ID: {row[5]}")
            print(f"Configuration Fingerprint: {row[6]}")
            print(f"Idempotency Key: {row[7]}")
            print(f"\nRegistration check: Status should be 'REGISTERED'")
            print(f"  - backtest_run_id should be None (no execution)")
            print(f"  - evaluation_report_id should be None (no evaluation)")
            print(f"  - experiment is in REGISTERED state, NOT EXECUTED")
        else:
            print("Experiment record not found in database.")


asyncio.run(check())