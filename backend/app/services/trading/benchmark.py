"""Buy-and-hold benchmark for the DEMO competition.

The benchmark is a calculation, not a bot: it never creates an order, position
or fill. It uses the same observed market data window and the same fee
assumption as the simulated strategies so the comparison is like-for-like.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, UTC
from decimal import Decimal
from typing import Any

from app.services.trading.simulation import BPS, ExecutionSimConfig

TIMEFRAME_RESOLUTION = {
    "1m": "1",
    "3m": "3",
    "5m": "5",
    "15m": "15",
    "30m": "30",
    "1h": "60",
    "2h": "120",
    "4h": "240",
    "6h": "360",
    "12h": "720",
    "1d": "1D",
}


@dataclass(frozen=True)
class BenchmarkBar:
    open_time: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal


def buy_and_hold(
    bars: list[BenchmarkBar],
    *,
    capital: Decimal,
    fee_rate: Decimal,
) -> dict[str, Any]:
    if len(bars) < 1 or capital <= 0:
        return {
            "available": False,
            "reason": "insufficient market data for the requested interval",
            "bars": len(bars),
        }
    entry = bars[0].open
    exit_price = bars[-1].close
    if entry <= 0:
        return {"available": False, "reason": "invalid starting price", "bars": len(bars)}

    units = capital / (entry * (Decimal("1") + fee_rate))
    entry_fee = units * entry * fee_rate
    exit_notional = units * exit_price
    exit_fee = exit_notional * fee_rate
    final_value = exit_notional - exit_fee
    net_pnl = final_value - capital
    gross_return = (exit_price - entry) / entry * Decimal("100")
    net_return = net_pnl / capital * Decimal("100")

    peak = Decimal("0")
    max_drawdown = Decimal("0")
    curve: list[dict[str, str]] = []
    for bar in bars:
        value = units * bar.close
        peak = max(peak, value)
        if peak > 0:
            max_drawdown = max(max_drawdown, (peak - value) / peak * Decimal("100"))
        curve.append({"t": bar.open_time.isoformat(), "equity": str(value)})

    return {
        "available": True,
        "strategy": "buy_and_hold",
        "orders_placed": 0,
        "initial_capital": str(capital),
        "entry_price": str(entry),
        "exit_price": str(exit_price),
        "quantity": str(units),
        "entry_fee": str(entry_fee),
        "exit_fee": str(exit_fee),
        "fees": str(entry_fee + exit_fee),
        "gross_pnl": str(units * (exit_price - entry)),
        "net_pnl": str(net_pnl),
        "gross_return_pct": str(round(gross_return, 4)),
        "net_return_pct": str(round(net_return, 4)),
        "final_equity": str(final_value),
        "max_drawdown_pct": str(round(max_drawdown, 4)),
        "fee_rate": str(fee_rate),
        "bars": len(bars),
        "start": bars[0].open_time.isoformat(),
        "end": bars[-1].open_time.isoformat(),
        "note": "Calculated from observed candles; no exchange orders were placed.",
        "curve": curve,
    }


def from_udf(data: dict[str, Any]) -> list[BenchmarkBar]:
    if data.get("s") not in (None, "ok"):
        return []
    times = data.get("t") or []
    bars: list[BenchmarkBar] = []
    for index, ts in enumerate(times):
        try:
            bars.append(
                BenchmarkBar(
                    open_time=datetime.fromtimestamp(int(ts), tz=UTC),
                    open=Decimal(str(data["o"][index])),
                    high=Decimal(str(data["h"][index])),
                    low=Decimal(str(data["l"][index])),
                    close=Decimal(str(data["c"][index])),
                )
            )
        except (KeyError, IndexError, ValueError, TypeError):
            continue
    return bars


def _resolution_seconds(timeframe: str) -> int:
    mapping = {"1m": 60, "3m": 180, "5m": 300, "15m": 900, "30m": 1800, "1h": 3600, "2h": 7200, "4h": 14400, "6h": 21600, "12h": 43200, "1d": 86400}
    return mapping.get(timeframe, 3600)


async def fetch_benchmark(
    adapter: Any,
    *,
    symbol: str,
    timeframe: str,
    start: datetime,
    end: datetime | None,
    capital: Decimal,
    config: ExecutionSimConfig | None = None,
) -> dict[str, Any]:
    config = config or ExecutionSimConfig()
    resolution = TIMEFRAME_RESOLUTION.get(timeframe)
    if resolution is None:
        return {"available": False, "reason": f"unsupported timeframe {timeframe!r}"}
    if adapter is None:
        return {"available": False, "reason": "no market-data adapter available"}
    now = end or datetime.now(UTC)
    # Align the window to the venue's bar boundary: a mid-bar start can return
    # no candle at all for a competition that has just launched.
    seconds = _resolution_seconds(timeframe)
    aligned_start = datetime.fromtimestamp(
        int(start.timestamp()) // seconds * seconds, tz=UTC
    )
    data = await adapter.get_ohlcv(
        symbol,
        resolution,
        from_ts=int(aligned_start.timestamp()),
        to_ts=int(now.timestamp()),
        countback=None,
    )
    bars = from_udf(data)
    result = buy_and_hold(bars, capital=capital, fee_rate=config.taker_fee_rate)
    result["symbol"] = symbol
    result["timeframe"] = timeframe
    result["source"] = "nobitex_udf"
    return result
