#!/usr/bin/env python3
"""Verify source and ingestion are pinned."""

import asyncio
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy import text

DATABASE_URL = "postgresql+asyncpg://btcbot:btcbot@localhost:5433/btcbot"


async def check():
    engine = create_async_engine(DATABASE_URL, echo=False)
    
    async with AsyncSession(engine) as session:
        result = await session.execute(text("""
            SELECT source_id, ingestion_id,
                   period_start, period_end, warmup_bars, max_candles,
                   status
            FROM experiments
            WHERE id = 'bdf9c959-b348-4d55-9cc3-b3d0cbb1f50c'
        """))
        row = result.fetchone()
        if row:
            print("=== Source and Ingestion Verification ===")
            print(f"Source ID: {row[0]}")
            print(f"Ingestion ID: {row[1]}")
            print(f"Period: {row[2]} to {row[3]}")
            print(f"Warmup bars: {row[4]}")
            print(f"Max candles: {row[5]}")
            print(f"Status: {row[6]}")
            
            print(f"\nVerification:")
            source_ok = row[0] is not None and row[0] != ""
            ingestion_ok = row[1] is not None and row[1] != ""
            print(f"  - Source is pinned: {'✓' if source_ok else '✗'}")
            print(f"  - Ingestion is pinned: {'✓' if ingestion_ok else '✗'}")
            
            all_ok = source_ok and ingestion_ok
            print(f"\nSource and ingestion checks: {'PASSED' if all_ok else 'FAILED'}")
        else:
            print("Experiment record not found.")


asyncio.run(check())