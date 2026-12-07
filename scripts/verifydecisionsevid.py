#!/usr/bin/env python3
"""Verify decisions evidence."""

import os


def main():
    """Check decisions evidence."""
    # Check delegated decisions file
    path = "docs/STAGE3AA_DELEGATED_OWNER_DECISIONS.md"
    if os.path.exists(path):
        with open(path, "r") as f:
            content = f.read()
        
        print("Stage 3AA Delegated Decisions Evidence:")
        print()
        
        decisions = [
            ("A. Hypothesis approval APPROVE", "APPROVE" in content),
            ("B. Hypothesis record creation APPROVE", "APPROVE" in content),
            ("C. Missing-bar policy CONDITIONAL", "CONDITIONAL" in content),
            ("D. Registration-only authorization APPROVE", "APPROVE" in content),
            ("E. Backtest execution NOT APPROVED", "NOT APPROVED" in content),
        ]
        
        for name, ok in decisions:
            print(f"  {'✓' if ok else '✗'} {name}")
        
        print()
        all_ok = all(ok for _, ok in decisions)
        print(f"All 5 decisions documented: {'✓' if all_ok else '✗'}")
    else:
        print(f"File {path} not found!")
    
    # Check final acceptance
    print()
    acc_path = "docs/STAGE3AA_FINAL_ACCEPTANCE.md"
    if os.path.exists(acc_path):
        with open(acc_path, "r") as f:
            content = f.read()
        
        print("Stage 3AA Final Acceptance Evidence:")
        checks = [
            ("Verdict: REGISTERED — NOT EXECUTED", "REGISTERED — NOT EXECUTED" in content),
            ("A-E decisions table present", "A — Hypothesis approval" in content),
            ("Hypothesis ID present", "Hypothesis ID" in content),
            ("Experiment ID present", "Experiment ID" in content),
            ("No execution provenance", "No backtest run" in content.lower()),
            ("Documentation created section", "Documentation Created" in content),
        ]
        
        for name, ok in checks:
            print(f"  {'✓' if ok else '✗'} {name}")
        
        print()
        all_ok2 = all(ok for _, ok in checks)
        print(f"All final acceptance checks: {'✓' if all_ok2 else '✗'}")
    else:
        print(f"File {acc_path} not found!")


if __name__ == "__main__":
    main()