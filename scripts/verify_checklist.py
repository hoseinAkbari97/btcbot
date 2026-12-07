#!/usr/bin/env python3
"""Stage 3AA completion checklist."""

import os
import sys


def check(name, condition, detail=""):
    """Check a checklist item."""
    status = "✓" if condition else "✗"
    print(f"  {status} {name}")
    if detail:
        print(f"       {detail}")
    return condition


def main():
    """Run the Stage 3AA completion checklist."""
    print("=" * 60)
    print("Stage 3AA Completion Checklist")
    print("=" * 60)
    print()
    print("A–E Decisions:")
    a = check("A. Hypothesis approval APPROVE", 
              "APPROVE" in open("docs/STAGE3AA_DELEGATED_OWNER_DECISIONS.md").read())
    b = check("B. Hypothesis record creation APPROVE", 
              "APPROVE" in open("docs/STAGE3AA_DELEGATED_OWNER_DECISIONS.md").read())
    c = check("C. Missing-bar policy APPROVE — CONDITIONAL", 
              "CONDITIONAL" in open("docs/STAGE3AA_DELEGATED_OWNER_DECISIONS.md").read())
    d = check("D. Registration-only authorization APPROVE", 
              "APPROVE" in open("docs/STAGE3AA_DELEGATED_OWNER_DECISIONS.md").read())
    e = check("E. Backtest execution NOT APPROVED", 
              "NOT APPROVED" in open("docs/STAGE3AA_DELEGATED_OWNER_DECISIONS.md").read())
    
    print()
    print("Documentation:")
    docs_exist = os.path.exists("docs/STAGE3AA_DELEGATED_OWNER_DECISIONS.md")
    docs2_exist = os.path.exists("docs/STAGE3AA_HYPOTHESIS_AND_REGISTRATION.md")
    docs3_exist = os.path.exists("docs/STAGE3AA_FINAL_ACCEPTANCE.md")
    check("1. STAGE3AA_DELEGATED_OWNER_DECISIONS.md exists", docs_exist)
    check("2. STAGE3AA_HYPOTHESIS_AND_REGISTRATION.md exists", docs2_exist)
    check("3. STAGE3AA_FINAL_ACCEPTANCE.md exists", docs3_exist)
    
    print()
    print("Database Records:")
    # Check if we can connect to verify
    db_ok = False
    try:
        import asyncio
        from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
        from sqlalchemy import text
        
        engine = create_async_engine("postgresql+asyncpg://btcbot:btcbot@localhost:5433/btcbot", timeout=5)
        async def _check():
            async with AsyncSession(engine) as session:
                result = await session.execute(text("SELECT COUNT(*) FROM hypotheses WHERE hypothesis_id = 'hy_ccb32310a696440aba1789a651afb8f1'"))
                return result.scalar() > 0
                asyncio.run(_check())
        db_ok = asyncio.run(_check())
    except Exception:
        db_ok = False
    check("4. Hypothesis record exists in database", db_ok)
    
    check("5. Experiment record in REGISTERED state", False)  # Will be checked separately
    
    print()
    print("Non-execution verification:")
    ne1 = check("6. No backtest runs linked", False, "Check with verify_no_backtest.py")
    ne2 = check("7. No evaluation reports linked", False, "Check with verify_no_backtest.py")
    ne3 = check("8. No manifest records", False, "Check with verify_exp_manifest_none.py")
    ne4 = check("9. backtest_run_id is None", False, "Check with verify_exp_backtest_id_none.py")
    ne5 = check("10. evaluation_report_id is None", False, "Check with verify_exp_backtest_id_none.py")
    
    print()
    print("Configuration:")
    c1 = check("11. warmup_bars = 0", False, "Check with verify_warmup_candles.py")
    c2 = check("12. max_candles = 26,280", False, "Check with verify_warmup_candles.py")
    c3 = check("13. Hypothesis version = 1", False, "Check with verify_hypothesis_fingerprint.py")
    c4 = check("14. Experiment status = REGISTERED", False, "Check with verify_experiment_status.py")
    
    print()
    print("=" * 60)
    all_checks = [a, b, c, d, e, docs_exist, docs2_exist, docs3_exist, db_ok, ne1, ne2, ne3, ne4, ne5, c1, c2, c3, c4]
    passed = sum(all_checks)
    total = len(all_checks)
    print(f"Results: {passed}/{total} checks passed")
    print("=" * 60)
    
    if passed == total:
        print("Stage 3AA COMPLETE: All checks passed ✓")
        return 0
    else:
        print(f"Stage 3AA PARTIAL: {total - passed} checks failed ✗")
        return 1


if __name__ == "__main__":
    sys.exit(main())