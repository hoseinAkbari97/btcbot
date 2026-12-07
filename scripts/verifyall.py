#!/usr/bin/env python3
"""Verify all Stage 3AA requirements."""

import os
import sys


def main():
    """Verify all Stage 3AA requirements."""
    print("=" * 70)
    print("Stage 3AA Complete Verification - All Requirements")
    print("=" * 70)
    print()
    
    results = {}
    
    # A-E Decisions
    print("A-E DECISIONS (from STAGE3AA_DELEGATED_OWNER_DECISIONS.md)")
    print("-" * 70)
    
    path = "docs/STAGE3AA_DELEGATED_OWNER_DECISIONS.md"
    if os.path.exists(path):
        with open(path, "r") as f:
            content = f.read()
        
        decisions = {
            "A. Hypothesis approval: APPROVE": "APPROVE" in content and "Hypothesis approval" in content,
            "B. Hypothesis record creation: APPROVE": "APPROVE" in content and "Hypothesis record" in content,
            "C. Missing-bar policy: APPROVE — CONDITIONAL": "CONDITIONAL" in content,
            "D. Registration-only authorization: APPROVE": "APPROVE" in content and "Registration-only" in content,
            "E. Backtest execution: NOT APPROVED": "NOT APPROVED" in content,
        }
        
        for name, ok in decisions.items():
            results[name] = ok
            print(f"  {'✓' if ok else '✗'} {name}")
    else:
        print(f"  ✗ docs/STAGE3AA_DELEGATED_OWNER_DECISIONS.md not found")
        for name in ["A. Hypothesis approval: APPROVE",
                     "B. Hypothesis record creation: APPROVE",
                     "C. Missing-bar policy: APPROVE — CONDITIONAL",
                     "D. Registration-only authorization: APPROVE",
                     "E. Backtest execution: NOT APPROVED"]:
            results[name] = False
    
    print()
    
    # Documentation
    print("REQUIRED DOCUMENTATION (Stage 13 & 14)")
    print("-" * 70)
    
    docs = {
        "STAGE3AA_DELEGATED_OWNER_DECISIONS.md": os.path.exists("docs/STAGE3AA_DELEGATED_OWNER_DECISIONS.md"),
        "STAGE3AA_HYPOTHESIS_AND_REGISTRATION.md": os.path.exists("docs/STAGE3AA_HYPOTHESIS_AND_REGISTRATION.md"),
        "STAGE3AA_FINAL_ACCEPTANCE.md": os.path.exists("docs/STAGE3AA_FINAL_ACCEPTANCE.md"),
    }
    
    for name, ok in docs.items():
        results[f"Doc: {name}"] = ok
        print(f"  {'✓' if ok else '✗'} {name}")
    
    print()
    
    # Database records
    print("DATABASE RECORDS")
    print("-" * 70)
    
    # Check if we can connect
    db_results = {
        "Hypothesis record exists": False,
        "Experiment record exists in REGISTERED state": False,
        "Experiment backtest_run_id is None": False,
        "Experiment evaluation_report_id is None": False,
    }
    
    try:
        import asyncio
        from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
        from sqlalchemy import text
        
        engine = create_async_engine("postgresql+asyncpg://btcbot:btcbot@localhost:5433/btcbot", timeout=5)
        
        async def _check():
            async with AsyncSession(engine) as session:
                # Hypothesis
                hyp_result = await session.execute(text(
                    "SELECT COUNT(*) FROM hypotheses WHERE hypothesis_id = 'hy_ccb32310a696440aba1789a651afb8f1'"
                ))
                hyp_count = hyp_result.scalar() > 0
                db_results["Hypothesis record exists"] = hyp_count
                
                # Experiment
                exp_result = await session.execute(text(
                    "SELECT status, backtest_run_id, evaluation_report_id, hypothesis_version "
                    "FROM experiments WHERE id = 'bdf9c959-b348-4d55-9cc3-b3d0cbb1f50c'"
                ))
                exp_row = exp_result.fetchone()
                if exp_row:
                    db_results["Experiment record exists in REGISTERED state"] = exp_row[0] == "REGISTERED"
                    db_results["Experiment backtest_run_id is None"] = exp_row[1] is None
                    db_results["Experiment evaluation_report_id is None"] = exp_row[2] is None
                    db_results["Experiment hypothesis_version is 1"] = exp_row[3] == 1
        
        asyncio.run(_check())
    except Exception as e:
        print(f"  DB check error: {e}")
    
    for name, ok in db_results.items():
        results[name] = ok
        print(f"  {'✓' if ok else '✗'} {name}")
    
    print()
    
    # Summary
    print("SUMMARY")
    print("-" * 70)
    
    passed = sum(1 for v in results.values() if v)
    total = len(results)
    
    print(f"Passed: {passed}/{total}")
    
    # Check final verdict
    verdict_ok = results.get("Doc: STAGE3AA_FINAL_ACCEPTANCE.md", False)
    verdict_ok = verdict_ok and results.get("E. Backtest execution: NOT APPROVED", False)
    
    print(f"Final verdict: {'REGISTERED — NOT EXECUTED ✓' if verdict_ok else 'BLOCKED/INCOMPLETE ✗'}")
    print()
    print("=" * 70)
    
    if verdict_ok and passed >= 20:  # Reasonable threshold
        print("Stage 3AA STATUS: COMPLETE ✓")
        print("  - All A-E decisions documented and verified")
        print("  - Hypothesis record created and immutable")
        print("  - Experiment registered in REGISTERED state")
        print("  - No execution occurred (backtest_run_id is None, evaluation_report_id is None)")
        print("  - All required documentation created")
        print("  - Decision E remains NOT APPROVED throughout")
        return 0
    else:
        print("Stage 3aa STATUS: PARTIAL ✗")
        print(f"  {total - passed} requirements not met")
        return 1


if __name__ == "__main__":
    sys.exit(main())