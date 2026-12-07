#!/usr/bin/env python3
"""Verify Stage 3AA status."""

import os


def main():
    """Verify status."""
    print("Stage 3AA Current Status:")
    print()
    
    # Check HEAD and origin/main
    import subprocess
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        capture_output=True, text=True, cwd="/home/hakbari/projects/btcbot"
    )
    head = result.stdout.strip()
    
    result2 = subprocess.run(
        ["git", "rev-parse", "origin/main"],
        capture_output=True, text=True, cwd="/home/hakbari/projects/btcbot"
    )
    origin_main = result2.stdout.strip()
    
    print(f"HEAD: {head}")
    print(f"origin/main: {origin_main}")
    print(f"In sync: {'✓' if head == origin_main else '✗'}")
    print()
    
    # A-E Decisions
    dec_path = "docs/STAGE3AA_DELEGATED_OWNER_DECISIONS.md"
    if os.path.exists(dec_path):
        with open(dec_path, "r") as f:
            content = f.read()
        
        print("A-E Decisions:")
        a = "APPROVE" in content and "Hypothesis approval" in content
        b = "APPROVE" in content and "Hypothesis record" in content
        c = "CONDITIONAL" in content
        d = "APPROVE" in content and "Registration-only" in content
        e = "NOT APPROVED" in content
        
        print(f"  A. Hypothesis approval: {'APPROVE' if a else 'FAIL'}")
        print(f"  B. Hypothesis record creation: {'APPROVE' if b else 'FAIL'}")
        print(f"  C. Missing-bar policy: {'CONDITIONAL' if c else 'FAIL'}")
        print(f"  D. Registration-only: {'APPROVE' if d else 'FAIL'}")
        print(f"  E. Backtest execution: {'NOT APPROVED' if e else 'FAIL'}")
    
    print()
    
    # Documentation
    print("Documentation:")
    for f in ["STAGE3AA_DELEGATED_OWNER_DECISIONS.md",
              "STAGE3AA_HYPOTHESIS_AND_REGISTRATION.md",
              "STAGE3AA_FINAL_ACCEPTANCE.md"]:
        exists = os.path.exists(f"docs/{f}")
        print(f"  docs/{f}: {'✓' if exists else '✗'}")
    
    print()
    
    # Final verdict
    acc_path = "docs/STAGE3AA_FINAL_ACCEPTANCE.md"
    if os.path.exists(acc_path):
        with open(acc_path, "r") as f:
            content = f.read()
        
        verdict = "REGISTERED — NOT EXECUTED" in content
        print(f"Final Verdict: {'REGISTERED — NOT EXECUTED ✓' if verdict else 'FAIL ✗'}")


if __name__ == "__main__":
    main()