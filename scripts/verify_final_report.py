#!/usr/bin/env python3
"""Verify the final acceptance report."""

import os


def check():
    """Verify STAGE3AA_FINAL_ACCEPTANCE.md exists and is complete."""
    path = "docs/STAGE3AA_FINAL_ACCEPTANCE.md"
    
    if not os.path.exists(path):
        print(f"File {path} not found!")
        return False
    
    with open(path, "r") as f:
        content = f.read()
    
    print("=== Stage 3AA Final Acceptance Verification ===")
    print()
    
    checks = {
        "Final verdict section": "REGISTERED — NOT EXECUTED" in content,
        "A-E decisions table": "A — Hypothesis approval" in content,
        "Hypothesis record section": "Hypothesis ID" in content,
        "Experiment registration section": "Experiment ID" in content,
        "No execution provenance": "No backtest run" in content.lower(),
        "Documentation created section": "Documentation Created" in content,
        "Commit history": "Commit hashes" in content,
    }
    
    passed = 0
    failed = 0
    
    for name, ok in checks.items():
        status = "✓" if ok else "✗"
        print(f"  {status} {name}")
        if ok:
            passed += 1
        else:
            failed += 1
    
    print()
    print(f"Results: {passed} passed, {failed} failed out of {len(checks)} checks")
    
    if failed == 0:
        print("All Stage 3AA final acceptance verification checks PASSED")
    else:
        print(f"{failed} checks FAILED")
    
    return failed == 0


if __name__ == "__main__":
    success = check()
    sys.exit(0 if success else 1)