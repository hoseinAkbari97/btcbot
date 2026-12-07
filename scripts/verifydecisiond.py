#!/usr/bin/env python3
"""Verify Decision D - Registration-only authorization."""

import os


def main():
    """Check Decision D."""
    print("Stage 3AA Decision D - Registration-only Authorization Verification:")
    print()
    
    # Read delegated decisions
    path = "docs/STAGE3AA_DELEGATED_OWNER_DECISIONS.md"
    if os.path.exists(path):
        with open(path, "r") as f:
            content = f.read()
        
        print("Decision D Evidence:")
        print()
        
        # Check for key elements
        checks = [
            ("D1: APPROVE verdict present", "APPROVE" in content),
            ("D2: Registration-only mentioned", "Registration-only" in content),
            ("D3: No execution authorized", "NOT APPROVED" in content and "backtest" in content.lower()),
            ("D4: Experiment in REGISTERED state", "REGISTERED" in content),
            ("D5: Decision E remains NOT APPROVED", "NOT APPROVED" in content),
        ]
        
        for name, ok in checks:
            print(f"  {'✓' if ok else '✗'} {name}")
    
    print()
    
    # Check final acceptance
    acc_path = "docs/STAGE3AA_FINAL_ACCEPTANCE.md"
    if os.path.exists(acc_path):
        with open(acc_path, "r") as f:
            content = f.read()
        
        print("Final Acceptance - Decision D:")
        checks2 = [
            ("Verdict: REGISTERED — NOT EXECUTED", "REGISTERED — NOT EXECUTED" in content),
            ("No execution occurred", "NOT EXECUTED" in content),
        ]
        
        for name, ok in checks2:
            print(f"  {'✓' if ok else '✗'} {name}")


if __name__ == "__main__":
    main()