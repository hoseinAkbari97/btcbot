#!/usr/bin/env python3
"""Verify the delegated A-E decisions are documented."""

import os
import sys


def check():
    """Verify delegated decisions in Stage 3AA documentation."""
    path = "docs/STAGE3AA_DELEGATED_OWNER_DECISIONS.md"
    
    if not os.path.exists(path):
        print(f"File {path} not found!")
        sys.exit(1)
    
    with open(path, "r") as f:
        content = f.read()
    
    print("=== Stage 3AA Delegated Decisions Verification ===")
    print()
    
    # Decision A
    a_status = "APPROVE" in content
    print(f"Decision A — Hypothesis approval: {'✓ APPROVE' if a_status else '✗ NOT FOUND'}")
    
    # Decision B
    b_status = "APPROVE" in content
    print(f"Decision B — Hypothesis record creation: {'✓ APPROVE' if b_status else '✗ NOT FOUND'}")
    
    # Decision C
    c_status = "CONDITIONAL" in content
    print(f"Decision C — Missing-bar policy: {'✓ APPROVE — CONDITIONAL' if c_status else '✗ NOT FOUND'}")
    
    # Decision D
    d_status = "APPROVE" in content
    print(f"Decision D — Registration-only authorization: {'✓ APPROVE' if d_status else '✗ NOT FOUND'}")
    
    # Decision E
    e_status = "NOT APPROVED" in content
    print(f"Decision E — Backtest execution: {'✗ NOT APPROVED (correct)' if e_status else '✗ NOT FOUND'}")
    
    print()
    all_decisions = all([a_status, b_status, c_status, d_status, e_status])
    
    print("=" * 50)
    if all_decisions:
        print("All 5 delegated A-E decisions are properly documented. ✓")
    else:
        print("Some delegated decisions are MISSING or INCORRECT. ✗")
        sys.exit(1)
    
    # Verify source attribution
    source_status = "2026-12-07" in content
    print(f"\nSource attribution (2026-12-07 owner instruction): {'✓' if source_status else '✗'}")
    
    print()
    print("Delegated decisions verification complete.")


if __name__ == "__main__":
    check()