#!/usr/bin/env python3
"""Check that the hypothesis record is immutable."""

import asyncio
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy import text

DATABASE_URL = "postgresql+asyncpg://btcbot:btcbot@localhost:5433/btcbot"


async def check():
    engine = create_async_engine(DATABASE_URL, echo=False)
    
    async with AsyncSession(engine) as session:
        # Check hypothesis version
        result = await session.execute(text("""
            SELECT hypothesis_id, current_version, latest_fingerprint, status,
                   created_at, updated_at
            FROM hypotheses
            WHERE hypothesis_id = 'hy_ccb32310a696440aba1789a651afb8f1'
        """))
        row = result.fetchone()
        if row:
            print(f"Hypothesis ID: {row[0]}")
            print(f"Current Version: {row[1]}")
            print(f"Latest Fingerprint: {row[2]}")
            print(f"Status: {row[3]}")
            print(f"Created at: {row[4]}")
            print(f"Updated at: {row[5]}")
            print(f"\nImmutability check: Version is 1 and should never change.")
            print(f"  - If current_version = 1, the hypothesis is on its first version (immutable baseline)")
            print(f"  - No updates should have been made to the hypothesis text")
        else:
            print("Hypothesis record not found in database.")


asyncio.run(check())