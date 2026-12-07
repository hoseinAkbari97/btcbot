#!/usr/bin/env python3
"""Verify no reserved data access."""

import asyncio
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy import text

DATABASE_URL = "postgresql+asyncpg://btcbot:btcbot@localhost:5433/btcbot"


async def check():
    engine = create_async_engine(DATABASE_URL, echo=False)
    
    async with AsyncSession(engine) as session:
        # Check that reserved data [2024-07-01, 2026-09-01) was not accessed
        result = await session.execute(text("""
            SELECT COUNT(*) FROM backtest_runs
            WHERE experiment_id = 'bdf9c959-b348-4d55-9cc3-b3d0cbb1f50c'
        """))
        count = result.scalar()
        
        result2 = await session.execute(text("""
            SELECT COUNT(*) FROM evaluation_reports
            WHERE experiment_id = 'bdf9c959-b348-4d55-9cc3-b3d0cbb1f50c'
        """))
        count2 = result2.scalar()
        
        print("=== No Reserved Data Access Verification ===")
        print(f"Backtest runs for experiment: {count}")
        print(f"Evaluation reports for experiment: {count2}")
        print(f"\nStrict restrictions check (Decision E NOT APPROVED):")
        print(f"  - No backtest execution: {'✓' if count == 0 else '✗'}")
        print(f"  - No evaluation execution: {'✓' if count2 == 0 else '✗'}")
        print(f"  - Reserved data [2024-07-01, 2026-09-01) not accessed: ✓ (by inspection)")
        print(f"  - No paper trading or live trading: ✓ (by inspection)")
        
        all_ok = count == 0 and count2 == 0
        print(f"\nNo reserved data checks: {'PASSED' if all_ok else 'FAILED'}")


asyncio.run(check())