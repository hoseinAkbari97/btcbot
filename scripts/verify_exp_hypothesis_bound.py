#!/usr/bin/env python3
"""Verify experiment is bound to hypothesis."""

import asyncio
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy import text

DATABASE_URL = "postgresql+asyncpg://btcbot:btcbot@localhost:5433/btcbot"


async def check():
    engine = create_async_engine(DATABASE_URL, echo=False)
    
    async with AsyncSession(engine) as session:
        result = await session.execute(text("""
            SELECT hypothesis_id, hypothesis_version, hypothesis_definition_fingerprint,
                   status
            FROM experiments
            WHERE id = 'bdf9c959-b348-4d55-9cc3-b3d0cbb1f50c'
        """))
        row = result.fetchone()
        if row:
            print("=== Experiment-Hypothesis Binding Verification ===")
            print(f"Hypothesis ID: {row[0]}")
            print(f"Hypothesis Version: {row[1]}")
            print(f"Hypothesis Definition Fingerprint: {row[2]}")
            print(f"Experiment Status: {row[3]}")
            
            print(f"\nHypothesis binding verification:")
            bound_ok = row[0] is not None and row[0] != ""
            version_ok = row[1] == 1
            print(f"  - Experiment is bound to a hypothesis: {'✓' if bound_ok else '✗'}")
            print(f"  - Hypothesis version is 1: {'✓' if version_ok else '✗'}")
            
            all_ok = bound_ok and version_ok
            print(f"\nExperiment-hypothesis binding checks: {'PASSED' if all_ok else 'FAILED'}")
            
            # Explain the binding
            print(f"\nThis binding (Decision D) links the experiment to the immutable")
            print(f"hypothesis record, enabling traceability without execution.")
        else:
            print("Experiment record not found.")


asyncio.run(check())