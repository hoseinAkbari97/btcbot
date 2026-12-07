#!/usr/bin/env python3
"""Verify Stage 3AA hypothesis and experiment records."""

import asyncio
from decimal import Decimal

from app.core.config import get_settings
from app.repositories.hypothesis import HypothesisRepository
from app.repositories.experiment import ExperimentRepository
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession

DATABASE_URL = "postgresql+asyncpg://btcbot:btcbot@localhost:5433/btcbot"


async def verify():
    engine = create_async_engine(DATABASE_URL, echo=False)
    
    async with AsyncSession(engine) as session:
        hyp_repo = HypothesisRepository(session)
        exp_repo = ExperimentRepository(session)
        
        # Check hypothesis
        print("=== Hypothesis Record ===")
        hyp = await hyp_repo.get("hy_ccb32310a696440aba1789a651afb8f1")
        if hyp:
            print(f"  ID: {hyp.hypothesis_id}")
            print(f"  Version: {hyp.current_version}")
            print(f"  Status: {hyp.status}")
            print(f"  Fingerprint: {hyp.latest_fingerprint}")
        else:
            print("  Hypothesis not found!")
        
        # Check experiment
        print("\n=== Experiment Record ===")
        exp = await exp_repo.get_by_id_exp("experiments", "id")
        # Try to find the experiment we registered
        result = await session.execute(text("SELECT * FROM experiments WHERE id = 'bdf9c959-b348-4d55-9cc3-b3d0cbb1f50c'"))
        row = result.fetchone()
        if row:
            print(f"  ID: {row[0]}")
            print(f"  Status: {row[18]}")  # status is the 19th column
            print(f"  Hypothesis ID: {row[20]}")  # hypothesis_id
            print(f"  Hypothesis Version: {row[21]}")  # hypothesis_version
            print(f"  Backtest Run ID: {row[25]}")  # backtest_run_id
            print(f"  Evaluation Report ID: {row[26]}")  # evaluation_report_id
        else:
            print("  Experiment not found with that ID, listing all...")
            result2 = await session.execute(text("SELECT id, status, hypothesis_id, hypothesis_version, backtest_run_id, evaluation_report_id FROM experiments LIMIT 5"))
            rows = result2.fetchall()
            for r in rows:
                print(f"  ID: {r[0]}, Status: {r[1]}, Hyp ID: {r[2]}, Hyp Ver: {r[3]}, Backtest: {r[4]}, Eval: {r[5]}")


asyncio.run(verify())