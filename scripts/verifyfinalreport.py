#!/usr/bin/env python3
"""Verify final Stage 3AA report."""

import os


def main():
    """Verify final report."""
    print("Stage 3AA Final Report Verification:")
    print()
    
    # Check all three required documentation files
    print("Required Documentation Files (Stage 13 & 14):")
    files = [
        "STAGE3AA_DELEGATED_OWNER_DECISIONS.md",
        "STAGE3AA_HYPOTHESIS_AND_REGISTRATION.md",
        "STAGE3AA_FINAL_ACCEPTANCE.md"
    ]
    
    for f in files:
        exists = os.path.exists(f"docs/{f}")
        print(f"  {'✓' if exists else '✗'} docs/{f}")
    
    print()
    
    # Check final acceptance content
    acc_path = "docs/STAGE3AA_FINAL_ACCEPTANCE.md"
    if os.path.exists(acc_path):
        with open(acc_path, "r") as f:
            content = f.read()
        
        print("Final Acceptance Content Checks:")
        checks = [
            ("Verdict: REGISTERED — NOT EXECUTED", "REGISTERED — NOT EXECUTED" in content),
            ("A-E decisions table", "A — Hypothesis approval" in content),
            ("Hypothesis ID documented", "Hypothesis ID" in content),
            ("Experiment ID documented", "Experiment ID" in content),
            ("No execution", "NOT EXECUTED" in content and "no execution" in content.lower()),
            ("Documentation created section", "Documentation Created" in content),
        ]
        
        for name, ok in checks:
            print(f"  {'✓' if ok else '✗'} {name}")
    
    print()
    
    # Check delegated decisions
    dec_path = "docs/STAGE3AA_DELEGATED_OWNER_DECISIONS.md"
    if os.path.exists(dec_path):
        with open(dec_path, "r") as f:
            content = f.read()
        
        print("Delegated Decisions A-E:")
        checks2 = [
            ("A: APPROVE — Hypothesis approval", "APPROVE" in content and "Hypothesis approval" in content),
            ("B: APPROVE — Hypothesis record", "APPROVE" in content and "Hypothesis record" in content),
            ("C: CONDITIONAL — Missing-bar", "CONDITIONAL" in content),
            ("D: APPROVE — Registration-only", "APPROVE" in content and "Registration-only" in content),
            ("E: NOT APPROVED — Backtest", "NOT APPROVED" in content),
        ]
        
        for name, ok in checks2:
            print(f"  {'✓' if ok else '✗'} {name}")


if __name__ == "__main__":
    main()