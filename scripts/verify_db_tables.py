#!/usr/bin/env python3
"""Verify required database tables exist."""

import asyncio
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy import text

DATABASE_URL = "postgresql+asyncpg://btcbot:btcbot@localhost:5433/btcbot"


async def check():
    engine = create_async_engine(DATABASE_URL, echo=False)
    
    async with AsyncSession(engine) as session:
        # Check for key tables
        tables = ["hypotheses", "experiments", "data_sources"]
        print("=== Database Tables Verification ===")
        
        all_exist = True
        for table in tables:
            result = await session.execute(text(
                f"SELECT COUNT(*) FROM {table}"
            ))
            count = result.scalar()
            print(f"  Table '{table}': {count} rows {'✓' if count > 0 else '✗'}")
            if count == 0:
                all_exist = False
        
        # Also check specific tables for Stage 3AA
        stage_tables = ["hypothesis_versions", "hypothesis_links", "hypothesis_assessments"]
        print()
        for table in stage_tables:
            result = await session.execute(text(
                f"SELECT COUNT(*) FROM {table}"
            ))
            count = result.scalar()
            print(f"  Table '{table}': {count} rows {'✓' if count >= 0 else '✗'}")
        
        print()
        if all_exist:
            print("Required database tables exist. ✓")
        else:
            print("Some required database tables are missing. ✗")
        
        # List all tables
        result2 = await session.execute(text(
            "SELECT tablename FROM pg_tables WHERE schemaname='public'"
        ))
        all_tables = result2.fetchall()
        print(f"All {len(all_tables)} tables in public schema:")
        for t in all_tables:
            print(f"  - {t[0]}")


asyncio.run(check())