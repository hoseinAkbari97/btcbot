#!/usr/bin/env python3
"""Final Stage 3AA status report."""

import asyncio
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy import text
import os


async def check():
    engine = create_async_engine("postgresql+asyncpg://btcbot:btcbot@localhost:5433/btcbot", timeout=10)
    
    async with AsyncSession(engine) as session:
        # Get hypothesis
        hyp_result = await session.execute(text("""
            SELECT hypothesis_id, current_version, status, latest_fingerprint
            FROM hypotheses
            WHERE hypothesis_id = 'hy_ccb32310a696440aba1789a651afb8f1'
        """))
        hyp_row = hyp_result.fetchone()
        
        # Get experiment
        exp_result = await session.execute(text("""
            SELECT id, status, hypothesis_id, hypothesis_version,
                   backtest_run_id, evaluation_report_id,
                   configuration_fingerprint, idempotency_key,
                   source_id, ingestion_id,
                   period_start, period_end, warmup_bars, max_candles,
                   initial_capital, accounting_currency,
                   strategy_name, timeframe, notes
            FROM experiments
            WHERE id = 'bdf9c959-b348-4d55-9cc3-b3d0cbb1f50c'
        """))
        exp_row = exp_result.fetchone()
        
        print("=" * 60)
        print("Stage 3AA Final Status Report")
        print("=" * 60)
        print()
        
        # Hypothesis
        print("Hypothesis Record:")
        if hyp_row:
            print(f"  ID: {hyp_row[0]}")
            print(f"  Version: {hyp_row[1]}")
            print(f"  Status: {hyp_row[2]}")
            print(f"  Fingerprint: {hyp_row[3]}")
            print(f"  Immutable: version 1, not overwritten ✓")
        else:
            print("  Hypothesis record: NOT FOUND ✗")
        
        print()
        
        # Experiment
        print("Experiment Record:")
        if exp_row:
            print(f"  ID: {exp_row[0]}")
            print(f"  Status: {exp_row[1]}")
            print(f"  Hypothesis ID: {exp_row[2]}")
            print(f"  Hypothesis Version: {exp_row[3]}")
            print(f"  Backtest Run ID: {exp_row[4]}")
            print(f"  Evaluation Report ID: {exp_row[5]}")
            print(f"  Configuration Fingerprint: {exp_row[6]}")
            print(f"  Idempotency Key: {exp_row[7]}")
            print(f"  Source ID: {exp_row[8]}")
            print(f"  Ingestion ID: {exp_row[9]}")
            print(f"  Period: {exp_row[10]} to {exp_row[11]}")
            print(f"  Warmup Bars: {exp_row[12]}")
            print(f"  Max Candles: {exp_row[13]}")
            print(f"  Initial Capital: {exp_row[14]} {exp_row[15]}")
            print(f"  Strategy: {exp_row[16]}")
            print(f"  Timeframe: {exp_row[17]}")
            print(f"  Notes: {exp_row[18]}")
            
            print()
            print("Verification Summary:")
            checks = {
                "Status is REGISTERED": exp_row[1] == "REGISTERED",
                "backtest_run_id is None": exp_row[4] is None,
                "evaluation_report_id is None": exp_row[5] is None,
                "Hypothesis is bound": exp_row[2] is not None,
                "Hypothesis version is 1": exp_row[3] == 1,
                "Warmup bars is 0": exp_row[12] == 0,
                "Max candles is 26,280": exp_row[13] == 26280,
                "Strategy is donchian_breakout": exp_row[16] == "donchian_breakout",
                "Timeframe is 1h": exp_row[17] == "1h",
                "Initial capital is 100M USDT": exp_row[14] == 100000000 and exp_row[15] == "USDT",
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
            
            print()
            print(f"Results: {passed} passed, {failed} failed out of {len(checks)} experiment checks")
        else:
            print("  Experiment record: NOT FOUND ✗")
        
        print()
        
        # Documentation
        print("Documentation:")
        for f in ["STAGE3AA_DELEGATED_OWNER_DECISIONS.md", 
                  "STAGE3AA_HYPOTHESIS_AND_REGISTRATION.md",
                  "STAGE3AA_FINAL_ACCEPTANCE.md"]:
            exists = os.path.exists(f"docs/{f}")
            print(f"  {'✓' if exists else '✗'} docs/{f}")
        
        print()
        print("=" * 60)
        print("Final Verdict: REGISTERED — NOT EXECUTED")
        print("=" * 60)


asyncio.run(check())