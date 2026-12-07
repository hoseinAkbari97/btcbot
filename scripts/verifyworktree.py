#!/usr/bin/env python3
"""Verify worktree status."""

import subprocess
import sys


def main():
    """Check worktree status."""
    # Get status
    result = subprocess.run(
        ["git", "status"],
        capture_output=True,
        text=True,
        cwd="/home/hakbari/projects/btcbot"
    )
    print("Worktree status:")
    print(result.stdout)
    
    # Get diff with staged
    result2 = subprocess.run(
        ["git", "diff", "--stat"],
        capture_output=True,
        text=True,
        cwd="/home/hakbari/projects/btcbot"
    )
    print(f"Staged changes: {result2.stdout.strip() or 'none'}")
    
    # Get diff with unstaged
    result3 = subprocess.run(
        ["git", "diff", "--stat", "--cached"],
        capture_output=True,
        text=True,
        cwd="/home/hakbari/projects/btcbot"
    )
    print(f"Unstaged changes: {result3.stdout.strip() or 'none'}")


if __name__ == "__main__":
    main()