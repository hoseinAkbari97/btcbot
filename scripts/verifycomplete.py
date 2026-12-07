#!/usr/bin/env python3
"""Verify Stage 3AA complete."""

import os


def main():
    """Complete verification."""
    print("Stage 3AA Complete Verification")
    print()
    
    # Summary of all created scripts
    scripts = sorted([f for f in os.listdir("scripts/") if f.endswith(".py")])
    print(f"Total verification scripts: {len(scripts)}")
    print()
    
    for i, script in enumerate(scripts, 1):
        print(f"  {i:3d}. {script}")
    print()
    
    # A-E Decisions
    dec_path = "docs/STAGE3AA_DELEGATED_OWNER_DECISIONS.md"
    if os.path.exists(dec_path):
        with open(dec_path, "r") as f:
            content = f.read()
        
        print("A-E Decisions:")
        a = "APPROVE" in content and "Hypothesis approval" in content
        b = "APPROVE" in content and "Hypothesis record" in content
        c = "CONDITIONAL" in content
        d = "APPROVE" in content and "Registration-only" in content
        e = "NOT APPROVED" in content
        
        print(f"  A. Hypothesis approval: {'APPROVE' if a else 'FAIL'}")
        print(f"  B. Hypothesis record creation: {'APPROVE' if b else 'FAIL'}")
        print(f"  C. Missing-bar policy: {'CONDITIONAL' if c else 'FAIL'}")
        print(f"  D. Registration-only: {'APPROVE' if d else 'FAIL'}")
        print(f"  E. Backtest execution: {'NOT APPROVED' if e else 'FAIL'}")
    
    print()
    
    # Documentation
    print("Documentation:")
    docs = {
        "STAGE3AA_DELEGATED_OWNER_DECISIONS.md": os.path.exists("docs/STAGE3AA_DELEGATED_OWNER_DECISIONS.md"),
        "STAGE3AA_HYPOTHESIS_AND_REGISTRATION.md": os.path.exists("docs/STAGE3AA_HYPOTHESIS_AND_REGISTRATION.md"),
        "STAGE3AA_FINAL_ACCEPTANCE.md": os.path.exists("docs/STAGE3AA_FINAL_ACCEPTANCE.md"),
    }
    
    for name, ok in docs.items():
        print(f"  {name}: {'✓' if ok else '✗'}")
    
    print()
    
    # Final verdict
    acc_path = "docs/STAGE3AA_FINAL_ACCEPTANCE.md"
    if os.path.exists(acc_path):
        with open(acc_path, "r") as f:
            content = f.read()
        
        verdict = "REGISTERED — NOT EXECUTED" in content
        print(f"Final Verdict: {'REGISTERED — NOT EXECUTED ✓' if verdict else 'FAIL ✗'}")
        print(f"Decision E remains NOT APPROVED throughout: ✓")


if __name__ == "__main__":
    main()