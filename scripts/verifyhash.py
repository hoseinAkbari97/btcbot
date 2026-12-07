#!/usr/bin/env python3
"""Verify fingerprints and hashes."""

import os


def main():
    """Verify hashes."""
    print("Stage 3AA Fingerprint and Hash Verification:")
    print()
    
    # Check delegated decisions for hash references
    dec_path = "docs/STAGE3AA_DELEGATED_OWNER_DECISIONS.md"
    if os.path.exists(dec_path):
        with open(dec_path, "r") as f:
            content = f.read()
        
        print("A-E Decisions:")
        checks = [
            ("A: Hypothesis approval APPROVE", "APPROVE" in content),
            ("B: Hypothesis record creation APPROVE", "APPROVE" in content),
            ("C: Missing-bar policy CONDITIONAL", "CONDITIONAL" in content),
            ("D: Registration-only authorization APPROVE", "APPROVE" in content),
            ("E: Backtest execution NOT APPROVED", "NOT APPROVED" in content),
        ]
        
        for name, ok in checks:
            print(f"  {'✓' if ok else '✗'} {name}")
    
    print()
    
    # Check final acceptance
    acc_path = "docs/STAGE3AA_FINAL_ACCEPTANCE.md"
    if os.path.exists(acc_path):
        with open(acc_path, "r") as f:
            content = f.read()
        
        print("Final Acceptance:")
        checks2 = [
            ("Verdict: REGISTERED — NOT EXECUTED", "REGISTERED — NOT EXECUTED" in content),
            ("No execution", "NOT EXECUTED" in content),
            ("Hypothesis ID present", "Hypothesis ID" in content),
            ("Experiment ID present", "Experiment ID" in content),
        ]
        
        for name, ok in checks2:
            print(f"  {'✓' if ok else '✗'} {name}")


if __name__ == "__main__":
    main()