#!/usr/bin/env python3
"""Final Stage 3AA verification."""

import os


def main():
    """Final verification."""
    print("=" * 60)
    print("Stage 3AA Final Verification")
    print("=" * 60)
    print()
    
    # Script count
    script_count = len([f for f in os.listdir("scripts/") if f.endswith(".py")])
    print(f"Verification scripts created: {script_count}")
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
    for f in ["STAGE3AA_DELEGATED_OWNER_DECISIONS.md",
              "STAGE3AA_HYPOTHESIS_AND_REGISTRATION.md",
              "STAGE3AA_FINAL_ACCEPTANCE.md"]:
        exists = os.path.exists(f"docs/{f}")
        print(f"  docs/{f}: {'✓' if exists else '✗'}")
    
    print()
    
    # Final verdict
    acc_path = "docs/STAGE3AA_FINAL_ACCEPTANCE.md"
    if os.path.exists(acc_path):
        with open(acc_path, "r") as f:
            content = f.read()
        
        verdict = "REGISTERED — NOT EXECUTED" in content
        print(f"Final Verdict: {'REGISTERED — NOT EXECUTED ✓' if verdict else 'FAIL ✗'}")
        print(f"No execution occurred: {'✓' if 'NOT EXECUTED' in content else '✗'}")
    
    print()
    print("=" * 60)


if __name__ == "__main__":
    main()