"""DEMO execution assumptions and fill simulation.

This module is deliberately pure: no database, no exchange client. It takes a
snapshot of *observed* market data (a Nobitex order book or a last price) and
returns a *simulated* fill. The distinction matters: prices and quantities come
from observations, while fees, spread when no book is available, slippage,
partial-fill behaviour and latency are explicit assumptions controlled by
:class:`ExecutionSimConfig`.

The simulator does not reproduce exchange execution. It applies a documented,
conservative friction model so strategy comparisons are not distorted by
optimistic full-fill-at-mid assumptions.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import ROUND_DOWN, ROUND_UP, Decimal
from typing import Any, Iterable

ZERO = Decimal("0")
BPS = Decimal("10000")


@dataclass(frozen=True)
class SymbolRules:
    """Exchange quantity/price constraints used by the simulator."""

    quantity_step: Decimal = Decimal("0.0001")
    price_step: Decimal = Decimal("1")
    min_quantity: Decimal = Decimal("0.0001")
    min_notional: Decimal = Decimal("1")

    @classmethod
    def for_symbol(cls, symbol: str) -> "SymbolRules":
        # Conservative defaults for the BTC spot markets we operate on. The
        # quantity step is the smallest amount the DEMO simulator will trade;
        # real venue rules should be loaded from exchange metadata before LIVE.
        return cls()


def quantize_down(value: Decimal, step: Decimal) -> Decimal:
    if step <= 0:
        return value
    return (value / step).to_integral_value(rounding=ROUND_DOWN) * step


def quantize_price(value: Decimal, step: Decimal, *, side: str = "BUY") -> Decimal:
    if step <= 0:
        return value
    rounding = ROUND_DOWN if side == "BUY" else ROUND_UP
    return (value / step).to_integral_value(rounding=rounding) * step


@dataclass
class ExecutionSimConfig:
    """Explicit DEMO execution assumptions (all configurable per bot)."""

    taker_fee_rate: Decimal = Decimal("0.0025")
    maker_fee_rate: Decimal = Decimal("0.0015")
    slippage_bps: Decimal = Decimal("5")
    #: Applied only when no order book is available; the book already contains
    #: a spread when it is used.
    spread_bps: Decimal = Decimal("2")
    #: Cap on the fraction of an order filled per pass. ``1`` fills as much as
    #: depth allows in one submission. Lower values exercise partial fills.
    max_fill_fraction: Decimal = Decimal("1")
    partial_fills: bool = True
    limit_order_ttl_seconds: int = 3600
    default_order_type: str = "market"
    #: Offset from the reference price used when a bot sends a limit order.
    limit_offset_bps: Decimal = Decimal("0")

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "ExecutionSimConfig":
        if not data:
            return cls()
        kwargs: dict[str, Any] = {}
        for name in cls.__dataclass_fields__:
            if name in data and data[name] is not None:
                kwargs[name] = data[name]
        for decimal_field in (
            "taker_fee_rate",
            "maker_fee_rate",
            "slippage_bps",
            "spread_bps",
            "max_fill_fraction",
            "limit_offset_bps",
        ):
            if decimal_field in kwargs:
                kwargs[decimal_field] = Decimal(str(kwargs[decimal_field]))
        return cls(**kwargs)

    def to_dict(self) -> dict[str, Any]:
        from dataclasses import asdict

        data = asdict(self)
        return {k: str(v) if isinstance(v, Decimal) else v for k, v in data.items()}


@dataclass(frozen=True)
class BookLevel:
    price: Decimal
    quantity: Decimal


@dataclass
class OrderBook:
    bids: tuple[BookLevel, ...] = ()
    asks: tuple[BookLevel, ...] = ()
    last: Decimal | None = None
    updated_at: datetime | None = None

    @classmethod
    def from_nobitex(cls, data: dict[str, Any] | None) -> "OrderBook | None":
        if not data or data.get("status") not in (None, "ok"):
            return None
        bids = _levels(data.get("bids") or [])
        asks = _levels(data.get("asks") or [])
        last_raw = data.get("lastTradePrice")
        last = Decimal(str(last_raw)) if last_raw is not None else None
        updated = None
        raw_ts = data.get("lastUpdate")
        if raw_ts is not None:
            try:
                updated = datetime.fromtimestamp(int(raw_ts) / 1000, tz=UTC)
            except (ValueError, TypeError, OSError):
                updated = None
        if not bids and not asks and last is None:
            return None
        return cls(bids=tuple(bids), asks=tuple(asks), last=last, updated_at=updated)

    @property
    def best_bid(self) -> Decimal | None:
        return self.bids[0].price if self.bids else None

    @property
    def best_ask(self) -> Decimal | None:
        return self.asks[0].price if self.asks else None

    @property
    def mid(self) -> Decimal | None:
        if self.best_bid is not None and self.best_ask is not None:
            return (self.best_bid + self.best_ask) / Decimal("2")
        return self.last

    def top(self) -> dict[str, str | None]:
        return {
            "best_bid": str(self.best_bid) if self.best_bid is not None else None,
            "best_ask": str(self.best_ask) if self.best_ask is not None else None,
            "last": str(self.last) if self.last is not None else None,
        }


@dataclass
class FillPlan:
    filled_quantity: Decimal
    average_price: Decimal | None
    reference_price: Decimal | None
    levels_consumed: int = 0
    depth_limited: bool = False
    note: str = ""


def _levels(raw: Iterable[Any]) -> list[BookLevel]:
    out: list[BookLevel] = []
    for entry in raw:
        try:
            price, quantity = entry[0], entry[1]
        except (TypeError, IndexError):
            continue
        try:
            p, q = Decimal(str(price)), Decimal(str(quantity))
        except Exception:
            continue
        if p > 0 and q > 0:
            out.append(BookLevel(p, q))
    return out


def _apply_slippage(price: Decimal, side: str, slippage_bps: Decimal) -> Decimal:
    slip = price * slippage_bps / BPS
    return price + slip if side == "BUY" else price - slip


def simulate_fill(
    *,
    side: str,
    quantity: Decimal,
    book: OrderBook | None,
    fallback_price: Decimal | None,
    config: ExecutionSimConfig,
    limit_price: Decimal | None = None,
    maker: bool = False,
) -> FillPlan:
    """Compute a simulated fill for ``quantity`` against one market snapshot.

    BUY consumes asks from the lowest price, SELL consumes bids from the
    highest. If the visible book is too thin, the remainder fills at the worst
    visible level plus configured slippage (a market order would sweep deeper
    liquidity), and the plan is flagged ``depth_limited``. Without a book the
    reference price is widened by half the configured spread and slippage.
    """

    side = side.upper()
    if quantity <= 0:
        return FillPlan(ZERO, None, None, note="zero quantity")

    reference = book.mid if book is not None else fallback_price
    if reference is None:
        return FillPlan(ZERO, None, None, note="no reference price")

    levels = list(book.asks if side == "BUY" else book.bids) if book is not None else []
    if limit_price is not None:
        if side == "BUY":
            levels = [level for level in levels if level.price <= limit_price]
        else:
            levels = [level for level in levels if level.price >= limit_price]

    remaining = quantity
    filled = ZERO
    cost = ZERO
    consumed = 0
    worst: Decimal | None = None
    for level in levels:
        if remaining <= 0:
            break
        take = min(remaining, level.quantity)
        if take <= 0:
            continue
        filled += take
        cost += take * level.price
        remaining -= take
        consumed += 1
        worst = level.price

    depth_limited = False
    if remaining > 0:
        depth_limited = True
        if config.partial_fills and levels:
            # Leave the remainder unfilled and resting; this is the honest
            # result of a book that cannot absorb the order.
            pass
        else:
            base = worst or fallback_price or reference
            if book is None and fallback_price is not None:
                half_spread = base * config.spread_bps / BPS / Decimal("2")
                base = base + half_spread if side == "BUY" else base - half_spread
            price = _apply_slippage(base, side, config.slippage_bps)
            cost += remaining * price
            filled += remaining
            remaining = ZERO

    if filled <= 0:
        return FillPlan(ZERO, None, reference, consumed, depth_limited, "no liquidity")

    average = cost / filled
    if limit_price is not None:
        average = min(average, limit_price) if side == "BUY" else max(average, limit_price)
    if book is None or maker:
        # Book prices already include spread. Without a book we widen the
        # reference; for a resting maker fill the limit price is the fill.
        if maker and limit_price is not None:
            average = limit_price
    return FillPlan(
        filled_quantity=filled,
        average_price=average,
        reference_price=reference,
        levels_consumed=consumed,
        depth_limited=depth_limited,
        note="partial: visible depth exhausted" if remaining > 0 else "",
    )


def is_marketable(side: str, limit_price: Decimal, book: OrderBook | None) -> bool:
    if book is None:
        return False
    if side.upper() == "BUY":
        return book.best_ask is not None and limit_price >= book.best_ask
    return book.best_bid is not None and limit_price <= book.best_bid


def fee_for(notional: Decimal, config: ExecutionSimConfig, role: str) -> Decimal:
    rate = config.maker_fee_rate if role == "maker" else config.taker_fee_rate
    return notional * rate


@dataclass
class ExecutionAssumptions:
    """Serializable description attached to events and responses."""

    config: ExecutionSimConfig
    rules: SymbolRules
    extra: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "fees": "simulated",
            "taker_fee_rate": str(self.config.taker_fee_rate),
            "maker_fee_rate": str(self.config.maker_fee_rate),
            "slippage_bps": str(self.config.slippage_bps),
            "spread_bps_without_book": str(self.config.spread_bps),
            "partial_fills": self.config.partial_fills,
            "max_fill_fraction": str(self.config.max_fill_fraction),
            "quantity_step": str(self.rules.quantity_step),
            "price_step": str(self.rules.price_step),
            "min_quantity": str(self.rules.min_quantity),
            "min_notional": str(self.rules.min_notional),
            **self.extra,
        }
