#!/usr/bin/env python3
"""Verify git status."""

import subprocess
import sys


def main():
    """Check git status."""
    result = subprocess.run(
        ["git", "log", "--oneline", "-1"],
        capture_output=True,
        text=True,
        cwd="/home/hakbari/projects/btcbot"
    )
    print(f"Latest commit: {result.stdout.strip()}")
    
    result2 = subprocess.run(
        ["git", "status", "--short"],
        capture_output=True,
        text=True,
        cwd="/home/hakbari/projects/btcbot"
    )
    print(f"Git status:\n{result2.stdout}")
    
    result3 = subprocess.run(
        ["git", "branch", "-a"],
        capture_output=True,
        text=True,
        cwd="/home/hakbari/projects/btcbot"
    )
    print(f"Branches:\n{result3.stdout}")


if __name__ == "__main__":
    main()