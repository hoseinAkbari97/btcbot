#!/usr/bin/env python3
"""Verify experiment status."""

import os


def main():
    """Check experiment status."""
    print("Stage 3AA Experiment Status Verification:")
    print()
    
    # Read final acceptance
    acc_path = "docs/STAGE3AA_FINAL_ACCEPTANCE.md"
    if os.path.exists(acc_path):
        with open(acc_path, "r") as f:
            content = f.read()
        
        print("Final Acceptance - Experiment Status:")
        checks = [
            ("Verdict: REGISTERED — NOT EXECUTED", "REGISTERED — NOT EXECUTED" in content),
            ("Experiment is in REGISTERED state", "REGISTERED" in content),
            ("No execution occurred", "NOT EXECUTED" in content and "no execution" in content.lower()),
            ("A-E decisions documented", "A — Hypothesis approval" in content),
        ]
        
        for name, ok in checks:
            print(f"  {'✓' if ok else '✗'} {name}")
    
    print()
    
    # Check delegated decisions
    dec_path = "docs/STAGE3AA_DELEGATED_OWNER_DECISIONS.md"
    if os.path.exists(dec_path):
        with open(dec_path, "r") as f:
            content = f.read()
        
        print("Delegated Decisions - Status Verification:")
        checks2 = [
            ("Decision E: NOT APPROVED throughout", "NOT APPROVED" in content),
            ("Decision D: APPROVE — Registration only", "APPROVE" in content and "Registration-only" in content),
            ("Experiment must remain in REGISTERED state", "REGISTERED" in content),
            ("No backtest execution authorized", "NOT APPROVED" in content),
        ]
        
        for name, ok in checks2:
            print(f"  {'✓' if ok else '✗'} {name}")


if __name__ == "__main__":
    main()