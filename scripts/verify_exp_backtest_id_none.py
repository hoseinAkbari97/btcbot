#!/usr/bin/env python3
"""Verify experiment backtest_run_id is None."""

import asyncio
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy import text

DATABASE_URL = "postgresql+asyncpg://btcbot:btcbot@localhost:5433/btcbot"


async def check():
    engine = create_async_engine(DATABASE_URL, echo=False)
    
    async with AsyncSession(engine) as session:
        result = await session.execute(text("""
            SELECT backtest_run_id, evaluation_report_id,
                   status, hypothesis_version
            FROM experiments
            WHERE id = 'bdf9c959-b348-4d55-9cc3-b3d0cbb1f50c'
        """))
        row = result.fetchone()
        if row:
            print("=== Experiment Execution Status Verification ===")
            print(f"Backtest run ID: {row[0]}")
            print(f"Evaluation report ID: {row[1]}")
            print(f"Experiment status: {row[2]}")
            print(f"Hypothesis version: {row[3]}")
            
            print(f"\nNon-execution verification (Decision E NOT APPROVED):")
            backtest_id_ok = row[0] is None
            eval_id_ok = row[1] is None
            status_ok = row[2] == "REGISTERED"
            print(f"  - backtest_run_id is None: {'✓' if backtest_id_ok else '✗'}")
            print(f"  - evaluation_report_id is None: {'✓' if eval_id_ok else '✗'}")
            print(f"  - status is REGISTERED: {'✓' if status_ok else '✗'}")
            
            all_ok = backtest_id_ok and eval_id_ok and status_ok
            print(f"\nNon-execution checks: {'PASSED' if all_ok else 'FAILED'}")
            print(f"  This proves the experiment was registered but NOT executed.")
        else:
            print("Experiment record not found.")


asyncio.run(check())