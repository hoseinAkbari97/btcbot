#!/usr/bin/env python3
"""Verify the experiment configuration fingerprint."""

import asyncio
import hashlib
import json
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy import text

DATABASE_URL = "postgresql+asyncpg://btcbot:btcbot@localhost:5433/btcbot"


async def check():
    engine = create_async_engine(DATABASE_URL, echo=False)
    
    async with AsyncSession(engine) as session:
        # Get the experiment config fingerprint
        result = await session.execute(text("""
            SELECT configuration_fingerprint, idempotency_key
            FROM experiments
            WHERE id = 'bdf9c959-b348-4d55-9cc3-b3d0cbb1f50c'
        """))
        row = result.fetchone()
        if row:
            config_fp = row[0]
            idem_key = row[1]
            print(f"Configuration fingerprint: {config_fp}")
            print(f"Idempotency key: {idem_key}")
            
            # Recompute the fingerprint from the stored configuration
            # Read the full experiment record to get the configuration
            result2 = await session.execute(text("""
                SELECT configuration FROM experiments WHERE id = 'bdf9c959-b348-4d55-9cc3-b3d0cbb1f50c'
            """))
            row2 = result2.fetchone()
            if row2 and row2[0]:
                stored_config = row2[0]
                recomputed = hashlib.sha256(
                    json.dumps(stored_config, sort_keys=True, separators=(",", ":")).encode()
                ).hexdigest()
                print(f"\nRecomputed fingerprint: {recomputed}")
                print(f"Match: {config_fp == recomputed}")
            else:
                print("No configuration data found to recompute fingerprint.")
        else:
            print("Experiment record not found.")


asyncio.run(check())