#!/usr/bin/env python3
"""Verify experiment configuration has fingerprint."""

import asyncio
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy import text

DATABASE_URL = "postgresql+asyncpg://btcbot:btcbot@localhost:5433/btcbot"


async def check():
    engine = create_async_engine(DATABASE_URL, echo=False)
    
    async with AsyncSession(engine) as session:
        result = await session.execute(text("""
            SELECT configuration_fingerprint, idempotency_key
            FROM experiments
            WHERE id = 'bdf9c959-b348-4d55-9cc3-b3d0cbb1f50c'
        """))
        row = result.fetchone()
        if row:
            print("=== Experiment Configuration Fingerprint ===")
            print(f"Configuration fingerprint: {row[0]}")
            print(f"Idempotency key: {row[1]}")
            
            print(f"\nIdempotency verification:")
            fp_ok = row[0] is not None and len(row[0]) == 64
            print(f"  - Fingerprint exists and is 64 chars (sha256): {'✓' if fp_ok else '✗'}")
            
            idem_ok = row[1] is not None and len(row[1]) == 64
            print(f"  - Idempotency key exists and is 64 chars (sha256): {'✓' if idem_ok else '✗'}")
            
            all_ok = fp_ok and idem_ok
            print(f"\nConfiguration fingerprint checks: {'PASSED' if all_ok else 'FAILED'}")
            
            # Explain what the fingerprint represents
            print(f"\nThe configuration fingerprint is sha256 of the JSON-serialized")
            print(f"ExperimentSubmission configuration (excluding transport-only")
            print(f"flags like replay and client_idempotency_key). It enables")
            print(f"idempotency detection and reproducibility.")
        else:
            print("Experiment record not found.")


asyncio.run(check())