#!/usr/bin/env python3
"""Verify warmup and candle limit configuration."""

import asyncio
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy import text

DATABASE_URL = "postgresql+asyncpg://btcbot:btcbot@localhost:5433/btcbot"


async def check():
    engine = create_async_engine(DATABASE_URL, echo=False)
    
    async with AsyncSession(engine) as session:
        result = await session.execute(text("""
            SELECT warmup_bars, max_candles, status,
                   period_start, period_end
            FROM experiments
            WHERE id = 'bdf9c959-b348-4d55-9cc3-b3d0cbb1f50c'
        """))
        row = result.fetchone()
        if row:
            warmup_bars = row[0]
            max_candles = row[1]
            status = row[2]
            period_start = row[3]
            period_end = row[4]
            
            print(f"Warm-up bars: {warmup_bars}")
            print(f"Max candles: {max_candles}")
            print(f"Status: {status}")
            print(f"Period start: {period_start}")
            print(f"Period end: {period_end}")
            
            print(f"\nWarmup and candle verification:")
            warmup_ok = warmup_bars == 0
            print(f"  - warmup_bars = 0 (safe: no pre-interval candles loaded): {'✓' if warmup_ok else '✗'}")
            
            candles_ok = max_candles == 26280
            print(f"  - max_candles = 26,280 (covers complete interval): {'✓' if candles_ok else '✗'}")
            
            # Verify period matches [2021-01-01, 2024-01-01)
            period_ok = str(period_start) == "2021-01-01 00:00:00+00:00" and str(period_end) == "2024-01-01 00:00:00+00:00"
            print(f"  - Period [2021-01-01, 2024-01-01): {'✓' if period_ok else '✗'}")
            
            all_ok = warmup_ok and candles_ok and period_ok
            print(f"\nAll warmup/candle checks: {'PASSED' if all_ok else 'FAILED'}")
        else:
            print("Experiment record not found.")


asyncio.run(check())