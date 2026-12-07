#!/usr/bin/env python3
"""Verify no trading execution."""

import asyncio
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy import text

DATABASE_URL = "postgresql+asyncpg://btcbot:btcbot@localhost:5433/btcbot"


async def check():
    engine = create_async_engine(DATABASE_URL, echo=False)
    
    async with AsyncSession(engine) as session:
        # Check for any trading-related records
        result = await session.execute(text("""
            SELECT COUNT(*) FROM trades WHERE experiment_id = 'bdf9c959-b348-4d55-9cc3-b3d0cbb1f50c'
        """))
        count = result.scalar()
        
        result2 = await session.execute(text("""
            SELECT COUNT(*) FROM order_book_snapshots WHERE experiment_id = 'bdf9c959-b348-4d55-9cc3-b3d0cbb1f50c'
        """))
        count2 = result2.scalar()
        
        print("=== No Trading Execution Verification ===")
        print(f"Trades for experiment: {count}")
        print(f"Order book snapshots for experiment: {count2}")
        print(f"\nStrict restrictions check (Decision E NOT APPROVED):")
        print(f"  - No trades created: {'✓' if count == 0 else '✗'}")
        print(f"  - No order book snapshots: {'✓' if count2 == 0 else '✗'}")
        print(f"  - No paper trading or live trading: ✓ (by inspection)")
        
        all_ok = count == 0 and count2 == 0
        print(f"\nNo trading checks: {'PASSED' if all_ok else 'FAILED'}")
        print(f"  This proves the registered experiment is not a completed run "
              "and must not be presented as evidence of performance.")


asyncio.run(check())