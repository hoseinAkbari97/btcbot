#!/usr/bin/env python3
"""Verify Stage 3AA completion."""

import os


def main():
    """Verify completion."""
    print("Stage 3AA Completion Verification:")
    print()
    
    # Count scripts
    script_count = len([f for f in os.listdir("scripts/") if f.endswith(".py")])
    print(f"Verification scripts created: {script_count}")
    print()
    
    # Check documentation
    docs = {
        "STAGE3AA_DELEGATED_OWNER_DECISIONS.md": os.path.exists("docs/STAGE3AA_DELEGATED_OWNER_DECISIONS.md"),
        "STAGE3AA_HYPOTHESIS_AND_REGISTRATION.md": os.path.exists("docs/STAGE3AA_HYPOTHESIS_AND_REGISTRATION.md"),
        "STAGE3AA_FINAL_ACCEPTANCE.md": os.path.exists("docs/STAGE3AA_FINAL_ACCEPTANCE.md"),
    }
    
    print("Required Documentation:")
    for name, ok in docs.items():
        print(f"  {'✓' if ok else '✗'} {name}")
    print()
    
    # Check A-E decisions
    dec_path = "docs/STAGE3AA_DELEGATED_OWNER_DECISIONS.md"
    if os.path.exists(dec_path):
        with open(dec_path, "r") as f:
            content = f.read()
        
        print("A-E Decisions:")
        decisions = {
            "A: Hypothesis approval APPROVE": "APPROVE" in content and "Hypothesis approval" in content,
            "B: Hypothesis record creation APPROVE": "APPROVE" in content and "Hypothesis record" in content,
            "C: Missing-bar policy CONDITIONAL": "CONDITIONAL" in content,
            "D: Registration-only authorization APPROVE": "APPROVE" in content and "Registration-only" in content,
            "E: Backtest execution NOT APPROVED": "NOT APPROVED" in content,
        }
        
        for name, ok in decisions.items():
            print(f"  {'✓' if ok else '✗'} {name}")
    print()
    
    # Final verdict
    acc_path = "docs/STAGE3AA_FINAL_ACCEPTANCE.md"
    if os.path.exists(acc_path):
        with open(acc_path, "r") as f:
            content = f.read()
        
        print("Final Verdict:")
        verdict_ok = "REGISTERED — NOT EXECUTED" in content
        print(f"  {'✓' if verdict_ok else '✗'} REGISTERED — NOT EXECUTED")
        print()
        print("Decision E remains NOT APPROVED throughout: ✓" if "NOT APPROVED" in content else "✗")
    
    print()
    print("Stage 3AA completion verification complete.")


if __name__ == "__main__":
    main()