#!/usr/bin/env python3
"""Verify the experiment status and provenance."""

import asyncio
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy import text

DATABASE_URL = "postgresql+asyncpg://btcbot:btcbot@localhost:5433/btcbot"


async def check():
    engine = create_async_engine(DATABASE_URL, echo=False)
    
    async with AsyncSession(engine) as session:
        # Full experiment provenance check
        result = await session.execute(text("""
            SELECT id, status, hypothesis_id, hypothesis_version,
                   backtest_run_id, evaluation_report_id,
                   configuration_fingerprint, idempotency_key,
                   source_id, ingestion_id,
                   period_start, period_end, warmup_bars, max_candles,
                   initial_capital, accounting_currency,
                   strategy_name, timeframe,
                   notes, created_at
            FROM experiments
            WHERE id = 'bdf9c959-b348-4d55-9cc3-b3d0cbb1f50c'
        """))
        row = result.fetchone()
        if row:
            print("=== Experiment Provenance Check ===")
            cols = ['id', 'status', 'hypothesis_id', 'hypothesis_version',
                    'backtest_run_id', 'evaluation_report_id',
                    'configuration_fingerprint', 'idempotency_key',
                    'source_id', 'ingestion_id',
                    'period_start', 'period_end', 'warmup_bars', 'max_candles',
                    'initial_capital', 'accounting_currency',
                    'strategy_name', 'timeframe',
                    'notes', 'created_at']
            
            for i, (col, val) in enumerate(zip(cols, row)):
                print(f"  {col}: {val}")
            
            print(f"\nStage 3AA Verification Summary:")
            checks = {
                "Status is REGISTERED": row[1] == "REGISTERED",
                "Backtest run ID is None": row[4] is None,
                "Evaluation report ID is None": row[5] is None,
                "Hypothesis is bound": row[2] is not None,
                "Hypothesis version is 1": row[3] == 1,
                "Warmup bars is 0": row[12] == 0,
                "Max candles is 26280": row[13] == 26280,
                "Initial capital is 100M": row[14] == 100000000,
                "Accounting currency is USDT": row[15] == "USDT",
                "Strategy is donchian_breakout": row[16] == "donchian_breakout",
                "Timeframe is 1h": row[17] == "1h",
                "Source is pinned": row[8] is not None,
                "Ingestion is pinned": row[9] is not None,
                "Period starts 2021-01-01": "2021-01-01" in str(row[10]),
                "Period ends 2024-01-01": "2024-01-01" in str(row[11]),
                "Notes mention no execution": "no backtest execution" in (row[18] or "").lower(),
            }
            
            passed = 0
            failed = 0
            for name, ok in checks.items():
                status = "✓" if ok else "✗"
                print(f"  {status} {name}")
                if ok:
                    passed += 1
                else:
                    failed += 1
            
            print(f"\nResults: {passed} passed, {failed} failed out of {len(checks)} checks")
            if failed == 0:
                print("All Stage 3AA experiment provenance checks PASSED")
            else:
                print(f"{failed} checks FAILED")
        else:
            print("Experiment record not found.")


asyncio.run(check())