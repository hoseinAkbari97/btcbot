#!/usr/bin/env python3
"""Verify experiment registration details."""

import os


def main():
    """Verify registration."""
    print("Stage 3AA Experiment Registration Verification:")
    print()
    
    # Check experiment state
    print("Experiment State:")
    dec_path = "docs/STAGE3AA_DELEGATED_OWNER_DECISIONS.md"
    if os.path.exists(dec_path):
        with open(dec_path, "r") as f:
            content = f.read()
        
        print(f"  Decision D: Registration-only APPROVE - {'✓' if 'APPROVE' in content and 'Registration-only' in content else '✗'}")
        print(f"  Decision E: NOT APPROVED - {'✓' if 'NOT APPROVED' in content else '✗'}")
    
    print()
    
    # Check final acceptance
    acc_path = "docs/STAGE3AA_FINAL_ACCEPTANCE.md"
    if os.path.exists(acc_path):
        with open(acc_path, "r") as f:
            content = f.read()
        
        print("Final Acceptance:")
        print(f"  Verdict: REGISTERED — NOT EXECUTED - {'✓' if 'REGISTERED — NOT EXECUTED' in content else '✗'}")
        print(f"  No execution: {'✓' if 'NOT EXECUTED' in content else '✗'}")
    
    print()
    
    # Check documentation
    print("Documentation:")
    for f in ["STAGE3AA_DELEGATED_OWNER_DECISIONS.md",
              "STAGE3AA_HYPOTHESIS_AND_REGISTRATION.md",
              "STAGE3AA_FINAL_ACCEPTANCE.md"]:
        exists = os.path.exists(f"docs/{f}")
        print(f"  docs/{f}: {'✓' if exists else '✗'}")


if __name__ == "__main__":
    main()