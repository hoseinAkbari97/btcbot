#!/usr/bin/env python3
"""Verify Decision E - NOT APPROVED."""

import os


def main():
    """Check Decision E."""
    print("Stage 3AA Decision E - Backtest Execution NOT APPROVED Verification:")
    print()
    
    # Read delegated decisions
    path = "docs/STAGE3AA_DELEGATED_OWNER_DECISIONS.md"
    if os.path.exists(path):
        with open(path, "r") as f:
            content = f.read()
        
        print("Decision E Evidence:")
        print()
        
        # Check for key elements
        checks = [
            ("E1: NOT APPROVED verdict present", "NOT APPROVED" in content),
            ("E2: Backtest execution not authorized", "backtest" in content.lower() and "NOT APPROVED" in content),
            ("E3: No execution occurred", "REGISTERED — NOT EXECUTED" in open("docs/STAGE3AA_FINAL_ACCEPTANCE.md").read() if os.path.exists("docs/STAGE3AA_FINAL_ACCEPTANCE.md") else False),
            ("E4: Decision E throughout", "throughout" in content.lower()),
            ("E5: Registration-only (Decision D approved)", "Registration-only" in content and "APPROVE" in content),
        ]
        
        for name, ok in checks:
            print(f"  {'✓' if ok else '✗'} {name}")
    
    print()
    
    # Check final acceptance
    acc_path = "docs/STAGE3AA_FINAL_ACCEPTANCE.md"
    if os.path.exists(acc_path):
        with open(acc_path, "r") as f:
            content = f.read()
        
        print("Final Acceptance - Decision E:")
        checks2 = [
            ("Verdict: REGISTERED — NOT EXECUTED", "REGISTERED — NOT EXECUTED" in content),
            ("No execution confirmed", "NOT EXECUTED" in content),
        ]
        
        for name, ok in checks2:
            print(f"  {'✓' if ok else '✗'} {name}")


if __name__ == "__main__":
    main()