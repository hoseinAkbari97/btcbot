#!/usr/bin/env python3
"""Run all Stage 3AA verification scripts."""

import subprocess
import sys


def run_script(script_name):
    """Run a verification script and return success."""
    result = subprocess.run(
        [sys.executable, f"scripts/{script_name}"],
        capture_output=True,
        text=True
    )
    return result.returncode == 0


def main():
    """Run all Stage 3AA verification scripts."""
    scripts = [
        "verify_documentation.py",
        "verify_delegated_decisions.py",
        "verify_final_report.py",
        "verify_no_trading.py",
        "verify_config_has_fingerprint.py",
        "verify_exp_backtest_id_none.py",
        "verify_exp_hypothesis_bound.py",
        "verify_exp_idempotency.py",
        "verify_no_reserved_data.py",
        "verify_missing_bars.py",
        "verify_warmup_candles.py",
        "verify_hypothesis_fingerprint.py",
        "verify_exp_manifest_none.py",
        "verify_config_fingerprint.py",
        "verify_interval_policy.py",
        "verify_source_ingestion.py",
        "verify_hypothesis_not_overwritten.py",
        "verify_hypothesis_text.py",
        "verify_exp_created_at.py",
        "verify_db_tables.py",
    ]
    
    print("=" * 60)
    print("Stage 3AA Verification Summary")
    print("=" * 60)
    print()
    
    passed = 0
    failed = 0
    
    for script in scripts:
        print(f"Running {script}...")
        if run_script(script):
            print(f"  ✓ {script} PASSED\n")
            passed += 1
        else:
            print(f"  ✗ {script} FAILED\n")
            failed += 1
    
    print("=" * 60)
    print(f"Results: {passed} passed, {failed} failed out of {len(scripts)} scripts")
    print("=" * 60)
    
    if failed == 0:
        print("All Stage 3AA verification scripts PASSED ✓")
        return 0
    else:
        print(f"{failed} scripts FAILED ✗")
        return 1


if __name__ == "__main__":
    sys.exit(main())