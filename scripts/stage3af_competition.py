#!/usr/bin/env python
"""Create, start and inspect the three Stage 3AF DEMO competition agents.

Usage (backend must be running):
    python scripts/stage3af_competition.py create
    python scripts/stage3af_competition.py start
    python scripts/stage3af_competition.py status
    python scripts/stage3af_competition.py stop

The script is idempotent: fixed bot ids are reused, so running it twice does
not create duplicate agents. An existing bot keeps its stored configuration;
editing this file and re-running ``create`` does not update a live bot.
It never enables LIVE trading and never touches the research dataset.
"""

from __future__ import annotations

import argparse
import json
import sys

import httpx

BASE = "http://localhost:8000/api/v1/trading"

RISK = {
    "risk_per_trade": 0.01,
    "max_quote_per_trade": 250,
    "max_position_size": 250,
    "max_capital_allocation": 500,
    "max_simultaneous_positions": 1,
    "max_daily_loss": 30,
    "max_drawdown": 50,
    "max_consecutive_losses": 4,
    "stop_loss_pct": 2,
    "take_profit_pct": 4,
    "trailing_stop": False,
    "min_time_between_orders_seconds": 300,
    "max_order_frequency_per_hour": 4,
    "min_order_size": 1,
    "stale_data_seconds": 180,
    "max_consecutive_errors": 5,
}

EXECUTION = {
    "taker_fee_rate": 0.0025,
    "maker_fee_rate": 0.0015,
    "slippage_bps": 5,
    "spread_bps": 2,
    "partial_fills": True,
    "max_fill_fraction": 1,
    "limit_order_ttl_seconds": 3600,
    "default_order_type": "market",
}

BOTS = [
    {
        "bot_id": "comp_donchian",
        "strategy_name": "donchian_breakout",
        "strategy_params": {"lookback": 20},
    },
    {
        "bot_id": "comp_ma_trend",
        "strategy_name": "ma_trend",
        "strategy_params": {"fast": 5, "slow": 20},
    },
    {
        "bot_id": "comp_mean_reversion",
        "strategy_name": "mean_reversion",
        "strategy_params": {"period": 20, "threshold_pct": 1.5},
    },
]


def payload(bot: dict) -> dict:
    return {
        **bot,
        "account_id": "competition",
        "mode": "DEMO",
        "symbol": "BTCUSDT",
        "timeframe": "1h",
        "initial_capital": 1000,
        "risk_config": RISK,
        "execution_config": EXECUTION,
        "live_enabled": False,
    }


def create(client: httpx.Client) -> None:
    for bot in BOTS:
        response = client.post(f"{BASE}/bots", json=payload(bot))
        response.raise_for_status()
        data = response.json()
        print(f"created/reused {data['id']}: {data['strategy_name']} {data['symbol']} {data['timeframe']}")


def start(client: httpx.Client) -> None:
    response = client.post(
        f"{BASE}/bots/start-all-demo",
        params={"symbol": "BTCUSDT", "timeframe": "1h", "account_id": "competition"},
    )
    response.raise_for_status()
    print(json.dumps(response.json(), indent=2))


def stop(client: httpx.Client) -> None:
    for bot in BOTS:
        response = client.post(f"{BASE}/bots/{bot['bot_id']}/stop")
        if response.status_code == 404:
            print(f"{bot['bot_id']}: not running")
        else:
            response.raise_for_status()
            print(f"{bot['bot_id']}: stopped")


def status(client: httpx.Client) -> None:
    response = client.get(
        f"{BASE}/bots",
        params={"symbol": "BTCUSDT", "timeframe": "1h", "account_id": "competition"},
    )
    response.raise_for_status()
    bots = response.json()
    for bot in sorted(bots, key=lambda b: b["id"]):
        print(
            f"{bot['id']:<22} {bot['strategy_name']:<20} {bot['status']:<10} "
            f"cap={bot['initial_capital']} mode={bot['mode']}"
        )
        detail = client.get(f"{BASE}/bots/{bot['id']}/status").json()
        if detail.get("status") != "NOT_LOADED":
            health = detail.get("health", {})
            portfolio = detail.get("portfolio") or {}
            print(
                f"  health={health.get('state')} price={health.get('last_price')} "
                f"candle_fresh={health.get('candle_fresh')} equity={portfolio.get('equity')} "
                f"realized={portfolio.get('realized_pnl')} position={portfolio.get('position_quantity')}"
            )
    performance = client.get(
        f"{BASE}/performance", params={"symbol": "BTCUSDT", "timeframe": "1h"}
    )
    performance.raise_for_status()
    print("\nPerformance:")
    for row in performance.json():
        print(
            f"  {row['bot_id']:<22} net={row['net_pnl']:<12} return={row['return_pct']}% "
            f"trades={row['trade_count']} fees={row['fees']} health={row['health']}"
        )
    bench = client.get(
        f"{BASE}/benchmark",
        params={"symbol": "BTCUSDT", "timeframe": "1h", "capital": 1000},
    )
    bench.raise_for_status()
    b = bench.json()
    if b.get("available"):
        print(
            f"\nBenchmark: net={b['net_pnl']} return={b['net_return_pct']}% "
            f"fees={b['fees']} orders={b['orders_placed']}"
        )
    else:
        print(f"\nBenchmark unavailable: {b.get('reason')}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "command", choices=["create", "start", "status", "stop", "setup"], default="setup", nargs="?"
    )
    parser.add_argument("--base", default="http://localhost:8000")
    args = parser.parse_args()
    global BASE
    BASE = args.base.rstrip("/") + "/api/v1/trading"

    with httpx.Client(timeout=30) as client:
        try:
            if args.command in ("create", "setup"):
                create(client)
            if args.command in ("start", "setup"):
                start(client)
            if args.command in ("status", "setup"):
                status(client)
            if args.command == "stop":
                stop(client)
        except httpx.HTTPError as exc:
            print(f"request failed: {exc}", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
