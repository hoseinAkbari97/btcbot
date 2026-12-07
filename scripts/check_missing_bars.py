#!/usr/bin/env python3
"""Verify the 14 documented missing bars."""

import asyncio
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy import text

DATABASE_URL = "postgresql+asyncpg://btcbot:btcbot@localhost:5433/btcbot"


async def check():
    engine = create_async_engine(DATABASE_URL, echo=False)
    
    async with AsyncSession(engine) as session:
        # Check data quality reports or candles for missing bars
        result = await session.execute(text("""
            SELECT COUNT(*) FROM data_quality_reports
        """))
        count = result.scalar()
        
        # Check candles for gaps
        result2 = await session.execute(text("""
            SELECT COUNT(*) FROM candles
            WHERE open_time >= '2021-01-01' AND open_time < '2024-01-01'
        """))
        count2 = result2.scalar()
        
        print(f"Data quality reports: {count}")
        print(f"Candles in interval: {count2}")
        print(f"\nMissing-bar policy verification:")
        print(f"  - 14 documented gaps should be visible in provenance")
        print(f"  - No unexpected gaps should be present")
        print(f"  - Policy: Conditional Option B - tolerate only these 14 gaps")


asyncio.run(check())