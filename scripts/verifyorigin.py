#!/usr/bin/env python3
"""Verify origin/main status."""

import subprocess
import sys


def main():
    """Check origin/main status."""
    # Get current HEAD
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        cwd="/home/hakbari/projects/btcbot"
    )
    head = result.stdout.strip()
    print(f"HEAD: {head}")
    
    # Get origin/main
    result2 = subprocess.run(
        ["git", "rev-parse", "origin/main"],
        capture_output=True,
        text=True,
        cwd="/home/hakbari/projects/btcbot"
    )
    origin_main = result2.stdout.strip()
    print(f"origin/main: {origin_main}")
    
    # Compare
    if head == origin_main:
        print("HEAD and origin/main are identical ✓")
    else:
        print("HEAD and origin/main differ ✗")
    
    # Get commit count
    result3 = subprocess.run(
        ["git", "log", "--oneline", "origin/main | wc -l"],
        capture_output=True,
        text=True,
        cwd="/home/hakbari/projects/btcbot"
    )
    print(f"Commits on origin/main: {result3.stdout.strip()}")
    
    # Get diff with baseline
    result4 = subprocess.run(
        ["git", "merge-base", "--all", "7b1e3bc", "HEAD"],
        capture_output=True,
        text=True,
        cwd="/home/hakbari/projects/btcbot"
    )
    print(f"Merge base with baseline 7b1e3bc: {result4.stdout.strip()}")


if __name__ == "__main__":
    main()