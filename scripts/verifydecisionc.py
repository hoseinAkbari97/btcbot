#!/usr/bin/env python3
"""Verify Decision C - Missing-bar policy."""

import os


def main():
    """Check Decision C."""
    print("Stage 3AA Decision C - Missing-bar Policy Verification:")
    print()
    
    # Read delegated decisions
    path = "docs/STAGE3AA_DELEGATED_OWNER_DECISIONS.md"
    if os.path.exists(path):
        with open(path, "r") as f:
            content = f.read()
        
        print("Decision C Evidence:")
        print()
        
        # Check for key elements
        checks = [
            ("C1: APPROVE — CONDITIONAL verdict present", "APPROVE" in content and "CONDITIONAL" in content),
            ("C2: Missing-bar policy mentioned", "missing.bar" in content.lower() or "missing bar" in content.lower()),
            ("C3: Option B referenced", "Option B" in content or "option b" in content.lower()),
            ("C4: 14 bars referenced", "14" in content and "gap" in content.lower()),
            ("C5: No arbitrary gaps allowed", "arbitrary" in content.lower() or "never arbitrary" in content.lower()),
            ("C6: Fail closed behavior", "fail closed" in content.lower() or "fail-closed" in content.lower()),
        ]
        
        for name, ok in checks:
            print(f"  {'✓' if ok else '✗'} {name}")
    
    print()
    
    # Check final acceptance
    acc_path = "docs/STAGE3AA_FINAL_ACCEPTANCE.md"
    if os.path.exists(acc_path):
        with open(acc_path, "r") as f:
            content = f.read()
        
        print("Final Acceptance - Decision C:")
        checks2 = [
            ("Verdict mentioned", "REGISTERED — NOT EXECUTED" in content),
            ("No execution", "NOT EXECUTED" in content),
        ]
        
        for name, ok in checks2:
            print(f"  {'✓' if ok else '✗'} {name}")


if __name__ == "__main__":
    main()