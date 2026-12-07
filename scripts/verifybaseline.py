#!/usr/bin/env python3
"""Verify baseline status."""

import subprocess
import sys


def main():
    """Check baseline status."""
    # Get baseline
    result = subprocess.run(
        ["git", "log", "--oneline", "7b1e3bc", "-1"],
        capture_output=True,
        text=True,
        cwd="/home/hakbari/projects/btcbot"
    )
    print(f"Baseline 7b1e3bc: {result.stdout.strip() or 'not found'}")
    
    # Get current HEAD
    result2 = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        cwd="/home/hakbari/projects/btcbot"
    )
    head = result2.stdout.strip()
    print(f"Current HEAD: {head}")
    
    # Compare
    result3 = subprocess.run(
        ["git", "merge-base", "--all", "7b1e3bc", "HEAD"],
        capture_output=True,
        text=True,
        cwd="/home/hakbari/projects/btcbot"
    )
    base = result3.stdout.strip()
    print(f"Merge base: {base}")
    
    # Check if 7b1e3bc is an ancestor
    result4 = subprocess.run(
        ["git", "branch", "--contains", "7b1e3bc"],
        capture_output=True,
        text=True,
        cwd="/home/hakbari/projects/btcbot"
    )
    print(f"7b1e3bc is in branch: {result4.stdout.strip()}")


if __name__ == "__main__":
    main()