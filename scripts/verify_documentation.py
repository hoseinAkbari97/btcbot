#!/usr/bin/env python3
"""Verify Stage 3AA documentation files exist and are complete."""

import os
import sys

def check():
    """Verify all required Stage 3AA documentation files."""
    base = "docs"
    required = [
        "STAGE3AA_DELEGATED_OWNER_DECISIONS.md",
        "STAGE3AA_HYPOTHESIS_AND_REGISTRATION.md",
        "STAGE3AA_FINAL_ACCEPTANCE.md",
    ]
    
    print("=== Stage 3AA Documentation Verification ===")
    print()
    
    all_found = True
    for fname in required:
        path = os.path.join(base, fname)
        if os.path.exists(path):
            size = os.path.getsize(path)
            print(f"  ✓ {fname} ({size} bytes)")
        else:
            print(f"  ✗ {fname} (MISSING)")
            all_found = False
    
    print()
    if all_found:
        print("All required Stage 3AA documentation files are present.")
    else:
        print("Some required Stage 3AA documentation files are MISSING.")
        sys.exit(1)
    
    # Check delegated decisions table
    print()
    decisions_path = os.path.join(base, "STAGE3AA_DELEGATED_OWNER_DECISIONS.md")
    with open(decisions_path, "r") as f:
        content = f.read()
    
    print("Delegated A-E Decisions documented:")
    decisions = [
        ("A — Hypothesis approval", "APPROVE" in content),
        ("B — Hypothesis record creation", "APPROVE" in content),
        ("C — Missing-bar policy", "CONDITIONAL" in content),
        ("D — Registration-only authorization", "APPROVE" in content),
        ("E — Backtest execution", "NOT APPROVED" in content),
    ]
    for name, found in decisions:
        status = "✓" if found else "✗"
        print(f"  {status} {name}")
    
    print()
    print("Documentation verification complete.")


if __name__ == "__main__":
    check()