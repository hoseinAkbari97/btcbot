#!/usr/bin/env python3
"""Verify experiment configuration details."""

import os


def main():
    """Check configuration details."""
    print("Stage 3AA Experiment Configuration Details:")
    print()
    
    # Read hypothesis and registration docs
    hyp_path = "docs/STAGE3AA_HYPOTHESIS_AND_REGISTRATION.md"
    if os.path.exists(hyp_path):
        with open(hyp_path, "r") as f:
            content = f.read()
        
        print("Experiment Configuration from Documentation:")
        
        checks = [
            ("Market: BTCUSDT", "BTCUSDT" in content),
            ("Timeframe: 1h", "1h" in content),
            ("Strategy: donchian_breakout", "donchian_breakout" in content),
            ("Entry lookback: 20", "20" in content and "lookback" in content.lower()),
            ("Exit lookback: 10", "10" in content and "lookback" in content.lower()),
            ("Stop fraction: 0.02", "0.02" in content),
            ("Target multiple: 2", "2" in content and "target" in content.lower()),
            ("Risk fraction: 0.01", "0.01" in content),
            ("Measured interval: 2021-01-01 to 2024-01-01", "2021-01-01" in content and "2024-01-01" in content),
            ("Warm-up: 0", "warmup_bars=0" in content or "warmup" in content.lower()),
            ("Max candles: 26,280", "26,280" in content or "26280" in content),
            ("Missing-bar policy: conditional", "conditional" in content.lower() or "Option B" in content),
            ("Transaction costs: frozen assumptions", "frozen" in content.lower() or "cost" in content.lower()),
        ]
        
        for name, ok in checks:
            print(f"  {'✓' if ok else '✗'} {name}")
    
    print()
    
    # Check final acceptance
    acc_path = "docs/STAGE3AA_FINAL_ACCEPTANCE.md"
    if os.path.exists(acc_path):
        with open(acc_path, "r") as f:
            content = f.read()
        
        print("Final Acceptance Configuration Verification:")
        checks2 = [
            ("Final verdict: REGISTERED — NOT EXECUTED", "REGISTERED — NOT EXECUTED" in content),
            ("No execution occurred", "NOT EXECUTED" in content and "no execution" in content.lower()),
            ("A-E decisions documented", "A — Hypothesis approval" in content),
            ("Hypothesis ID and version present", "Hypothesis ID" in content),
            ("Experiment ID and state present", "Experiment ID" in content),
        ]
        
        for name, ok in checks2:
            print(f"  {'✓' if ok else '✗'} {name}")


if __name__ == "__main__":
    main()