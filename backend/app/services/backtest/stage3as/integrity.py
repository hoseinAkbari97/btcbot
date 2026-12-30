"""Stage 3AW artifact canonicalization, period, and event reconciliation.

This module owns the trust-boundary primitives used when an evaluation artifact
is accepted from outside the generating process.  It is intentionally free of
reporting and statistics: artifacts must pass these checks before any count or
gate is derived.
"""

from __future__ import annotations

import copy
import hashlib
import math
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal, InvalidOperation
from functools import lru_cache
from typing import Any, cast

from app.schemas.market_data import CandleData, Timeframe
from app.services.backtest.stage3aq import (
    COST_SCENARIOS,
    PREREGISTRATION_SHA256,
    STRATEGY_ID,
    STRATEGY_VERSION,
    CostScenario,
    Trade,
)

from .config import (
    _FROZEN_CANONICAL_JSON,
    _FROZEN_CONFIG_FIELDS,
    AUTHORIZED_PERIODS,
    BENCHMARK_METHOD_VERSION,
    EXPECTED_PERIOD_BARS,
    FORBIDDEN_PERIODS,
    FROZEN_CONFIG,
    FROZEN_CONFIG_HASH,
    FROZEN_COST_SCENARIOS,
    H4_INTERVAL_SECONDS,
    HARNESS_VERSION,
    SPLITS,
    STATISTICS_METHOD_VERSION,
    FrozenConfigurationError,
    _serialize_canonical,
    artifact_config_dict,
    canonical_dict_for_config,
    validate_config,
)

_DECIMAL_RE = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$")
_H4 = timedelta(seconds=H4_INTERVAL_SECONDS)

TRADE_FIELDS = frozenset(Trade.__dataclass_fields__)
TRADE_INTEGER_FIELDS = frozenset(
    {
        "trade_id",
        "signal_bar_index",
        "entry_bar_index",
        "exit_bar_index",
        "holding_bars",
    }
)
TRADE_TIMESTAMP_FIELDS = frozenset(
    {
        "signal_timestamp",
        "entry_execution_timestamp",
        "exit_signal_timestamp",
        "exit_execution_timestamp",
    }
)
TRADE_DECIMAL_FIELDS = frozenset(
    {
        "entry_reference_price",
        "entry_price",
        "exit_reference_price",
        "exit_price",
        "quantity",
        "entry_notional",
        "initial_stop_trigger",
        "initial_stop_fill",
        "target_price",
        "planned_risk_amount",
        "initial_risk_amount",
        "effective_risk_at_entry_pct",
        "gross_pnl",
        "fees",
        "entry_fee",
        "exit_fee",
        "spread_cost",
        "slippage_cost",
        "impact_cost",
        "total_cost",
        "net_pnl",
        "realized_r",
    }
)
EXIT_REASONS = frozenset(
    {
        "stop_loss",
        "target",
        "trend_break",
        "time_exit",
        "end_of_data_liquidation",
    }
)
SCHEDULED_EXIT_REASONS = frozenset({"target", "trend_break", "time_exit"})
CAP_TOKENS = frozenset({"risk", "exposure", "cash"})
SKIPPED_ENTRY_REASONS = frozenset(
    {
        "minimum_target_gross_move",
        "non_positive_stop",
        "non_positive_risk",
        "minimum_notional",
        "cash",
    }
)
EVENT_TYPES = frozenset(
    {"entry_signal", "entry_skipped", "entry_filled", "exit_scheduled", "exit_filled"}
)
_EVENT_DECIMAL_FIELDS = frozenset(
    {
        "close",
        "atr",
        "target",
        "entry",
        "entry_price",
        "quantity",
        "notional",
        "stop",
        "fill",
        "net_pnl",
    }
)


@dataclass(frozen=True)
class PeriodWindow:
    label: str
    start: datetime
    end_exclusive: datetime
    bars_processed: int


@lru_cache(maxsize=16384)
def _canonical_decimal_text(text: str) -> str:
    if not text or _DECIMAL_RE.fullmatch(text) is None:
        raise ValueError("not a valid exact decimal string")
    try:
        decimal = Decimal(text)
    except InvalidOperation as exc:
        raise ValueError("not a valid exact decimal string") from exc
    if not decimal.is_finite():
        raise ValueError("must be finite")
    if decimal.is_zero():
        return "0"
    sign, digits, exponent = decimal.as_tuple()
    if type(exponent) is not int:
        raise ValueError("must be finite")
    if len(digits) > 2000 or abs(exponent) > 2000:
        raise ValueError("decimal precision/exponent is unsupported")
    digit_text = "".join(str(digit) for digit in digits)
    if exponent >= 0:
        result = digit_text + ("0" * exponent)
    else:
        point = len(digit_text) + exponent
        if point <= 0:
            result = "0." + ("0" * (-point)) + digit_text
        else:
            result = digit_text[:point] + "." + digit_text[point:]
    if "." in result:
        result = result.rstrip("0").rstrip(".")
    if result == "":
        result = "0"
    return ("-" if sign else "") + result


def canonical_decimal_string(value: object, *, field_name: str) -> str:
    """Return an exact, context-free canonical decimal representation.

    Decimal values are normalized by removing only insignificant leading and
    trailing zeros.  No rounding, context arithmetic, or binary float formatting
    is ever used.
    """

    if type(value) is bool:
        raise ValueError(f"{field_name} must be an exact decimal string, not bool")
    if type(value) is float:
        raise ValueError(f"{field_name} must not be a binary floating-point value")
    if type(value) is str:
        text = value.strip()
        try:
            return _canonical_decimal_text(text)
        except ValueError as exc:
            raise ValueError(f"{field_name} {exc}") from exc
    if type(value) is Decimal:
        decimal = value
    elif type(value) is int:
        decimal = Decimal(value)
    else:
        raise ValueError(f"{field_name} must be an exact decimal value")
    if not decimal.is_finite():
        raise ValueError(f"{field_name} must be finite")
    if decimal.is_zero():
        return "0"
    sign, digits, exponent = decimal.as_tuple()
    if type(exponent) is not int:
        raise ValueError(f"{field_name} must be finite")
    if len(digits) > 2000 or abs(exponent) > 2000:
        raise ValueError(f"{field_name} decimal precision/exponent is unsupported")
    digit_text = "".join(str(digit) for digit in digits)
    if exponent >= 0:
        result = digit_text + ("0" * exponent)
    else:
        point = len(digit_text) + exponent
        if point <= 0:
            result = "0." + ("0" * (-point)) + digit_text
        else:
            result = digit_text[:point] + "." + digit_text[point:]
    if "." in result:
        result = result.rstrip("0").rstrip(".")
    if result == "":
        result = "0"
    return ("-" if sign else "") + result


def _decimal_value(value: object, *, field_name: str) -> Decimal:
    canonical = canonical_decimal_string(value, field_name=field_name)
    return Decimal(canonical)


def market_data_closes_digest(closes: Sequence[str]) -> str:
    """Canonical SHA-256 commitment to the per-bar close evidence."""

    digest = hashlib.sha256()
    digest.update(b"stage3ba-candle-closes-v1\n")
    for index, close in enumerate(closes):
        if (
            type(close) is not str
            or canonical_decimal_string(close, field_name=f"candle_closes[{index}]") != close
        ):
            raise ValueError("candle close evidence must use canonical exact decimal strings")
        digest.update(close.encode("ascii"))
        digest.update(b"\n")
    return digest.hexdigest()


def parse_timestamp(value: object, *, field_name: str) -> datetime:
    """Parse an unambiguous UTC-aware ISO timestamp and normalize to UTC."""

    if type(value) is not str or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty ISO timestamp string")
    text = value.strip()
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    try:
        stamp = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"{field_name} is not a valid ISO timestamp") from exc
    if stamp.tzinfo is None or stamp.utcoffset() is None:
        raise ValueError(f"{field_name} must be UTC-aware; naive timestamps are ambiguous")
    return stamp.astimezone(UTC)


def canonical_timestamp(value: object, *, field_name: str) -> str:
    return parse_timestamp(value, field_name=field_name).astimezone(UTC).isoformat()


def canonical_cap_binding(value: object, *, field_name: str) -> str:
    if type(value) is not str or not value:
        raise ValueError(f"{field_name} must be a non-empty string")
    tokens = value.split("+")
    if any(not token for token in tokens):
        raise ValueError(f"{field_name} contains an empty binding token")
    if len(set(tokens)) != len(tokens):
        raise ValueError(f"{field_name} contains duplicate binding tokens")
    if any(token not in CAP_TOKENS for token in tokens):
        raise ValueError(f"{field_name} contains an unknown binding token")
    return "+".join(sorted(tokens))


def canonicalize_trade_record(
    row: object,
    *,
    label: str,
    index: int,
) -> dict[str, Any]:
    if type(row) is not dict:
        raise ValueError(f"{label} trade {index} is not an object")
    if set(row) != TRADE_FIELDS:
        raise ValueError(f"{label} trade {index} fields do not match Trade schema")
    canonical: dict[str, Any] = {}
    for field in Trade.__dataclass_fields__:
        value = row[field]
        if field in TRADE_INTEGER_FIELDS:
            if type(value) is not int:
                raise ValueError(f"{label} trade {index} field {field} must be an integer")
            canonical[field] = value
        elif field in TRADE_TIMESTAMP_FIELDS:
            if field == "exit_signal_timestamp" and value is None:
                canonical[field] = None
            else:
                canonical[field] = canonical_timestamp(
                    value, field_name=f"{label} trade {index} {field}"
                )
        elif field in TRADE_DECIMAL_FIELDS:
            canonical[field] = canonical_decimal_string(
                value, field_name=f"{label} trade {index} {field}"
            )
        elif field == "exit_reason":
            if type(value) is not str or value not in EXIT_REASONS:
                raise ValueError(f"{label} trade {index} has an invalid exit_reason")
            canonical[field] = value
        elif field == "cap_binding":
            canonical[field] = canonical_cap_binding(
                value, field_name=f"{label} trade {index} cap_binding"
            )
        else:  # pragma: no cover - guards future Trade schema additions
            raise ValueError(f"{label} trade {index} has an unhandled field {field}")
    return canonical


def trade_execution_identity(record: dict[str, Any]) -> tuple[Any, ...]:
    """Non-economic execution identity of a completed trade.

    Two records with the same signal/entry/exit execution occurrence are the
    same trade even if their identifiers or decimal formatting differ.  If any
    economically meaningful field differs, callers reject the conflict.
    """

    return (
        record["signal_bar_index"],
        record["entry_bar_index"],
        record["exit_bar_index"],
        record["signal_timestamp"],
        record["entry_execution_timestamp"],
        record["exit_execution_timestamp"],
    )


def trade_payload_without_id(record: dict[str, Any]) -> tuple[tuple[str, Any], ...]:
    return tuple(sorted((key, value) for key, value in record.items() if key != "trade_id"))


def canonicalize_trades(rows: object, *, label: str) -> list[dict[str, Any]]:
    if type(rows) is not list:
        raise ValueError(f"{label} artifact trades must be a list")
    canonical_rows: list[dict[str, Any]] = []
    seen_ids: set[int] = set()
    seen_identities: dict[tuple[Any, ...], dict[str, Any]] = {}
    for index, row in enumerate(rows):
        record = canonicalize_trade_record(row, label=label, index=index)
        trade_id = record["trade_id"]
        if trade_id in seen_ids:
            raise ValueError(f"{label} trade {index} has duplicate/invalid trade_id")
        seen_ids.add(trade_id)
        identity = trade_execution_identity(record)
        if identity in seen_identities:
            previous = seen_identities[identity]
            if trade_payload_without_id(record) == trade_payload_without_id(previous):
                raise ValueError(f"{label} trade {index} duplicates an existing trade")
            raise ValueError(f"{label} trade {index} conflicts with an existing trade identity")
        seen_identities[identity] = record
        canonical_rows.append(record)
    return canonical_rows


@dataclass(frozen=True)
class PeriodMetadata:
    label: str
    start: datetime
    end_exclusive: datetime
    bars_processed: int


def extract_period_metadata(output: dict[str, Any], *, expected_label: str) -> PeriodMetadata:
    """Validate the basic serialized period schema before canonicalization."""
    if expected_label not in SPLITS or expected_label not in EXPECTED_PERIOD_BARS:
        raise ValueError(f"unsupported evaluation period: {expected_label}")
    period = output.get("period")
    if type(period) is not dict:
        raise ValueError(f"{expected_label} artifact is missing period data")
    if set(period) != _PERIOD_KEYS:
        raise ValueError(f"{expected_label} period schema mismatch")
    if type(period.get("label")) is not str or period.get("label") != expected_label:
        raise ValueError(f"expected {expected_label} artifact")
    try:
        actual_start = parse_timestamp(period["start"], field_name=f"{expected_label} period start")
        actual_end = parse_timestamp(
            period["end_exclusive"], field_name=f"{expected_label} period end_exclusive"
        )
        bars_processed = period["bars_processed"]
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"{expected_label} artifact has invalid period metadata") from exc
    if type(bars_processed) is not int or bars_processed <= 0:
        raise ValueError(f"{expected_label} artifact has invalid period metadata")
    if period.get("authorized_historical_period") is not True:
        raise ValueError(f"{expected_label} artifact is not marked as an authorized period")
    if period.get("test_period_touched") is not False:
        raise ValueError(f"{expected_label} artifact touched the untouched test period")
    if period.get("quarantine_touched") is not False:
        raise ValueError(f"{expected_label} artifact touched quarantine")
    return PeriodMetadata(
        label=expected_label,
        start=actual_start,
        end_exclusive=actual_end,
        bars_processed=bars_processed,
    )


def validate_period_window(
    output: dict[str, Any],
    *,
    expected_label: str,
) -> PeriodWindow:
    metadata = extract_period_metadata(output, expected_label=expected_label)
    actual_start = metadata.start
    actual_end = metadata.end_exclusive
    bars_processed = metadata.bars_processed
    split_start, split_end = SPLITS[expected_label]
    if actual_start != split_start or actual_end != split_end:
        raise ValueError(
            f"{expected_label} period metadata does not match the frozen Stage 3AP split"
        )
    expected_bars = EXPECTED_PERIOD_BARS[expected_label]
    if bars_processed != expected_bars:
        raise ValueError(
            f"{expected_label} period bars_processed must equal frozen {expected_bars}"
        )
    if split_start + _H4 * bars_processed != split_end:
        raise ValueError(f"{expected_label} frozen period boundary/bar count is inconsistent")
    return PeriodWindow(
        label=expected_label,
        start=split_start,
        end_exclusive=split_end,
        bars_processed=bars_processed,
    )


def validate_trade_time_and_bar(
    record: dict[str, Any],
    *,
    window: PeriodWindow,
    index: int,
) -> None:
    label = window.label
    signal_time = parse_timestamp(
        record["signal_timestamp"], field_name=f"{label} trade {index} signal_timestamp"
    )
    entry_time = parse_timestamp(
        record["entry_execution_timestamp"],
        field_name=f"{label} trade {index} entry_execution_timestamp",
    )
    exit_time = parse_timestamp(
        record["exit_execution_timestamp"],
        field_name=f"{label} trade {index} exit_execution_timestamp",
    )
    exit_signal_time = (
        None
        if record["exit_signal_timestamp"] is None
        else parse_timestamp(
            record["exit_signal_timestamp"],
            field_name=f"{label} trade {index} exit_signal_timestamp",
        )
    )
    if not (window.start <= entry_time < window.end_exclusive):
        raise ValueError(f"{label} trade {index} lies outside its source period")
    if not (window.start <= exit_time <= window.end_exclusive):
        raise ValueError(f"{label} trade {index} exit lies outside its source period")
    signal_index = record["signal_bar_index"]
    entry_index = record["entry_bar_index"]
    exit_index = record["exit_bar_index"]
    if not (0 <= signal_index <= entry_index <= exit_index < window.bars_processed):
        raise ValueError(f"{label} trade {index} has invalid bar indices")
    if entry_index != signal_index + 1:
        raise ValueError(f"{label} trade {index} violates frozen one-bar entry latency")
    if record["holding_bars"] != exit_index - entry_index:
        raise ValueError(f"{label} trade {index} holding_bars does not match bar indices")
    expected_signal_time = window.start + _H4 * (signal_index + 1)
    expected_entry_time = window.start + _H4 * entry_index
    if signal_time != expected_signal_time or entry_time != expected_entry_time:
        raise ValueError(f"{label} trade {index} timestamps disagree with bar indices")
    if signal_time != entry_time:
        raise ValueError(f"{label} trade {index} signal/entry execution timing disagrees")
    exit_reason = record["exit_reason"]
    if exit_reason == "end_of_data_liquidation":
        if exit_index != window.bars_processed - 1:
            raise ValueError(f"{label} trade {index} end-of-data exit must be on the final bar")
        if exit_time != window.start + _H4 * (exit_index + 1):
            raise ValueError(f"{label} trade {index} end-of-data exit timestamp is inconsistent")
    else:
        if exit_time != window.start + _H4 * exit_index:
            raise ValueError(f"{label} trade {index} exit timestamp disagrees with exit bar")
    if exit_reason == "stop_loss":
        if exit_signal_time is not None:
            raise ValueError(
                f"{label} trade {index} stop-loss exit must not have a signal timestamp"
            )
    elif exit_signal_time != exit_time:
        raise ValueError(f"{label} trade {index} non-stop exit signal timestamp is inconsistent")
    if not (entry_time <= exit_time):
        raise ValueError(f"{label} trade {index} exit precedes entry")


def _event_bar(event: dict[str, Any], *, label: str, index: int, bars: int) -> int:
    bar = event.get("bar")
    if type(bar) is not int or not (0 <= bar < bars):
        raise ValueError(f"{label} event {index} has an invalid bar index")
    return bar


def _event_decimal(event: dict[str, Any], field: str, *, label: str, index: int) -> str:
    if field not in event:
        raise ValueError(f"{label} event {index} is missing {field}")
    return canonical_decimal_string(event[field], field_name=f"{label} event {index} {field}")


def _canonicalize_single_event(
    event: object, *, label: str, index: int, bars: int
) -> dict[str, Any]:
    if type(event) is not dict:
        raise ValueError(f"{label} event {index} is not an object")
    event_type = event.get("event")
    if type(event_type) is not str or event_type not in EVENT_TYPES:
        raise ValueError(f"{label} event {index} has an unknown event type")
    bar = _event_bar(event, label=label, index=index, bars=bars)
    keys = set(event)
    canonical: dict[str, Any] = {"event": event_type, "bar": bar}
    if event_type == "entry_signal":
        if keys != {"event", "bar", "close", "atr", "target"}:
            raise ValueError(f"{label} event {index} entry_signal schema mismatch")
        for field in ("close", "atr", "target"):
            canonical[field] = _event_decimal(event, field, label=label, index=index)
        if Decimal(canonical["atr"]) <= 0 or Decimal(canonical["close"]) <= 0:
            raise ValueError(f"{label} event {index} entry_signal values must be positive")
    elif event_type == "entry_skipped":
        reason = event.get("reason")
        if type(reason) is not str or reason not in SKIPPED_ENTRY_REASONS:
            raise ValueError(f"{label} event {index} has an invalid skip reason")
        expected_keys = {"event", "bar", "reason"}
        if reason == "minimum_target_gross_move":
            expected_keys = expected_keys | {"target", "entry"}
        elif reason == "minimum_notional":
            expected_keys = expected_keys | {"quantity", "notional"}
        if keys != expected_keys:
            raise ValueError(f"{label} event {index} entry_skipped schema mismatch")
        canonical["reason"] = reason
        for field in sorted(expected_keys - {"event", "bar", "reason"}):
            canonical[field] = _event_decimal(event, field, label=label, index=index)
    elif event_type == "entry_filled":
        if keys != {"event", "bar", "entry_price", "quantity", "stop", "target", "cap_binding"}:
            raise ValueError(f"{label} event {index} entry_filled schema mismatch")
        for field in ("entry_price", "quantity", "stop", "target"):
            canonical[field] = _event_decimal(event, field, label=label, index=index)
        canonical["cap_binding"] = canonical_cap_binding(
            event["cap_binding"], field_name=f"{label} event {index} cap_binding"
        )
    elif event_type == "exit_scheduled":
        if keys != {"event", "bar", "reason"}:
            raise ValueError(f"{label} event {index} exit_scheduled schema mismatch")
        reason = event.get("reason")
        if type(reason) is not str or reason not in SCHEDULED_EXIT_REASONS:
            raise ValueError(f"{label} event {index} has an invalid scheduled exit reason")
        canonical["reason"] = reason
    else:  # exit_filled
        if keys != {"event", "bar", "reason", "fill", "net_pnl"}:
            raise ValueError(f"{label} event {index} exit_filled schema mismatch")
        reason = event.get("reason")
        if type(reason) is not str or reason not in EXIT_REASONS:
            raise ValueError(f"{label} event {index} has an invalid exit reason")
        canonical["reason"] = reason
        canonical["fill"] = _event_decimal(event, "fill", label=label, index=index)
        canonical["net_pnl"] = _event_decimal(event, "net_pnl", label=label, index=index)
        if Decimal(canonical["fill"]) <= 0:
            raise ValueError(f"{label} event {index} exit fill must be positive")
    return canonical


def canonicalize_events(raw_events: object, *, label: str, bars: int) -> list[dict[str, Any]]:
    if type(raw_events) is not list:
        raise ValueError(f"{label} artifact events must be a list")
    return [
        _canonicalize_single_event(event, label=label, index=index, bars=bars)
        for index, event in enumerate(raw_events)
    ]


def reconcile_trades_and_events(
    trades: list[dict[str, Any]],
    events: list[dict[str, Any]],
    *,
    window: PeriodWindow,
) -> None:
    """Reconstruct the frozen execution lifecycle and match every trade 1:1.

    A valid artifact contains only complete, sequentially non-overlapping
    signal -> (entry_skipped | entry_filled -> exit_scheduled? -> exit_filled)
    lifecycles.  Every completed trade must consume exactly one entry fill and
    one exit fill, and every fill may support at most one completed trade.
    """

    label = window.label
    trades_by_signal_entry: dict[tuple[int, int], list[int]] = {}
    trades_by_signal: dict[int, list[int]] = {}
    for index, trade in enumerate(trades):
        key = (trade["signal_bar_index"], trade["entry_bar_index"])
        trades_by_signal_entry.setdefault(key, []).append(index)
        trades_by_signal.setdefault(trade["signal_bar_index"], []).append(index)

    pending_signal: dict[str, Any] | None = None
    active_index: int | None = None
    scheduled: tuple[int, str] | None = None
    last_bar = -1
    last_exit_bar = -1
    matched_entry: set[int] = set()
    matched_exit: set[int] = set()

    for event_index, event in enumerate(events):
        bar = event["bar"]
        if bar < last_bar:
            raise ValueError(f"{label} events are out of chronological order")
        last_bar = bar
        event_type = event["event"]
        if event_type == "entry_signal":
            if pending_signal is not None:
                raise ValueError(
                    f"{label} entry_signal at event {event_index} conflicts with pending entry"
                )
            if active_index is not None:
                raise ValueError(
                    f"{label} entry_signal at event {event_index} occurs while position is open"
                )
            if bar <= last_exit_bar:
                raise ValueError(
                    f"{label} entry_signal at event {event_index} follows an exit "
                    "on the same/later bar"
                )
            if bar >= window.bars_processed - 1:
                raise ValueError(
                    f"{label} entry_signal at event {event_index} has no next bar to fill"
                )
            pending_signal = event
        elif event_type == "entry_skipped":
            if pending_signal is None or active_index is not None:
                raise ValueError(
                    f"{label} entry_skipped at event {event_index} has no pending entry"
                )
            if bar != pending_signal["bar"] + 1:
                raise ValueError(
                    f"{label} entry_skipped at event {event_index} violates entry latency"
                )
            if trades_by_signal.get(pending_signal["bar"]):
                raise ValueError(
                    f"{label} entry_skipped event contradicts a completed trade for the same signal"
                )
            pending_signal = None
        elif event_type == "entry_filled":
            if pending_signal is None or active_index is not None:
                raise ValueError(
                    f"{label} entry_filled at event {event_index} has no pending entry"
                )
            if bar != pending_signal["bar"] + 1:
                raise ValueError(
                    f"{label} entry_filled at event {event_index} violates entry latency"
                )
            candidates = trades_by_signal_entry.get((pending_signal["bar"], bar), [])
            if not candidates:
                raise ValueError(
                    f"{label} entry_filled at event {event_index} has no matching completed trade"
                )
            if len(candidates) > 1:
                raise ValueError(f"{label} one entry fill cannot support multiple completed trades")
            trade_index = candidates[0]
            if trade_index in matched_entry:
                raise ValueError(f"{label} entry fill was reused by a completed trade")
            trade = trades[trade_index]
            if (
                event["entry_price"] != trade["entry_price"]
                or event["quantity"] != trade["quantity"]
                or event["stop"] != trade["initial_stop_trigger"]
                or event["target"] != trade["target_price"]
                or event["cap_binding"] != trade["cap_binding"]
                or pending_signal["target"] != trade["target_price"]
            ):
                raise ValueError(
                    f"{label} entry_filled event conflicts with completed trade {trade_index}"
                )
            matched_entry.add(trade_index)
            active_index = trade_index
            pending_signal = None
            scheduled = None
        elif event_type == "exit_scheduled":
            if active_index is None:
                raise ValueError(
                    f"{label} exit_scheduled at event {event_index} has no open position"
                )
            if scheduled is not None:
                raise ValueError(f"{label} duplicate exit_scheduled at event {event_index}")
            if bar >= window.bars_processed - 1:
                raise ValueError(f"{label} exit_scheduled at event {event_index} has no next bar")
            trade = trades[active_index]
            if bar + 1 != trade["exit_bar_index"]:
                raise ValueError(
                    f"{label} exit_scheduled at event {event_index} disagrees with exit bar"
                )
            if trade["exit_reason"] not in {event["reason"], "stop_loss"}:
                raise ValueError(f"{label} exit_scheduled reason conflicts with completed trade")
            scheduled = (bar, event["reason"])
        else:  # exit_filled
            if active_index is None:
                raise ValueError(f"{label} exit_filled at event {event_index} has no open position")
            trade_index = active_index
            trade = trades[trade_index]
            if scheduled is not None:
                if bar != scheduled[0] + 1:
                    raise ValueError(
                        f"{label} exit_filled at event {event_index} violates exit latency"
                    )
                if event["reason"] not in {scheduled[1], "stop_loss"}:
                    raise ValueError(f"{label} exit_filled reason conflicts with scheduled exit")
            elif event["reason"] not in {"stop_loss", "end_of_data_liquidation"}:
                raise ValueError(
                    f"{label} exit_filled at event {event_index} lacks a required "
                    "exit_scheduled event"
                )
            if bar != trade["exit_bar_index"]:
                raise ValueError(
                    f"{label} exit_filled at event {event_index} disagrees with trade exit bar"
                )
            if event["reason"] != trade["exit_reason"]:
                raise ValueError(f"{label} exit_filled reason conflicts with completed trade")
            if event["reason"] == "end_of_data_liquidation" and bar != window.bars_processed - 1:
                raise ValueError(f"{label} end_of_data_liquidation must occur on the final bar")
            if event["fill"] != trade["exit_price"] or event["net_pnl"] != trade["net_pnl"]:
                raise ValueError(f"{label} exit_filled event conflicts with completed trade")
            if trade_index in matched_exit:
                raise ValueError(f"{label} exit fill was reused by a completed trade")
            matched_exit.add(trade_index)
            active_index = None
            scheduled = None
            last_exit_bar = bar

    if pending_signal is not None:
        raise ValueError(f"{label} artifact ends with an unfilled pending entry signal")
    if active_index is not None:
        raise ValueError(f"{label} artifact ends with an open position lacking exit_filled")
    if len(matched_entry) != len(trades):
        raise ValueError(f"{label} completed trade is missing a supporting entry_filled event")
    if len(matched_exit) != len(trades):
        raise ValueError(f"{label} completed trade is missing a supporting exit_filled event")


def _validate_embedded_cost_table(raw: object, *, field_name: str) -> dict[str, dict[str, str]]:
    if type(raw) is not dict:
        raise FrozenConfigurationError(f"{field_name} must be an object")
    expected_names = {"optimistic", "base", "conservative"}
    if set(raw) != expected_names:
        raise FrozenConfigurationError(f"{field_name} scenario keys do not match frozen costs")
    normalized: dict[str, dict[str, str]] = {}
    expected_fields = {
        "fee_bp",
        "half_spread_bp",
        "slippage_bp",
        "impact_bp",
        "adverse_bp",
        "round_trip_bp",
    }
    expected_artifact_costs = artifact_config_dict(FROZEN_CONFIG)["cost_scenarios_bp_per_side"]
    for name in ("optimistic", "base", "conservative"):
        scenario = raw[name]
        if type(scenario) is not dict or set(scenario) != expected_fields:
            raise FrozenConfigurationError(f"{field_name}.{name} schema mismatch")
        expected_scenario = FROZEN_COST_SCENARIOS[name]
        item: dict[str, str] = {}
        for field in sorted(expected_fields):
            value = scenario[field]
            if type(value) is not str:
                raise FrozenConfigurationError(f"{field_name}.{name}.{field} must be a string")
            canonical = canonical_decimal_string(value, field_name=f"{field_name}.{name}.{field}")
            expected = canonical_decimal_string(
                expected_scenario[field], field_name=f"frozen {name}.{field}"
            )
            if canonical != expected:
                raise FrozenConfigurationError(
                    f"{field_name}.{name}.{field} does not match frozen cost scenario"
                )
            if value != expected_artifact_costs[name][field]:
                raise FrozenConfigurationError(
                    f"{field_name}.{name}.{field} is not the exact frozen serialization"
                )
            item[field] = canonical
        normalized[name] = item
    return normalized


def validate_artifact_config(
    raw_config: object,
    *,
    declared_config_hash: object,
) -> str:
    """Validate every embedded artifact config field against the frozen identity.

    The declared hash is never used as a substitute for validating fields: the
    canonical identity is rebuilt independently from the actual embedded values
    and compared with the frozen canonical JSON/hash.
    """

    if type(raw_config) is not dict:
        raise FrozenConfigurationError("artifact embedded config must be an object")
    validate_config(FROZEN_CONFIG)
    expected_artifact = artifact_config_dict(FROZEN_CONFIG)
    if set(raw_config) != set(expected_artifact):
        raise FrozenConfigurationError(
            "artifact embedded config is incomplete or has unexpected fields"
        )
    reconstructed: dict[str, Any] = {}
    for name, expected in _FROZEN_CONFIG_FIELDS.items():
        value = raw_config[name]
        if type(expected) is Decimal:
            if type(value) is not str:
                raise FrozenConfigurationError(
                    f"artifact embedded config {name} must be a decimal string"
                )
            canonical = canonical_decimal_string(value, field_name=f"artifact config {name}")
            expected_canonical = canonical_decimal_string(
                expected, field_name=f"frozen config {name}"
            )
            if canonical != expected_canonical:
                raise FrozenConfigurationError(
                    f"artifact embedded config {name} does not match frozen configuration"
                )
            if value != expected_artifact[name]:
                raise FrozenConfigurationError(
                    f"artifact embedded config {name} is not the exact frozen serialization"
                )
            # The validated value is numerically exact; reconstruct the frozen
            # Decimal representation only after equality has been established.
            reconstructed[name] = expected
        elif name == "block_sensitivity_days":
            if type(value) is not list or any(type(day) is not int for day in value):
                raise FrozenConfigurationError(
                    "artifact embedded block_sensitivity_days must be an integer list"
                )
            if value != expected_artifact[name]:
                raise FrozenConfigurationError(
                    "artifact embedded block_sensitivity_days does not match frozen configuration"
                )
            reconstructed[name] = tuple(value)
        elif type(expected) is bool:
            if type(value) is not bool or value is not expected:
                raise FrozenConfigurationError(
                    f"artifact embedded config {name} does not match frozen configuration"
                )
            reconstructed[name] = value
        elif type(expected) is int:
            if type(value) is not int or value != expected:
                raise FrozenConfigurationError(
                    f"artifact embedded config {name} does not match frozen configuration"
                )
            reconstructed[name] = value
        elif type(expected) is str:
            if type(value) is not str or value != expected:
                raise FrozenConfigurationError(
                    f"artifact embedded config {name} does not match frozen configuration"
                )
            reconstructed[name] = value
        else:  # pragma: no cover - guards future field types
            raise FrozenConfigurationError(f"unexpected frozen config field type for {name}")

    reconstructed["cost_scenarios_bp_per_side"] = _validate_embedded_cost_table(
        raw_config["cost_scenarios_bp_per_side"], field_name="artifact config cost_scenarios"
    )
    raw_splits = raw_config["splits"]
    if type(raw_splits) is not dict or set(raw_splits) != set(SPLITS):
        raise FrozenConfigurationError("artifact embedded config splits keys mismatch")
    reconstructed_splits: dict[str, dict[str, str]] = {}
    for name, (split_start, split_end) in SPLITS.items():
        item = raw_splits[name]
        expected_item = expected_artifact["splits"][name]
        if type(item) is not dict or set(item) != {"start", "end_exclusive", "authorized"}:
            raise FrozenConfigurationError(f"artifact embedded split {name} schema mismatch")
        if type(item["start"]) is not str or item["start"] != expected_item["start"]:
            raise FrozenConfigurationError(f"artifact embedded split {name} start mismatch")
        if (
            type(item["end_exclusive"]) is not str
            or item["end_exclusive"] != expected_item["end_exclusive"]
        ):
            raise FrozenConfigurationError(f"artifact embedded split {name} end mismatch")
        start = canonical_timestamp(
            item["start"], field_name=f"artifact config splits.{name}.start"
        )
        end = canonical_timestamp(
            item["end_exclusive"], field_name=f"artifact config splits.{name}.end_exclusive"
        )
        if start != split_start.astimezone(UTC).isoformat():
            raise FrozenConfigurationError(f"artifact embedded split {name} start mismatch")
        if end != split_end.astimezone(UTC).isoformat():
            raise FrozenConfigurationError(f"artifact embedded split {name} end mismatch")
        if type(item["authorized"]) is not bool or item["authorized"] is not (
            name in AUTHORIZED_PERIODS
        ):
            raise FrozenConfigurationError(f"artifact embedded split {name} authorization mismatch")
        reconstructed_splits[name] = {"start": start, "end_exclusive": end}
    reconstructed["splits"] = reconstructed_splits

    for name, expected_set in (
        ("authorized_periods", AUTHORIZED_PERIODS),
        ("forbidden_periods", FORBIDDEN_PERIODS),
    ):
        value = raw_config[name]
        if type(value) is not list or any(type(period) is not str for period in value):
            raise FrozenConfigurationError(f"artifact embedded {name} must be a string list")
        if len(set(value)) != len(value) or set(value) != set(expected_set):
            raise FrozenConfigurationError(
                f"artifact embedded {name} does not match frozen periods"
            )
        if value != expected_artifact[name]:
            raise FrozenConfigurationError(
                f"artifact embedded {name} is not the exact frozen serialization"
            )
        reconstructed[name] = sorted(value)
    prereg = raw_config["preregistration_sha256"]
    expected_prereg = canonical_dict_for_config(FROZEN_CONFIG)["preregistration_sha256"]
    if type(prereg) is not str or prereg != expected_prereg:
        raise FrozenConfigurationError("artifact embedded preregistration_sha256 mismatch")
    reconstructed["preregistration_sha256"] = prereg

    observed_json = _serialize_canonical(reconstructed)
    observed_hash = hashlib.sha256(observed_json.encode()).hexdigest()
    if observed_json != _FROZEN_CANONICAL_JSON or observed_hash != FROZEN_CONFIG_HASH:
        raise FrozenConfigurationError(
            "artifact embedded configuration does not match the frozen Stage 3AP identity"
        )
    if type(declared_config_hash) is not str or not declared_config_hash:
        raise FrozenConfigurationError("input artifact config hash must be a non-empty string")
    if declared_config_hash != observed_hash:
        raise FrozenConfigurationError("input artifact config hash mismatch")
    return observed_hash


def validate_artifact_cost_table(raw: object) -> None:
    validate_config(FROZEN_CONFIG)
    normalized = _validate_embedded_cost_table(
        raw, field_name="artifact cost_scenarios_bp_per_side"
    )
    if normalized != FROZEN_COST_SCENARIOS:
        raise FrozenConfigurationError("artifact cost table does not match frozen cost scenarios")


_PRICE_QUANTUM = Decimal("0.000001")
_QUANTITY_STEP = Decimal("0.000001")
_ONE = Decimal("1")
_ZERO = Decimal("0")
_COMPONENT_TOLERANCE = Decimal("0.000005")
_RISK_LIMIT_TOLERANCE = Decimal("0.000001")
_FLOAT_TOLERANCE = 1e-15
# Summary rows store 6-decimal monetary totals; ratios derived from unrounded
# trade sums can differ from ratios of rounded totals by up to ~1e-7.
_SUMMARY_RATIO_TOLERANCE = 1e-6
_COST_ORDER = ("optimistic", "base", "conservative")
_SCENARIO_EVIDENCE_KEYS = frozenset(
    {
        "schema_version",
        "candle_closes",
        "market_data_sha256",
        "scenarios",
    }
)
_SCENARIO_RESULT_KEYS = frozenset(
    {
        "cost_scenario",
        "initial_equity",
        "final_equity",
        "net_pnl_sum",
        "reconciliation_ok",
        "reconciliation_residual",
        "bars_processed",
        "trades",
        "events",
        "mark_to_market_curve",
    }
)
_CURVE_ROW_KEYS = frozenset({"timestamp", "cash", "position_value", "equity"})
_SCENARIO_EVIDENCE_SCHEMA = "stage3ba-scenario-evidence-v2"
_PERIOD_KEYS = frozenset(
    {
        "label",
        "start",
        "end_exclusive",
        "bars_processed",
        "authorized_historical_period",
        "test_period_touched",
        "quarantine_touched",
    }
)
_CANDIDATE_KEYS = frozenset(
    {
        "initial_equity",
        "final_equity",
        "net_return",
        "bars_processed",
        "trade_count",
        "reconciliation_ok",
        "reconciliation_residual",
        "trades",
        "events",
        "mark_to_market_curve",
    }
)
_STATISTICS_KEYS = frozenset(
    {
        "trade",
        "portfolio_bootstraps",
        "daily_return_count",
        "max_drawdown",
        "folds",
        "exposure",
        "risk_limits_ok",
        "scenario_summaries",
        "cost_sensitivity",
    }
)
_TRADE_REPORT_KEYS = frozenset(
    {
        "trade_count",
        "entry_quarter_count",
        "entry_quarters",
        "gross_expectancy_bp",
        "gross_expectancy_ci_low_bp",
        "gross_expectancy_ci_high_bp",
        "net_expectancy_r",
        "net_expectancy_ci_low_r",
        "net_expectancy_ci_high_r",
        "top1_gross_win_share",
        "top3_gross_win_share",
        "ex_top3_gross_win_share",
        "top1_gross_win_trade_id",
        "top3_gross_win_trade_ids",
        "total_gross_wins",
        "ex_top3_net_pnl",
        "win_rate",
        "total_net_pnl",
        "total_gross_pnl_before_costs",
        "total_fees",
        "total_spread_cost",
        "total_slippage_cost",
        "total_impact_cost",
        "total_cost",
        "planned_risk_sum",
    }
)
_EXPOSURE_KEYS = frozenset(
    {
        "average_exposure_fraction",
        "max_equity_exposure_fraction",
        "max_entry_notional_fraction",
        "bar_weighted_capital_utilization",
    }
)
_COST_SENSITIVITY_KEYS = frozenset(
    {
        "net_returns",
        "returns",
        "optimistic_ge_base",
        "base_ge_conservative",
        "monotonic_non_increasing",
    }
)
_LEDGER_AUDIT_KEYS = frozenset({"base", "by_scenario"})
_REGIME_ANALYSIS_KEYS = frozenset(
    {
        "note",
        "trend_context_definition",
        "volatility_context_definition",
        "by_calendar_half_year",
        "by_trend_context",
        "by_volatility_context",
        "by_combined_context",
    }
)
_TREND_CONTEXTS = frozenset({"strong_uptrend", "mild_uptrend", "unavailable"})
_VOLATILITY_CONTEXTS = frozenset({"high_volatility", "lower_volatility", "unavailable"})
_SUMMARY_ROW_KEYS = frozenset(
    {
        "trade_count",
        "gross_pnl_before_costs",
        "net_pnl",
        "total_cost",
        "gross_expectancy_bp",
        "net_expectancy_r",
        "win_rate",
        "entry_notional_sum",
        "planned_risk_sum",
        "win_count",
    }
)
_PORTFOLIO_KEYS = frozenset(
    {
        "primary_block_days",
        "sensitivity_days",
        "primary",
        "by_days",
        "daily_return_count",
    }
)
_BOOTSTRAP_ROW_KEYS = frozenset({"mean", "low", "high"})
_FOLD_KEYS = frozenset(
    {
        "fold_count",
        "fold_boundaries",
        "fold_net_pnl",
        "total_net_pnl",
        "fold_net_pnl_shares",
        "non_negative_fold_count",
        "max_fold_net_pnl_share",
        "stability_pass",
    }
)
_DAILY_CURVE_ROW_KEYS = frozenset({"date", "cash", "position_value", "equity"})
_HALF_YEAR_RE = re.compile(r"^\d{4}-H[12]$")


def _q(value: Decimal) -> Decimal:
    return value.quantize(_PRICE_QUANTUM, rounding=ROUND_HALF_UP)


def _floor_to_step(value: Decimal, step: Decimal = _QUANTITY_STEP) -> Decimal:
    return (value / step).to_integral_value(rounding=ROUND_DOWN) * step


def _dec(value: object, *, field_name: str) -> Decimal:
    return Decimal(canonical_decimal_string(value, field_name=field_name))


def _assert_finite_json(value: object, *, path: str, depth: int = 0) -> None:
    if depth > 128:
        raise ValueError(f"{path} exceeds supported JSON nesting depth")
    value_type = type(value)
    if value_type is float:
        if not math.isfinite(cast(float, value)):
            raise ValueError(f"{path} must be a finite number")
    elif value_type is int or value_type is str or value_type is bool or value is None:
        return
    elif value_type is list:
        for index, item in enumerate(cast(list[object], value)):
            _assert_finite_json(item, path=f"{path}[{index}]", depth=depth + 1)
    elif value_type is dict:
        for key, item in cast(dict[object, object], value).items():
            if type(key) is not str:
                raise ValueError(f"{path} contains a non-string object key")
            _assert_finite_json(item, path=f"{path}.{key}", depth=depth + 1)
    else:
        raise ValueError(f"{path} must contain only exact JSON values")


def _assert_finite_float_or_none(
    value: object, *, field_name: str, allow_none: bool = True
) -> None:
    if value is None:
        if allow_none:
            return
        raise ValueError(f"{field_name} must be a finite numeric value")
    if type(value) not in (int, float) or not math.isfinite(float(cast(int | float, value))):
        raise ValueError(f"{field_name} must be a finite numeric value")


def _close_float(
    observed: object,
    expected: float,
    *,
    field_name: str,
    tolerance: float = _FLOAT_TOLERANCE,
) -> None:
    if type(observed) not in (int, float):
        raise ValueError(f"{field_name} must be a numeric value")
    if type(expected) not in (int, float) or not math.isfinite(float(cast(int | float, expected))):
        raise ValueError(f"{field_name} expected value must be a finite number")
    observed_float = float(cast(int | float, observed))
    if not math.isfinite(observed_float):
        raise ValueError(f"{field_name} must be a finite number")
    if abs(observed_float - float(cast(int | float, expected))) > tolerance:
        raise ValueError(f"{field_name} does not match canonical derived evidence")


def _require_str(value: object, *, field_name: str, allow_empty: bool = False) -> str:
    if type(value) is not str:
        raise ValueError(f"{field_name} must be a string")
    if not allow_empty and not value:
        raise ValueError(f"{field_name} must be a non-empty string")
    return value


def _require_int(value: object, *, field_name: str, nonnegative: bool = False) -> int:
    if type(value) is not int:
        raise ValueError(f"{field_name} must be an integer")
    if nonnegative and value < 0:
        raise ValueError(f"{field_name} must be non-negative")
    return value


def _require_bool(value: object, *, field_name: str) -> bool:
    if type(value) is not bool:
        raise ValueError(f"{field_name} must be a boolean")
    return value


def _require_float_or_none(
    value: object, *, field_name: str, allow_none: bool = True
) -> float | None:
    if value is None:
        if allow_none:
            return None
        raise ValueError(f"{field_name} must be a finite number")
    if type(value) not in (int, float):
        raise ValueError(f"{field_name} must be a numeric value")
    observed = float(cast(int | float, value))
    if not math.isfinite(observed):
        raise ValueError(f"{field_name} must be a finite number")
    return observed


def _report_decimal(value: object, *, field_name: str) -> Decimal:
    if type(value) is not str:
        raise ValueError(f"{field_name} must be an exact decimal string")
    return Decimal(canonical_decimal_string(value, field_name=field_name))


def _close_float_or_none(
    observed: object,
    expected: float | None,
    *,
    field_name: str,
    tolerance: float = _FLOAT_TOLERANCE,
) -> None:
    if expected is None:
        if observed is not None:
            raise ValueError(f"{field_name} must be null")
        return
    _close_float(observed, expected, field_name=field_name, tolerance=tolerance)


def _validate_bootstrap_row(row: object, *, field_name: str) -> None:
    if type(row) is not dict or set(row) != _BOOTSTRAP_ROW_KEYS:
        raise ValueError(f"{field_name} schema mismatch")
    for key in ("mean", "low", "high"):
        _require_float_or_none(row[key], field_name=f"{field_name}.{key}")


def _validate_portfolio_section(portfolio: object, *, artifact_label: str) -> None:
    if type(portfolio) is not dict or set(portfolio) != _PORTFOLIO_KEYS:
        raise ValueError(f"{artifact_label} portfolio_bootstraps schema mismatch")
    block_days = _require_int(
        portfolio["primary_block_days"],
        field_name=f"{artifact_label} portfolio primary_block_days",
        nonnegative=True,
    )
    if block_days != FROZEN_CONFIG.block_days:
        raise ValueError(f"{artifact_label} portfolio primary_block_days mismatch")
    sensitivity = portfolio["sensitivity_days"]
    if type(sensitivity) is not list or any(type(day) is not int for day in sensitivity):
        raise ValueError(f"{artifact_label} portfolio sensitivity_days schema mismatch")
    if sensitivity != list(FROZEN_CONFIG.block_sensitivity_days):
        raise ValueError(f"{artifact_label} portfolio sensitivity_days mismatch")
    _validate_bootstrap_row(portfolio["primary"], field_name=f"{artifact_label} portfolio primary")
    by_days = portfolio["by_days"]
    if type(by_days) is not dict or set(by_days) != {str(day) for day in sensitivity}:
        raise ValueError(f"{artifact_label} portfolio by_days schema mismatch")
    for day in sensitivity:
        _validate_bootstrap_row(
            by_days[str(day)], field_name=f"{artifact_label} portfolio by_days.{day}"
        )
    _require_int(
        portfolio["daily_return_count"],
        field_name=f"{artifact_label} portfolio daily_return_count",
        nonnegative=True,
    )


def _validate_folds_section(
    folds: object,
    trades: list[dict[str, Any]],
    *,
    window: PeriodWindow,
    artifact_label: str,
) -> None:
    if type(folds) is not dict or set(folds) != _FOLD_KEYS:
        raise ValueError(f"{artifact_label} folds schema mismatch")
    count = _require_int(
        folds["fold_count"], field_name=f"{artifact_label} folds fold_count", nonnegative=True
    )
    if count <= 0 or count != FROZEN_CONFIG.stability_folds:
        raise ValueError(f"{artifact_label} folds fold_count mismatch")
    boundaries = folds["fold_boundaries"]
    if type(boundaries) is not list or len(boundaries) != count + 1:
        raise ValueError(f"{artifact_label} folds fold_boundaries schema mismatch")
    if any(type(point) is not int for point in boundaries):
        raise ValueError(f"{artifact_label} folds fold_boundaries schema mismatch")
    if any(boundaries[index] > boundaries[index + 1] for index in range(count)):
        raise ValueError(f"{artifact_label} folds fold_boundaries must be ordered")
    fold_pnl = folds["fold_net_pnl"]
    if type(fold_pnl) is not list or len(fold_pnl) != count:
        raise ValueError(f"{artifact_label} folds fold_net_pnl schema mismatch")
    pnl_values = [
        _report_decimal(value, field_name=f"{artifact_label} folds fold_net_pnl[{index}]")
        for index, value in enumerate(fold_pnl)
    ]
    total_net = _report_decimal(
        folds["total_net_pnl"], field_name=f"{artifact_label} folds total_net_pnl"
    )
    if _q(sum(pnl_values, _ZERO)) != total_net:
        raise ValueError(f"{artifact_label} folds total_net_pnl mismatch")
    shares = folds["fold_net_pnl_shares"]
    if shares is not None:
        if type(shares) is not list or len(shares) != count:
            raise ValueError(f"{artifact_label} folds fold_net_pnl_shares schema mismatch")
        for index, value in enumerate(shares):
            _require_float_or_none(
                value,
                field_name=f"{artifact_label} folds fold_net_pnl_shares[{index}]",
                allow_none=False,
            )
    non_negative = _require_int(
        folds["non_negative_fold_count"],
        field_name=f"{artifact_label} folds non_negative_fold_count",
        nonnegative=True,
    )
    if non_negative > count:
        raise ValueError(f"{artifact_label} folds non_negative_fold_count mismatch")
    _require_float_or_none(
        folds["max_fold_net_pnl_share"],
        field_name=f"{artifact_label} folds max_fold_net_pnl_share",
    )
    _require_bool(folds["stability_pass"], field_name=f"{artifact_label} folds stability_pass")

    expected_boundaries = [window.bars_processed * index // count for index in range(count + 1)]
    if boundaries != expected_boundaries:
        raise ValueError(f"{artifact_label} folds fold_boundaries mismatch")
    expected_pnl = [_ZERO for _ in range(count)]
    for trade in trades:
        exit_index = trade["exit_bar_index"]
        fold_index = None
        for fold in range(count):
            if expected_boundaries[fold] <= exit_index < expected_boundaries[fold + 1]:
                fold_index = fold
                break
        if fold_index is None:
            raise ValueError(f"{artifact_label} trade exit index outside fold bounds")
        expected_pnl[fold_index] += Decimal(trade["net_pnl"])
    for index, expected in enumerate(expected_pnl):
        if _report_decimal(
            fold_pnl[index], field_name=f"{artifact_label} folds fold_net_pnl[{index}]"
        ) != _q(expected):
            raise ValueError(f"{artifact_label} folds fold_net_pnl mismatch")
    expected_total = sum(expected_pnl, _ZERO)
    expected_shares: list[float] | None = None
    expected_max_share: float | None = None
    if expected_total > _ZERO:
        expected_shares = [float(value / expected_total) for value in expected_pnl]
        expected_max_share = max(expected_shares)
    if expected_shares is None:
        if shares is not None:
            raise ValueError(f"{artifact_label} folds fold_net_pnl_shares mismatch")
    else:
        if type(shares) is not list or len(shares) != count:
            raise ValueError(f"{artifact_label} folds fold_net_pnl_shares mismatch")
        for index, expected_share in enumerate(expected_shares):
            _close_float(
                shares[index],
                expected_share,
                field_name=f"{artifact_label} folds fold_net_pnl_shares[{index}]",
            )
    expected_non_negative = sum((1 for value in expected_pnl if value >= _ZERO), 0)
    if non_negative != expected_non_negative:
        raise ValueError(f"{artifact_label} folds non_negative_fold_count mismatch")
    _close_float_or_none(
        folds["max_fold_net_pnl_share"],
        expected_max_share,
        field_name=f"{artifact_label} folds max_fold_net_pnl_share",
    )
    expected_stability = (
        expected_total > _ZERO
        and expected_non_negative >= FROZEN_CONFIG.min_non_negative_folds
        and expected_max_share is not None
        and expected_max_share <= float(FROZEN_CONFIG.max_fold_net_pnl_share)
    )
    if folds["stability_pass"] is not expected_stability:
        raise ValueError(f"{artifact_label} folds stability_pass contradicts evidence")


def _validate_daily_curve(
    raw_curve: object,
    base_curve: list[dict[str, Any]],
    *,
    artifact_label: str,
    final_equity: Decimal,
) -> None:
    if type(raw_curve) is not list or not raw_curve:
        raise ValueError(f"{artifact_label} daily_equity_curve must be a non-empty list")
    by_day: dict[str, tuple[Decimal, Decimal, Decimal]] = {}
    for row in base_curve:
        stamp = datetime.fromisoformat(row["timestamp"])
        day = (stamp - _H4).date().isoformat()
        by_day[day] = (row["cash"], row["position_value"], row["equity"])
    expected_days = sorted(by_day)
    if len(raw_curve) != len(expected_days):
        raise ValueError(f"{artifact_label} daily_equity_curve length mismatch")
    for index, row in enumerate(raw_curve):
        if type(row) is not dict or set(row) != _DAILY_CURVE_ROW_KEYS:
            raise ValueError(f"{artifact_label} daily_equity_curve row {index} schema mismatch")
        day = _require_str(
            row["date"], field_name=f"{artifact_label} daily_equity_curve row {index} date"
        )
        if day != expected_days[index]:
            raise ValueError(f"{artifact_label} daily_equity_curve row {index} date mismatch")
        expected_cash, expected_position, expected_equity = by_day[day]
        observed_cash = _report_decimal(
            row["cash"], field_name=f"{artifact_label} daily_equity_curve row {index} cash"
        )
        observed_position = _report_decimal(
            row["position_value"],
            field_name=f"{artifact_label} daily_equity_curve row {index} position_value",
        )
        observed_equity = _report_decimal(
            row["equity"], field_name=f"{artifact_label} daily_equity_curve row {index} equity"
        )
        if (
            observed_cash != expected_cash
            or observed_position != expected_position
            or observed_equity != expected_equity
        ):
            raise ValueError(
                f"{artifact_label} daily_equity_curve row {index} contradicts base curve"
            )
    if (
        _report_decimal(
            raw_curve[-1]["equity"], field_name=f"{artifact_label} daily_equity_curve final equity"
        )
        != final_equity
    ):
        raise ValueError(f"{artifact_label} daily_equity_curve final equity mismatch")


def _trade_quarter(trade: dict[str, Any]) -> str:
    stamp = datetime.fromisoformat(trade["entry_execution_timestamp"])
    return f"{stamp.year:04d}-Q{(stamp.month - 1) // 3 + 1}"


def _validate_trade_report(
    report: object, trades: list[dict[str, Any]], *, artifact_label: str
) -> None:
    if type(report) is not dict or set(report) != _TRADE_REPORT_KEYS:
        raise ValueError(f"{artifact_label} trade report schema mismatch")
    count = _require_int(
        report["trade_count"], field_name=f"{artifact_label} trade report trade_count"
    )
    if count != len(trades):
        raise ValueError(f"{artifact_label} trade report trade_count mismatch")
    quarters = sorted({_trade_quarter(trade) for trade in trades})
    if report["entry_quarters"] != quarters:
        raise ValueError(f"{artifact_label} trade report entry_quarters mismatch")
    if any(type(item) is not str for item in report["entry_quarters"]):
        raise ValueError(f"{artifact_label} trade report entry_quarters schema mismatch")
    _require_int(
        report["entry_quarter_count"],
        field_name=f"{artifact_label} trade report entry_quarter_count",
    )
    if report["entry_quarter_count"] != len(quarters):
        raise ValueError(f"{artifact_label} trade report entry_quarter_count mismatch")

    total_gross = sum((Decimal(t["gross_pnl"]) for t in trades), _ZERO)
    total_net = sum((Decimal(t["net_pnl"]) for t in trades), _ZERO)
    total_fees = sum((Decimal(t["fees"]) for t in trades), _ZERO)
    total_spread = sum((Decimal(t["spread_cost"]) for t in trades), _ZERO)
    total_slippage = sum((Decimal(t["slippage_cost"]) for t in trades), _ZERO)
    total_impact = sum((Decimal(t["impact_cost"]) for t in trades), _ZERO)
    total_cost = sum((Decimal(t["total_cost"]) for t in trades), _ZERO)
    total_planned = sum((Decimal(t["planned_risk_amount"]) for t in trades), _ZERO)
    gross_wins = [
        (Decimal(t["gross_pnl"]), int(t["trade_id"]))
        for t in trades
        if Decimal(t["gross_pnl"]) > _ZERO
    ]
    total_wins = sum((value for value, _ in gross_wins), _ZERO)
    wins = sum((1 for t in trades if Decimal(t["net_pnl"]) > _ZERO), 0)
    ranked = sorted(gross_wins, key=lambda item: (-item[0], item[1]))
    top3_ids = [trade_id for _, trade_id in ranked[:3]]
    top3_set = set(top3_ids)
    ex_top3_net = _q(
        sum((Decimal(t["net_pnl"]) for t in trades if int(t["trade_id"]) not in top3_set), _ZERO)
    )
    expected_decimals = {
        "total_gross_wins": _q(total_wins),
        "ex_top3_net_pnl": ex_top3_net,
        "total_net_pnl": _q(total_net),
        "total_gross_pnl_before_costs": _q(total_gross),
        "total_fees": _q(total_fees),
        "total_spread_cost": _q(total_spread),
        "total_slippage_cost": _q(total_slippage),
        "total_impact_cost": _q(total_impact),
        "total_cost": _q(total_cost),
        "planned_risk_sum": _q(total_planned),
    }
    for key, expected in expected_decimals.items():
        observed = _report_decimal(report[key], field_name=f"{artifact_label} trade report {key}")
        if observed != expected:
            raise ValueError(f"{artifact_label} trade report {key} mismatch")
    if report["top3_gross_win_trade_ids"] != top3_ids:
        raise ValueError(f"{artifact_label} trade report top3_gross_win_trade_ids mismatch")
    expected_top1_id = ranked[0][1] if ranked else None
    if report["top1_gross_win_trade_id"] != expected_top1_id:
        raise ValueError(f"{artifact_label} trade report top1_gross_win_trade_id mismatch")
    if type(report["top1_gross_win_trade_id"]) not in (int, type(None)):
        raise ValueError(f"{artifact_label} trade report top1_gross_win_trade_id schema mismatch")

    if trades:
        gross_bp = [
            float(Decimal(t["gross_pnl"]) / Decimal(t["entry_notional"]) * Decimal("10000"))
            for t in trades
        ]
        net_r = [float(Decimal(t["net_pnl"]) / Decimal(t["planned_risk_amount"])) for t in trades]
        expected_gross_mean: float | None = sum(gross_bp) / len(gross_bp)
        expected_net_mean: float | None = sum(net_r) / len(net_r)
        expected_win_rate: float | None = wins / len(trades)
    else:
        expected_gross_mean = None
        expected_net_mean = None
        expected_win_rate = None
    _close_float_or_none(
        report["gross_expectancy_bp"],
        expected_gross_mean,
        field_name=f"{artifact_label} trade report gross_expectancy_bp",
    )
    _close_float_or_none(
        report["net_expectancy_r"],
        expected_net_mean,
        field_name=f"{artifact_label} trade report net_expectancy_r",
    )
    _close_float_or_none(
        report["win_rate"],
        expected_win_rate,
        field_name=f"{artifact_label} trade report win_rate",
    )
    expected_top1 = expected_top3 = expected_ex_top3 = None
    if total_wins > _ZERO:
        expected_top1 = float(ranked[0][0] / total_wins)
        top3_total = sum((value for value, _ in ranked[:3]), _ZERO)
        expected_top3 = float(top3_total / total_wins)
        expected_ex_top3 = float((total_wins - top3_total) / total_wins)
    _close_float_or_none(
        report["top1_gross_win_share"],
        expected_top1,
        field_name=f"{artifact_label} trade report top1_gross_win_share",
    )
    _close_float_or_none(
        report["top3_gross_win_share"],
        expected_top3,
        field_name=f"{artifact_label} trade report top3_gross_win_share",
    )
    _close_float_or_none(
        report["ex_top3_gross_win_share"],
        expected_ex_top3,
        field_name=f"{artifact_label} trade report ex_top3_gross_win_share",
    )
    for key in (
        "gross_expectancy_ci_low_bp",
        "gross_expectancy_ci_high_bp",
        "net_expectancy_ci_low_r",
        "net_expectancy_ci_high_r",
    ):
        _require_float_or_none(report[key], field_name=f"{artifact_label} trade report {key}")


def _validate_exposure_section(
    raw_exposure: object,
    expected_exposure: dict[str, Decimal],
    *,
    artifact_label: str,
) -> None:
    if type(raw_exposure) is not dict or set(raw_exposure) != _EXPOSURE_KEYS:
        raise ValueError(f"{artifact_label} statistics exposure schema mismatch")
    for key in _EXPOSURE_KEYS:
        _close_float(
            raw_exposure[key],
            float(expected_exposure[key]),
            field_name=f"{artifact_label} statistics exposure.{key}",
        )


def _curve_drawdown(initial_equity: Decimal, rows: list[dict[str, Any]]) -> float:
    peak = initial_equity
    worst = _ZERO
    for row in rows:
        equity = row["equity"]
        if equity > peak:
            peak = equity
        if peak > _ZERO:
            worst = max(worst, (peak - equity) / peak)
    return float(worst)


def _validate_event_economics(events: list[dict[str, Any]], *, label: str) -> None:
    for index, event in enumerate(events):
        event_type = event["event"]
        if event_type == "entry_signal":
            for field in ("close", "atr", "target"):
                if Decimal(event[field]) <= _ZERO:
                    raise ValueError(f"{label} event {index} {field} must be positive")
        elif event_type == "entry_skipped":
            reason = event["reason"]
            if reason == "minimum_target_gross_move":
                target = Decimal(event["target"])
                entry = Decimal(event["entry"])
                if target <= _ZERO or entry <= _ZERO:
                    raise ValueError(f"{label} event {index} skipped target/entry must be positive")
                if target >= entry * Decimal("1.02"):
                    raise ValueError(
                        f"{label} event {index} minimum-target skip contradicts target/entry"
                    )
            elif reason == "minimum_notional":
                quantity = Decimal(event["quantity"])
                notional = Decimal(event["notional"])
                if quantity < _ZERO or notional < _ZERO:
                    raise ValueError(f"{label} event {index} skipped quantity/notional negative")
                if quantity > _ZERO and notional >= Decimal("10"):
                    raise ValueError(
                        f"{label} event {index} minimum-notional skip is contradictory"
                    )
        elif event_type == "entry_filled":
            for field in ("entry_price", "quantity", "stop", "target"):
                if Decimal(event[field]) <= _ZERO:
                    raise ValueError(f"{label} event {index} {field} must be positive")
        elif event_type == "exit_filled":
            if Decimal(event["fill"]) <= _ZERO:
                raise ValueError(f"{label} event {index} fill must be positive")


def _signal_events(events: list[dict[str, Any]], *, label: str) -> dict[int, dict[str, Any]]:
    result: dict[int, dict[str, Any]] = {}
    for _index, event in enumerate(events):
        if event["event"] != "entry_signal":
            continue
        bar = event["bar"]
        if bar in result:
            raise ValueError(f"{label} duplicate entry_signal event for bar {bar}")
        result[bar] = event
    return result


def _validate_trade_economics(
    record: dict[str, Any],
    *,
    costs: CostScenario,
    label: str,
    index: int,
    signals: dict[int, dict[str, Any]],
) -> None:
    prefix = f"{label} trade {index}"
    entry_ref = Decimal(record["entry_reference_price"])
    entry_price = Decimal(record["entry_price"])
    exit_ref = Decimal(record["exit_reference_price"])
    exit_price = Decimal(record["exit_price"])
    quantity = Decimal(record["quantity"])
    entry_notional = Decimal(record["entry_notional"])
    stop_trigger = Decimal(record["initial_stop_trigger"])
    stop_fill = Decimal(record["initial_stop_fill"])
    target = Decimal(record["target_price"])
    planned_risk = Decimal(record["planned_risk_amount"])
    initial_risk = Decimal(record["initial_risk_amount"])
    effective_risk = Decimal(record["effective_risk_at_entry_pct"])
    gross = Decimal(record["gross_pnl"])
    fees = Decimal(record["fees"])
    entry_fee = Decimal(record["entry_fee"])
    exit_fee = Decimal(record["exit_fee"])
    spread = Decimal(record["spread_cost"])
    slippage = Decimal(record["slippage_cost"])
    impact = Decimal(record["impact_cost"])
    total_cost = Decimal(record["total_cost"])
    net = Decimal(record["net_pnl"])
    realized_r = Decimal(record["realized_r"])
    for field_name, value in (
        ("entry_reference_price", entry_ref),
        ("entry_price", entry_price),
        ("exit_reference_price", exit_ref),
        ("exit_price", exit_price),
        ("quantity", quantity),
        ("entry_notional", entry_notional),
        ("initial_stop_trigger", stop_trigger),
        ("initial_stop_fill", stop_fill),
        ("target_price", target),
        ("planned_risk_amount", planned_risk),
        ("initial_risk_amount", initial_risk),
        ("effective_risk_at_entry_pct", effective_risk),
    ):
        if value <= _ZERO:
            raise ValueError(f"{prefix} {field_name} must be positive")
    for field_name, value in (
        ("gross_pnl", gross),
        ("net_pnl", net),
        ("realized_r", realized_r),
    ):
        if not value.is_finite():
            raise ValueError(f"{prefix} {field_name} must be finite")
    for field_name, value in (
        ("fees", fees),
        ("entry_fee", entry_fee),
        ("exit_fee", exit_fee),
        ("spread_cost", spread),
        ("slippage_cost", slippage),
        ("impact_cost", impact),
        ("total_cost", total_cost),
    ):
        if value < _ZERO:
            raise ValueError(f"{prefix} {field_name} must be non-negative")
    if entry_price != _q(entry_ref * (_ONE + costs.adverse_rate)):
        raise ValueError(f"{prefix} entry fill does not match frozen adverse buy")
    if exit_price != _q(exit_ref * (_ONE - costs.adverse_rate)):
        raise ValueError(f"{prefix} exit fill does not match frozen adverse sell")
    if quantity != _floor_to_step(quantity, _QUANTITY_STEP):
        raise ValueError(f"{prefix} quantity does not match frozen quantity step")
    if entry_notional != _q(quantity * entry_price):
        raise ValueError(f"{prefix} entry notional mismatch")
    if entry_notional < Decimal("10") - _RISK_LIMIT_TOLERANCE:
        raise ValueError(f"{prefix} below minimum notional")
    exit_notional = _q(quantity * exit_price)
    if entry_fee != _q(entry_notional * costs.fee_rate):
        raise ValueError(f"{prefix} entry fee mismatch")
    if exit_fee != _q(exit_notional * costs.fee_rate):
        raise ValueError(f"{prefix} exit fee mismatch")
    if fees != _q(entry_fee + exit_fee):
        raise ValueError(f"{prefix} fees sum mismatch")
    if costs.impact_rate == _ZERO and impact != _ZERO:
        raise ValueError(f"{prefix} zero-impact scenario produced impact cost")
    if total_cost != _q(fees + spread + slippage + impact):
        raise ValueError(f"{prefix} total cost component sum mismatch")
    reference_notional = quantity * (entry_ref + exit_ref)
    for field_name, observed, nominal in (
        ("spread", spread, reference_notional * costs.half_spread_rate),
        ("slippage", slippage, reference_notional * costs.slippage_rate),
        ("impact", impact, reference_notional * costs.impact_rate),
    ):
        if abs(observed - nominal) > _COMPONENT_TOLERANCE:
            raise ValueError(f"{prefix} {field_name} component differs from frozen rate")
    expected_gross = _q((exit_ref - entry_ref) * quantity)
    if gross != expected_gross:
        raise ValueError(f"{prefix} gross PnL mismatch")
    expected_net = _q((exit_notional - exit_fee) - (entry_notional + entry_fee))
    if net != expected_net:
        raise ValueError(f"{prefix} net PnL cash identity mismatch")
    if net != _q(gross - total_cost):
        raise ValueError(f"{prefix} net PnL differs from gross minus total cost")
    if realized_r != _q(net / planned_risk):
        raise ValueError(f"{prefix} realized R mismatch")
    risk_amount = quantity * (entry_price - stop_fill)
    if initial_risk != _q(risk_amount):
        raise ValueError(f"{prefix} initial risk mismatch")
    signal_equity = planned_risk / Decimal("0.01")
    if signal_equity <= _ZERO:
        raise ValueError(f"{prefix} implied signal equity must be positive")
    if effective_risk != _q(risk_amount / signal_equity):
        raise ValueError(f"{prefix} effective risk mismatch")
    if target < _q(entry_price * Decimal("1.02")):
        raise ValueError(f"{prefix} target below frozen 2% minimum-move check")
    if record["exit_reason"] == "stop_loss":
        if exit_ref > stop_trigger:
            raise ValueError(f"{prefix} stop-loss exit reference exceeds stop trigger")
    elif exit_ref <= stop_trigger:
        raise ValueError(f"{prefix} non-stop exit reference must be above stop trigger")
    if stop_fill != _q(stop_trigger * (_ONE - costs.adverse_rate)):
        raise ValueError(f"{prefix} stop fill mismatch")
    signal = signals.get(record["signal_bar_index"])
    if signal is None:
        raise ValueError(f"{prefix} has no matching entry_signal event")
    if stop_trigger != _q(entry_price - Decimal("2.0") * Decimal(signal["atr"])):
        raise ValueError(f"{prefix} stop trigger does not match signed entry/ATR relation")
    if target != Decimal(signal["target"]):
        raise ValueError(f"{prefix} target does not match signal target")
    if initial_risk > planned_risk + _RISK_LIMIT_TOLERANCE:
        raise ValueError(f"{prefix} initial risk exceeds planned risk")
    if effective_risk > Decimal("0.01") + _RISK_LIMIT_TOLERANCE:
        raise ValueError(f"{prefix} effective risk exceeds frozen 1% limit")


def _validate_sizing_and_cap(
    record: dict[str, Any],
    *,
    costs: CostScenario,
    label: str,
    index: int,
    cash_before_entry: Decimal,
) -> None:
    prefix = f"{label} trade {index}"
    entry_price = Decimal(record["entry_price"])
    stop_fill = Decimal(record["initial_stop_fill"])
    planned_risk = Decimal(record["planned_risk_amount"])
    quantity = Decimal(record["quantity"])
    entry_notional = Decimal(record["entry_notional"])
    entry_fee = Decimal(record["entry_fee"])
    risk_per_unit = entry_price - stop_fill
    if risk_per_unit <= _ZERO:
        raise ValueError(f"{prefix} non-positive risk per unit")
    if cash_before_entry <= _ZERO:
        raise ValueError(f"{prefix} non-positive signal equity")
    if planned_risk != cash_before_entry * Decimal("0.01"):
        raise ValueError(f"{prefix} planned risk does not equal frozen 1% of signal equity")
    signal_equity = cash_before_entry
    candidates = {
        "risk": planned_risk / risk_per_unit,
        "exposure": signal_equity * Decimal("0.50") / entry_price,
        "cash": cash_before_entry / (entry_price * (_ONE + costs.fee_rate)),
    }
    minimum = min(candidates.values())
    expected_binding = "+".join(
        sorted(name for name, value in candidates.items() if value == minimum)
    )
    if record["cap_binding"] != expected_binding:
        raise ValueError(f"{prefix} cap_binding contradicts frozen sizing")
    if quantity != _floor_to_step(minimum, _QUANTITY_STEP):
        raise ValueError(f"{prefix} quantity contradicts frozen sizing caps")
    if entry_notional > signal_equity * Decimal("0.50") + _RISK_LIMIT_TOLERANCE:
        raise ValueError(f"{prefix} entry notional exceeds 50% exposure cap")
    if entry_notional + entry_fee > signal_equity + _RISK_LIMIT_TOLERANCE:
        raise ValueError(f"{prefix} entry notional plus fee exceeds available signal equity")
    if entry_notional + entry_fee > cash_before_entry + _RISK_LIMIT_TOLERANCE:
        raise ValueError(f"{prefix} entry notional plus fee exceeds available cash")


def _risk_limits_ok(trades: list[dict[str, Any]]) -> bool:
    previous_exit = -1
    for record in trades:
        quantity = Decimal(record["quantity"])
        planned = Decimal(record["planned_risk_amount"])
        if quantity <= _ZERO or planned <= _ZERO:
            return False
        signal_equity = planned / Decimal("0.01")
        entry_notional = Decimal(record["entry_notional"])
        entry_fee = Decimal(record["entry_fee"])
        if entry_notional > signal_equity * Decimal("0.50") + _RISK_LIMIT_TOLERANCE:
            return False
        if entry_notional + entry_fee > signal_equity + _RISK_LIMIT_TOLERANCE:
            return False
        if Decimal(record["initial_risk_amount"]) > planned + _RISK_LIMIT_TOLERANCE:
            return False
        if Decimal(record["effective_risk_at_entry_pct"]) > (
            Decimal("0.01") + _RISK_LIMIT_TOLERANCE
        ):
            return False
        if record["entry_bar_index"] <= previous_exit:
            return False
        previous_exit = record["exit_bar_index"]
    return True


def _canonical_curve_rows(
    raw_rows: object,
    *,
    window: PeriodWindow,
    label: str,
) -> list[dict[str, Any]]:
    if type(raw_rows) is not list:
        raise ValueError(f"{label} mark_to_market_curve must be a list")
    if len(raw_rows) != window.bars_processed:
        raise ValueError(f"{label} mark_to_market_curve must contain every period bar")
    rows: list[dict[str, Any]] = []
    for index, row in enumerate(raw_rows):
        if type(row) is not dict or set(row) != _CURVE_ROW_KEYS:
            raise ValueError(f"{label} mark_to_market_curve row {index} schema mismatch")
        timestamp = canonical_timestamp(
            row["timestamp"], field_name=f"{label} curve row {index} timestamp"
        )
        expected_timestamp = (window.start + _H4 * (index + 1)).astimezone(UTC).isoformat()
        if timestamp != expected_timestamp:
            raise ValueError(f"{label} mark_to_market_curve row {index} timestamp mismatch")
        cash = _dec(row["cash"], field_name=f"{label} curve row {index} cash")
        position = _dec(
            row["position_value"], field_name=f"{label} curve row {index} position_value"
        )
        equity = _dec(row["equity"], field_name=f"{label} curve row {index} equity")
        if cash < _ZERO or position < _ZERO or equity < _ZERO:
            raise ValueError(f"{label} mark_to_market_curve row {index} has negative balances")
        rows.append(
            {
                "timestamp": timestamp,
                "cash": cash,
                "position_value": position,
                "equity": equity,
            }
        )
    return rows


def _validate_curve_ledger(
    rows: list[dict[str, Any]],
    trades: list[dict[str, Any]],
    *,
    costs: CostScenario,
    window: PeriodWindow,
    label: str,
    final_equity: Decimal,
    candle_closes: Sequence[Decimal],
) -> dict[str, Decimal | float]:
    entries = {trade["entry_bar_index"]: (index, trade) for index, trade in enumerate(trades)}
    exits = {trade["exit_bar_index"]: (index, trade) for index, trade in enumerate(trades)}
    if len(entries) != len(trades) or len(exits) != len(trades):
        raise ValueError(f"{label} multiple trades share an entry/exit bar")
    cash = Decimal("1000")
    active_index: int | None = None
    active_trade: dict[str, Any] | None = None
    for bar, row in enumerate(rows):
        if bar in entries:
            if active_trade is not None:
                raise ValueError(f"{label} curve ledger entry while position already open")
            index, trade = entries[bar]
            _validate_sizing_and_cap(
                trade,
                costs=costs,
                label=label,
                index=index,
                cash_before_entry=cash,
            )
            cash -= Decimal(trade["entry_notional"]) + Decimal(trade["entry_fee"])
            active_index = index
            active_trade = trade
        if bar in exits:
            if active_trade is None or active_index is None:
                raise ValueError(f"{label} curve ledger exit without an open position")
            exit_index, exit_trade = exits[bar]
            if exit_trade is not active_trade or exit_index != active_index:
                raise ValueError(f"{label} curve ledger exit does not match active trade")
            cash += _q(Decimal(exit_trade["quantity"]) * Decimal(exit_trade["exit_price"]))
            cash -= Decimal(exit_trade["exit_fee"])
            active_index = None
            active_trade = None
        expected_cash = _q(cash)
        if row["cash"] != expected_cash:
            raise ValueError(f"{label} curve row {bar} cash does not reconcile to ledger")
        position_value = row["position_value"]
        equity = row["equity"]
        if active_trade is None:
            if position_value != _ZERO:
                raise ValueError(f"{label} curve row {bar} reports position value while flat")
        else:
            if position_value <= _ZERO:
                raise ValueError(f"{label} curve row {bar} missing positive mark-to-market")
            expected_position = _q(Decimal(active_trade["quantity"]) * candle_closes[bar])
            if position_value != expected_position:
                raise ValueError(
                    f"{label} curve row {bar} mark-to-market does not match "
                    "q(quantity * candle.close)"
                )
        if _q(row["cash"] + position_value) != equity:
            raise ValueError(f"{label} curve row {bar} equity identity failed")
    if active_trade is not None:
        raise ValueError(f"{label} curve ledger ends with open position")
    if _q(cash) != final_equity:
        raise ValueError(f"{label} curve final cash does not reconcile to final equity")
    if rows[-1]["equity"] != final_equity:
        raise ValueError(f"{label} final curve equity does not match final equity")

    fractions = [
        (row["position_value"] / row["equity"]) if row["equity"] > _ZERO else _ZERO for row in rows
    ]
    average = sum(fractions, _ZERO) / Decimal(len(fractions)) if fractions else _ZERO
    maximum = max(fractions) if fractions else _ZERO
    entry_fractions: list[Decimal] = []
    deployed = _ZERO
    for trade in trades:
        planned = Decimal(trade["planned_risk_amount"])
        if planned > _ZERO:
            entry_fractions.append(Decimal(trade["entry_notional"]) / (planned / Decimal("0.01")))
        bars = max(1, trade["exit_bar_index"] - trade["entry_bar_index"] + 1)
        deployed += Decimal(trade["entry_notional"]) * Decimal(bars)
    initial_equity = Decimal("1000")
    capital_utilization = (
        min(_ONE, deployed / (initial_equity * Decimal(window.bars_processed)))
        if window.bars_processed > 0
        else _ZERO
    )
    return {
        "average_exposure_fraction": average,
        "max_equity_exposure_fraction": maximum,
        "max_entry_notional_fraction": max(entry_fractions) if entry_fractions else _ZERO,
        "bar_weighted_capital_utilization": capital_utilization,
    }


def _validate_scenario_result(
    raw_result: object,
    *,
    name: str,
    window: PeriodWindow,
    artifact_label: str,
    candle_closes: Sequence[Decimal],
) -> dict[str, Any]:
    label = f"{artifact_label} scenario {name}"
    if type(raw_result) is not dict or set(raw_result) != _SCENARIO_RESULT_KEYS:
        raise ValueError(f"{label} evidence schema mismatch")
    if type(raw_result["cost_scenario"]) is not str or raw_result["cost_scenario"] != name:
        raise ValueError(f"{label} cost_scenario mismatch")
    if (
        type(raw_result["bars_processed"]) is not int
        or raw_result["bars_processed"] != window.bars_processed
    ):
        raise ValueError(f"{label} bars_processed mismatch")
    initial_equity = _dec(raw_result["initial_equity"], field_name=f"{label} initial_equity")
    if initial_equity != Decimal("1000"):
        raise ValueError(f"{label} initial_equity does not match frozen configuration")
    if raw_result["reconciliation_ok"] is not True:
        raise ValueError(f"{label} reconciliation_ok must be true")
    if _dec(raw_result["reconciliation_residual"], field_name=f"{label} residual") != _ZERO:
        raise ValueError(f"{label} reconciliation residual must be zero")
    trades = canonicalize_trades(raw_result["trades"], label=label)
    events = canonicalize_events(raw_result["events"], label=label, bars=window.bars_processed)
    for index, trade in enumerate(trades):
        validate_trade_time_and_bar(trade, window=window, index=index)
    reconcile_trades_and_events(trades, events, window=window)
    _validate_event_economics(events, label=label)
    signals = _signal_events(events, label=label)
    for bar, signal in signals.items():
        if Decimal(signal["close"]) != candle_closes[bar]:
            raise ValueError(
                f"{label} entry_signal at bar {bar} close contradicts candle close evidence"
            )
    costs = COST_SCENARIOS[name]
    for index, trade in enumerate(trades):
        _validate_trade_economics(
            trade,
            costs=costs,
            label=label,
            index=index,
            signals=signals,
        )
    final_equity = _dec(raw_result["final_equity"], field_name=f"{label} final_equity")
    if final_equity <= _ZERO:
        raise ValueError(f"{label} final_equity must be positive")
    net_sum = _q(sum((Decimal(trade["net_pnl"]) for trade in trades), _ZERO))
    if _dec(raw_result["net_pnl_sum"], field_name=f"{label} net_pnl_sum") != net_sum:
        raise ValueError(f"{label} net_pnl_sum does not reconcile to trade ledger")
    if _q(initial_equity + net_sum) != final_equity:
        raise ValueError(f"{label} final equity does not reconcile to trades")
    curve = _canonical_curve_rows(raw_result["mark_to_market_curve"], window=window, label=label)
    exposure = _validate_curve_ledger(
        curve,
        trades,
        costs=costs,
        window=window,
        label=label,
        final_equity=final_equity,
        candle_closes=candle_closes,
    )
    return {
        "name": name,
        "trades": trades,
        "events": events,
        "curve": curve,
        "initial_equity": initial_equity,
        "final_equity": final_equity,
        "net_pnl_sum": net_sum,
        "risk_limits_ok": _risk_limits_ok(trades),
        "exposure": exposure,
    }


def _validate_candle_closes(
    raw_evidence: dict[str, Any],
    *,
    window: PeriodWindow,
    artifact_label: str,
) -> list[Decimal]:
    raw_closes = raw_evidence["candle_closes"]
    if type(raw_closes) is not list or len(raw_closes) != window.bars_processed:
        raise ValueError(f"{artifact_label} candle_closes schema mismatch")
    canonical: list[str] = []
    for index, value in enumerate(raw_closes):
        if type(value) is not str:
            raise ValueError(f"{artifact_label} candle_closes[{index}] must be a string")
        normalized = canonical_decimal_string(
            value, field_name=f"{artifact_label} candle_closes[{index}]"
        )
        if normalized != value:
            raise ValueError(
                f"{artifact_label} candle_closes[{index}] must use canonical exact decimal form"
            )
        close = Decimal(normalized)
        if close <= _ZERO:
            raise ValueError(f"{artifact_label} candle_closes[{index}] must be positive")
        canonical.append(value)
    declared_digest = raw_evidence["market_data_sha256"]
    if type(declared_digest) is not str or len(declared_digest) != 64:
        raise ValueError(f"{artifact_label} market_data_sha256 schema mismatch")
    if declared_digest != market_data_closes_digest(canonical):
        raise ValueError(f"{artifact_label} market_data_sha256 does not match candle_closes")
    return [Decimal(value) for value in canonical]


def _authoritative_candle_price(
    candle: Any,
    field: str,
    *,
    artifact_label: str,
    index: int,
    allow_zero: bool = False,
) -> Decimal:
    if type(candle) is not CandleData:
        raise ValueError(f"{artifact_label} authoritative candle {index} must be CandleData")
    raw = getattr(candle, field)
    if type(raw) is not Decimal:
        raise ValueError(f"{artifact_label} authoritative candle {index} {field} must be Decimal")
    value = raw
    if not value.is_finite():
        raise ValueError(f"{artifact_label} authoritative candle {index} {field} must be finite")
    if allow_zero:
        if value < _ZERO:
            raise ValueError(
                f"{artifact_label} authoritative candle {index} {field} must be non-negative"
            )
    elif value <= _ZERO:
        raise ValueError(f"{artifact_label} authoritative candle {index} {field} must be positive")
    return value


def _validate_authoritative_candles(
    candles: Sequence[Any],
    *,
    canonical_closes: Sequence[Decimal],
    window: PeriodWindow,
    artifact_label: str,
) -> None:
    if isinstance(candles, str | bytes | bytearray) or not isinstance(candles, Sequence):
        raise ValueError(f"{artifact_label} authoritative candles must be a sequence")
    if len(candles) != window.bars_processed:
        raise ValueError(f"{artifact_label} authoritative candles length mismatch")
    for index, candle in enumerate(candles):
        if type(candle) is not CandleData:
            raise ValueError(f"{artifact_label} authoritative candle {index} must be CandleData")
        expected_open = window.start + _H4 * index
        expected_close = expected_open + _H4
        if candle.symbol != "BTCUSDT":
            raise ValueError(f"{artifact_label} authoritative candle {index} symbol mismatch")
        if candle.timeframe != Timeframe.H4:
            raise ValueError(f"{artifact_label} authoritative candle {index} timeframe mismatch")
        if not candle.is_closed:
            raise ValueError(f"{artifact_label} authoritative candle {index} is not closed")
        if candle.open_time != expected_open:
            raise ValueError(f"{artifact_label} authoritative candle {index} timestamp mismatch")
        if candle.close_time != expected_close:
            raise ValueError(f"{artifact_label} authoritative candle {index} close_time mismatch")
        open_price = _authoritative_candle_price(
            candle, "open", artifact_label=artifact_label, index=index
        )
        high = _authoritative_candle_price(
            candle, "high", artifact_label=artifact_label, index=index
        )
        low = _authoritative_candle_price(candle, "low", artifact_label=artifact_label, index=index)
        close = _authoritative_candle_price(
            candle, "close", artifact_label=artifact_label, index=index
        )
        volume = _authoritative_candle_price(
            candle,
            "volume",
            artifact_label=artifact_label,
            index=index,
            allow_zero=True,
        )
        del volume
        if high < max(open_price, close):
            raise ValueError(f"{artifact_label} authoritative candle {index} high below open/close")
        if low > min(open_price, close):
            raise ValueError(f"{artifact_label} authoritative candle {index} low above open/close")
        if high < low:
            raise ValueError(f"{artifact_label} authoritative candle {index} high below low")
        if close != canonical_closes[index]:
            raise ValueError(
                f"{artifact_label} authoritative candle {index} close contradicts evidence"
            )


def _validate_scenario_evidence(
    raw_evidence: object,
    *,
    window: PeriodWindow,
    artifact_label: str,
) -> tuple[dict[str, dict[str, Any]], list[Decimal]]:
    if type(raw_evidence) is not dict or set(raw_evidence) != _SCENARIO_EVIDENCE_KEYS:
        raise ValueError(f"{artifact_label} scenario_evidence schema mismatch")
    if type(raw_evidence["schema_version"]) is not str:
        raise ValueError(f"{artifact_label} scenario_evidence schema_version mismatch")
    if raw_evidence["schema_version"] != _SCENARIO_EVIDENCE_SCHEMA:
        raise ValueError(f"{artifact_label} scenario_evidence schema_version mismatch")
    candle_closes = _validate_candle_closes(
        raw_evidence, window=window, artifact_label=artifact_label
    )
    raw_scenarios = raw_evidence["scenarios"]
    if type(raw_scenarios) is not dict or set(raw_scenarios) != set(_COST_ORDER):
        raise ValueError(f"{artifact_label} scenario_evidence scenario keys mismatch")
    scenarios = {
        name: _validate_scenario_result(
            raw_scenarios[name],
            name=name,
            window=window,
            artifact_label=artifact_label,
            candle_closes=candle_closes,
        )
        for name in _COST_ORDER
    }
    return scenarios, candle_closes


def _validate_scenario_summaries(
    raw_summaries: object,
    scenarios: dict[str, dict[str, Any]],
    *,
    artifact_label: str,
) -> dict[str, float]:
    if type(raw_summaries) is not dict or set(raw_summaries) != set(_COST_ORDER):
        raise ValueError(f"{artifact_label} statistics scenario_summaries keys mismatch")
    returns: dict[str, float] = {}
    for name in _COST_ORDER:
        row = raw_summaries[name]
        scenario = scenarios[name]
        expected_return = float(scenario["final_equity"] / scenario["initial_equity"] - _ONE)
        returns[name] = expected_return
        if type(row) is not dict:
            raise ValueError(f"{artifact_label} scenario summary {name} must be an object")
        expected_keys = {
            "cost_scenario",
            "initial_equity",
            "final_equity",
            "net_return",
            "trade_count",
            "reconciliation_ok",
            "reconciliation_residual",
        }
        if set(row) != expected_keys:
            raise ValueError(f"{artifact_label} scenario summary {name} schema mismatch")
        if row["cost_scenario"] != name:
            raise ValueError(f"{artifact_label} scenario summary {name} cost scenario mismatch")
        if (
            _dec(row["initial_equity"], field_name=f"{artifact_label} summary {name} initial")
            != scenario["initial_equity"]
        ):
            raise ValueError(f"{artifact_label} scenario summary {name} initial equity mismatch")
        if (
            _dec(row["final_equity"], field_name=f"{artifact_label} summary {name} final")
            != scenario["final_equity"]
        ):
            raise ValueError(f"{artifact_label} scenario summary {name} final equity mismatch")
        _close_float(
            row["net_return"],
            expected_return,
            field_name=f"{artifact_label} scenario summary {name} net_return",
        )
        if row["trade_count"] != len(scenario["trades"]):
            raise ValueError(f"{artifact_label} scenario summary {name} trade_count mismatch")
        if row["reconciliation_ok"] is not True:
            raise ValueError(f"{artifact_label} scenario summary {name} reconciliation_ok false")
        if (
            _dec(
                row["reconciliation_residual"],
                field_name=f"{artifact_label} summary {name} residual",
            )
            != _ZERO
        ):
            raise ValueError(f"{artifact_label} scenario summary {name} residual non-zero")
    return returns


def _validate_cost_sensitivity(
    raw_sensitivity: object,
    scenario_returns: dict[str, float],
    *,
    artifact_label: str,
) -> None:
    if type(raw_sensitivity) is not dict:
        raise ValueError(f"{artifact_label} cost_sensitivity must be an object")
    if set(raw_sensitivity) != _COST_SENSITIVITY_KEYS:
        raise ValueError(f"{artifact_label} cost_sensitivity schema mismatch")
    net_returns = raw_sensitivity["net_returns"]
    if type(net_returns) is not dict or set(net_returns) != set(_COST_ORDER):
        raise ValueError(f"{artifact_label} cost_sensitivity net_returns keys mismatch")
    returns_obj = raw_sensitivity["returns"]
    if type(returns_obj) is not dict or set(returns_obj) != set(_COST_ORDER):
        raise ValueError(f"{artifact_label} cost_sensitivity returns keys mismatch")
    for name in _COST_ORDER:
        _close_float(
            net_returns[name],
            scenario_returns[name],
            field_name=f"{artifact_label} cost_sensitivity net_returns.{name}",
        )
        _close_float(
            returns_obj[name],
            scenario_returns[name],
            field_name=f"{artifact_label} cost_sensitivity returns.{name}",
        )
    optimistic_ge_base = scenario_returns["optimistic"] >= scenario_returns["base"]
    base_ge_conservative = scenario_returns["base"] >= scenario_returns["conservative"]
    for key, expected in (
        ("optimistic_ge_base", optimistic_ge_base),
        ("base_ge_conservative", base_ge_conservative),
        ("monotonic_non_increasing", optimistic_ge_base and base_ge_conservative),
    ):
        if raw_sensitivity[key] is not expected:
            raise ValueError(f"{artifact_label} cost_sensitivity {key} contradicts evidence")


def _validate_ledger_audit(
    raw_audit: object,
    scenarios: dict[str, dict[str, Any]],
    *,
    artifact_label: str,
) -> None:
    if type(raw_audit) is not dict:
        raise ValueError(f"{artifact_label} ledger_audit must be an object")
    if set(raw_audit) != _LEDGER_AUDIT_KEYS:
        raise ValueError(f"{artifact_label} ledger_audit schema mismatch")
    base = raw_audit["base"]
    by_scenario = raw_audit["by_scenario"]
    if type(base) is not dict or type(by_scenario) is not dict:
        raise ValueError(f"{artifact_label} ledger_audit schema mismatch")
    expected_base_keys = {
        "ok",
        "trade_count",
        "errors",
        "cash_final_replayed",
        "timestamps_verified",
        "fills_verified",
        "fees_verified",
        "ledger_identities_verified",
    }
    if set(base) != expected_base_keys:
        raise ValueError(f"{artifact_label} ledger_audit base schema mismatch")
    base_scenario = scenarios["base"]
    if base["ok"] is not True or base["errors"] != []:
        raise ValueError(f"{artifact_label} ledger_audit base reports failed ledger")
    if base["trade_count"] != len(base_scenario["trades"]):
        raise ValueError(f"{artifact_label} ledger_audit base trade_count mismatch")
    if (
        _dec(base["cash_final_replayed"], field_name=f"{artifact_label} ledger cash_final_replayed")
        != base_scenario["final_equity"]
    ):
        raise ValueError(f"{artifact_label} ledger_audit base final cash mismatch")
    for flag in (
        "timestamps_verified",
        "fills_verified",
        "fees_verified",
        "ledger_identities_verified",
    ):
        if base[flag] is not True:
            raise ValueError(f"{artifact_label} ledger_audit base {flag} must be true")
    if set(by_scenario) != set(_COST_ORDER):
        raise ValueError(f"{artifact_label} ledger_audit by_scenario keys mismatch")
    for name in _COST_ORDER:
        row = by_scenario[name]
        if type(row) is not dict or set(row) != {"ok", "trade_count", "errors"}:
            raise ValueError(f"{artifact_label} ledger_audit by_scenario.{name} schema mismatch")
        if row["ok"] is not True or row["errors"] != []:
            raise ValueError(f"{artifact_label} ledger_audit by_scenario.{name} failed")
        if row["trade_count"] != len(scenarios[name]["trades"]):
            raise ValueError(
                f"{artifact_label} ledger_audit by_scenario.{name} trade_count mismatch"
            )


def _validate_benchmark_row(
    row: object,
    *,
    expected_name: str,
    exposure_fraction: Decimal,
    costs: CostScenario,
    initial_equity: Decimal,
    window: PeriodWindow,
    label: str,
) -> float:
    if type(row) is not dict:
        raise ValueError(f"{label} benchmark {expected_name} must be an object")
    expected_keys = {
        "name",
        "exposure_fraction",
        "initial_equity",
        "final_equity",
        "gross_pnl_before_costs",
        "fees",
        "adverse_cost",
        "total_cost",
        "net_pnl",
        "total_return",
        "entry_fill",
        "exit_fill",
        "quantity",
        "entry_notional",
        "entry_fee",
        "exit_notional",
        "exit_fee",
        "start",
        "end",
        "entry_reference_price",
        "exit_reference_price",
    }
    if set(row) != expected_keys:
        raise ValueError(f"{label} benchmark {expected_name} schema mismatch")
    if row["name"] != expected_name:
        raise ValueError(f"{label} benchmark name mismatch")
    _close_float(
        row["exposure_fraction"],
        float(exposure_fraction),
        field_name=f"{label} benchmark {expected_name} exposure_fraction",
    )
    entry_ref = _dec(row["entry_reference_price"], field_name=f"{label} benchmark entry reference")
    exit_ref = _dec(row["exit_reference_price"], field_name=f"{label} benchmark exit reference")
    if entry_ref <= _ZERO or exit_ref <= _ZERO:
        raise ValueError(f"{label} benchmark reference prices must be positive")
    entry_fill = _q(entry_ref * (_ONE + costs.adverse_rate))
    exit_fill = _q(exit_ref * (_ONE - costs.adverse_rate))
    allocated = initial_equity * exposure_fraction
    quantity = _floor_to_step(allocated / (entry_fill * (_ONE + costs.fee_rate)))
    entry_notional = _q(quantity * entry_fill)
    entry_fee = _q(entry_notional * costs.fee_rate)
    exit_notional = _q(quantity * exit_fill)
    exit_fee = _q(exit_notional * costs.fee_rate)
    final_equity = _q(initial_equity - entry_notional - entry_fee + exit_notional - exit_fee)
    gross = _q((exit_ref - entry_ref) * quantity)
    adverse = _q((entry_notional - quantity * entry_ref) + (quantity * exit_ref - exit_notional))
    total_cost = _q(entry_fee + exit_fee + adverse)
    net_pnl = _q(final_equity - initial_equity)
    expected_strings = {
        "initial_equity": initial_equity,
        "final_equity": final_equity,
        "gross_pnl_before_costs": gross,
        "fees": _q(entry_fee + exit_fee),
        "adverse_cost": adverse,
        "total_cost": total_cost,
        "net_pnl": net_pnl,
        "entry_fill": entry_fill,
        "exit_fill": exit_fill,
        "quantity": quantity,
        "entry_notional": entry_notional,
        "entry_fee": entry_fee,
        "exit_notional": exit_notional,
        "exit_fee": exit_fee,
    }
    for key, expected in expected_strings.items():
        if _dec(row[key], field_name=f"{label} benchmark {expected_name} {key}") != expected:
            raise ValueError(f"{label} benchmark {expected_name} {key} mismatch")
    expected_return = float(final_equity / initial_equity - _ONE)
    _close_float(
        row["total_return"],
        expected_return,
        field_name=f"{label} benchmark {expected_name} total_return",
    )
    if canonical_timestamp(row["start"], field_name=f"{label} benchmark start") != (
        window.start.astimezone(UTC).isoformat()
    ):
        raise ValueError(f"{label} benchmark {expected_name} start mismatch")
    expected_end = (window.end_exclusive - _H4).astimezone(UTC).isoformat()
    if canonical_timestamp(row["end"], field_name=f"{label} benchmark end") != expected_end:
        raise ValueError(f"{label} benchmark {expected_name} end mismatch")
    return expected_return


def _validate_benchmarks(
    raw_benchmarks: object,
    *,
    scenarios: dict[str, dict[str, Any]],
    window: PeriodWindow,
    artifact_label: str,
    authoritative_candles: Sequence[Any] | None = None,
) -> dict[str, float]:
    if type(raw_benchmarks) is not dict:
        raise ValueError(f"{artifact_label} benchmarks must be an object")
    required = {
        "definition",
        "cash",
        "buy_and_hold_full",
        "buy_and_hold_risk_matched",
        "buy_and_hold_exposure_matched",
        "candidate_mean_exposure_fraction",
        "candidate_bar_weighted_capital_utilization",
        "candidate_exposure",
    }
    if set(raw_benchmarks) != required:
        raise ValueError(f"{artifact_label} benchmarks schema mismatch")
    if type(raw_benchmarks["definition"]) is not str or not raw_benchmarks["definition"].strip():
        raise ValueError(f"{artifact_label} benchmark definition missing")
    cash = raw_benchmarks["cash"]
    if type(cash) is not dict or set(cash) != {
        "name",
        "exposure_fraction",
        "initial_equity",
        "final_equity",
        "total_return",
        "max_drawdown",
        "cost_total",
    }:
        raise ValueError(f"{artifact_label} cash benchmark schema mismatch")
    if cash["name"] != "cash":
        raise ValueError(f"{artifact_label} cash benchmark name mismatch")
    _close_float(cash["exposure_fraction"], 0.0, field_name=f"{artifact_label} cash exposure")
    _close_float(cash["total_return"], 0.0, field_name=f"{artifact_label} cash return")
    _close_float(cash["max_drawdown"], 0.0, field_name=f"{artifact_label} cash drawdown")
    if _dec(cash["initial_equity"], field_name="cash initial") != Decimal("1000"):
        raise ValueError(f"{artifact_label} cash benchmark initial equity mismatch")
    if _dec(cash["final_equity"], field_name="cash final") != Decimal("1000"):
        raise ValueError(f"{artifact_label} cash benchmark final equity mismatch")
    if _dec(cash["cost_total"], field_name="cash cost") != _ZERO:
        raise ValueError(f"{artifact_label} cash benchmark cost mismatch")

    exposure = scenarios["base"]["exposure"]
    expected_candidate_exposure = {
        "average_exposure_fraction": float(exposure["average_exposure_fraction"]),
        "max_equity_exposure_fraction": float(exposure["max_equity_exposure_fraction"]),
        "max_entry_notional_fraction": float(exposure["max_entry_notional_fraction"]),
        "bar_weighted_capital_utilization": float(exposure["bar_weighted_capital_utilization"]),
    }
    for key, expected in (
        (
            "candidate_mean_exposure_fraction",
            expected_candidate_exposure["average_exposure_fraction"],
        ),
        (
            "candidate_bar_weighted_capital_utilization",
            expected_candidate_exposure["bar_weighted_capital_utilization"],
        ),
    ):
        _close_float(
            raw_benchmarks[key],
            expected,
            field_name=f"{artifact_label} benchmarks {key}",
        )
    candidate_exposure = raw_benchmarks["candidate_exposure"]
    if type(candidate_exposure) is not dict or set(candidate_exposure) != set(
        expected_candidate_exposure
    ):
        raise ValueError(f"{artifact_label} benchmarks candidate_exposure schema mismatch")
    for key, expected in expected_candidate_exposure.items():
        _close_float(
            candidate_exposure[key],
            expected,
            field_name=f"{artifact_label} benchmarks candidate_exposure.{key}",
        )
    base_costs = COST_SCENARIOS["base"]
    initial = Decimal("1000")
    full_return = _validate_benchmark_row(
        raw_benchmarks["buy_and_hold_full"],
        expected_name="buy_and_hold_full",
        exposure_fraction=_ONE,
        costs=base_costs,
        initial_equity=initial,
        window=window,
        label=artifact_label,
    )
    risk_fraction = exposure["bar_weighted_capital_utilization"]
    matched_return = _validate_benchmark_row(
        raw_benchmarks["buy_and_hold_risk_matched"],
        expected_name="buy_and_hold_risk_matched",
        exposure_fraction=risk_fraction,
        costs=base_costs,
        initial_equity=initial,
        window=window,
        label=artifact_label,
    )
    alias = raw_benchmarks["buy_and_hold_exposure_matched"]
    if type(alias) is not dict:
        raise ValueError(f"{artifact_label} exposure-matched benchmark must be an object")
    alias_without_name = {key: value for key, value in alias.items() if key != "name"}
    matched = raw_benchmarks["buy_and_hold_risk_matched"]
    matched_without_name = {key: value for key, value in matched.items() if key != "name"}
    if alias_without_name != matched_without_name or alias.get("name") != (
        "buy_and_hold_exposure_matched"
    ):
        raise ValueError(f"{artifact_label} exposure-matched benchmark contradicts risk-matched")
    if authoritative_candles is not None:
        expected_entry = _authoritative_candle_price(
            authoritative_candles[0], "open", artifact_label=artifact_label, index=0
        )
        expected_exit = _authoritative_candle_price(
            authoritative_candles[-1],
            "close",
            artifact_label=artifact_label,
            index=len(authoritative_candles) - 1,
        )
        for name in ("buy_and_hold_full", "buy_and_hold_risk_matched"):
            row = raw_benchmarks[name]
            assert type(row) is dict
            if (
                _dec(
                    row["entry_reference_price"],
                    field_name=f"{artifact_label} benchmark {name} entry ref",
                )
                != expected_entry
                or _dec(
                    row["exit_reference_price"],
                    field_name=f"{artifact_label} benchmark {name} exit ref",
                )
                != expected_exit
            ):
                raise ValueError(
                    f"{artifact_label} benchmark {name} reference prices contradict "
                    "authoritative candles"
                )
    return {
        "cash": 0.0,
        "buy_and_hold_full": full_return,
        "buy_and_hold_risk_matched": matched_return,
        "buy_and_hold_exposure_matched": matched_return,
    }


def _derive_gap_stop_report(trades: list[dict[str, Any]]) -> dict[str, Any]:
    gap_trades: list[dict[str, Any]] = []
    normal_stops: list[dict[str, Any]] = []
    for trade in trades:
        if trade["exit_reason"] != "stop_loss":
            continue
        if Decimal(trade["exit_reference_price"]) < Decimal(trade["initial_stop_trigger"]):
            gap_trades.append(trade)
        else:
            normal_stops.append(trade)
    gap_net = _q(sum((Decimal(t["net_pnl"]) for t in gap_trades), _ZERO))
    normal_net = _q(sum((Decimal(t["net_pnl"]) for t in normal_stops), _ZERO))
    excess = _q(
        sum(
            (
                max(_ZERO, -Decimal(t["net_pnl"]) - Decimal(t["initial_risk_amount"]))
                for t in gap_trades
            ),
            _ZERO,
        )
    )
    gap_r = [Decimal(t["realized_r"]) for t in gap_trades]
    return {
        "gap_through_stop_count": len(gap_trades),
        "gap_through_stop_trade_ids": [t["trade_id"] for t in gap_trades],
        "gap_through_stop_net_pnl": str(gap_net),
        "gap_through_stop_loss_beyond_initial_risk": str(excess),
        "gap_through_stop_mean_realized_r": (
            float(sum(gap_r, _ZERO) / Decimal(len(gap_r))) if gap_r else None
        ),
        "gap_through_stop_worst_realized_r": float(min(gap_r)) if gap_r else None,
        "normal_stop_loss_count": len(normal_stops),
        "normal_stop_loss_trade_ids": [t["trade_id"] for t in normal_stops],
        "normal_stop_loss_net_pnl": str(normal_net),
        "all_stop_loss_count": len(gap_trades) + len(normal_stops),
        "classification_rule": (
            "stop_loss with exit_reference_price < initial_stop_trigger is a "
            "gap-through stop; all other stop_loss exits are normal stops"
        ),
    }


def _assert_gap_report_equal(observed: object, expected: dict[str, Any], *, label: str) -> None:
    if type(observed) is not dict or set(observed) != set(expected):
        raise ValueError(f"{label} gap_stop_report schema mismatch")
    for key, value in expected.items():
        if key.endswith("_net_pnl") or key.endswith("_risk"):
            if _dec(observed[key], field_name=f"{label} gap report {key}") != Decimal(str(value)):
                raise ValueError(f"{label} gap_stop_report {key} mismatch")
        elif isinstance(value, float):
            _close_float(observed[key], value, field_name=f"{label} gap report {key}")
        elif observed[key] != value:
            raise ValueError(f"{label} gap_stop_report {key} mismatch")


def _summary_row(trades: list[dict[str, Any]]) -> dict[str, Any]:
    count = len(trades)
    gross = sum((Decimal(t["gross_pnl"]) for t in trades), _ZERO)
    net = sum((Decimal(t["net_pnl"]) for t in trades), _ZERO)
    cost = sum((Decimal(t["total_cost"]) for t in trades), _ZERO)
    planned = sum((Decimal(t["planned_risk_amount"]) for t in trades), _ZERO)
    notional = sum((Decimal(t["entry_notional"]) for t in trades), _ZERO)
    wins = sum((1 for t in trades if Decimal(t["net_pnl"]) > _ZERO), 0)
    gross_bp = float(gross / notional * Decimal("10000")) if notional > _ZERO else None
    net_r = float(net / planned) if planned > _ZERO else None
    return {
        "trade_count": count,
        "gross_pnl_before_costs": str(_q(gross)),
        "net_pnl": str(_q(net)),
        "total_cost": str(_q(cost)),
        "gross_expectancy_bp": gross_bp,
        "net_expectancy_r": net_r,
        "win_rate": wins / count if count else None,
        "entry_notional_sum": str(_q(notional)),
        "planned_risk_sum": str(_q(planned)),
        "win_count": wins,
    }


def _half_year_key(timestamp: str) -> str:
    stamp = datetime.fromisoformat(timestamp)
    return f"{stamp.year:04d}-H{1 if stamp.month <= 6 else 2}"


def _derive_half_year_report(trades: list[dict[str, Any]]) -> dict[str, Any]:
    groups: dict[str, list[dict[str, Any]]] = {}
    for trade in trades:
        key = _half_year_key(trade["entry_execution_timestamp"])
        groups.setdefault(key, []).append(trade)
    return {key: _summary_row(groups[key]) for key in sorted(groups)}


def _validate_summary_row(
    observed: object,
    *,
    label: str,
    allow_zero: bool,
) -> tuple[int, Decimal, Decimal, Decimal, Decimal, Decimal, int]:
    if type(observed) is not dict or set(observed) != _SUMMARY_ROW_KEYS:
        raise ValueError(f"{label} summary row schema mismatch")
    count = _require_int(
        observed["trade_count"], field_name=f"{label}.trade_count", nonnegative=True
    )
    if not allow_zero and count <= 0:
        raise ValueError(f"{label}.trade_count must be positive")
    gross = _report_decimal(
        observed["gross_pnl_before_costs"], field_name=f"{label}.gross_pnl_before_costs"
    )
    net = _report_decimal(observed["net_pnl"], field_name=f"{label}.net_pnl")
    cost = _report_decimal(observed["total_cost"], field_name=f"{label}.total_cost")
    notional = _report_decimal(
        observed["entry_notional_sum"], field_name=f"{label}.entry_notional_sum"
    )
    planned = _report_decimal(observed["planned_risk_sum"], field_name=f"{label}.planned_risk_sum")
    if notional < _ZERO or planned < _ZERO:
        raise ValueError(f"{label} denominators must be non-negative")
    wins = _require_int(observed["win_count"], field_name=f"{label}.win_count", nonnegative=True)
    if wins > count:
        raise ValueError(f"{label}.win_count exceeds trade_count")
    if net != gross - cost:
        raise ValueError(f"{label} net/gross/cost mismatch")
    expected_bp = float(gross / notional * Decimal("10000")) if notional > _ZERO else None
    expected_r = float(net / planned) if planned > _ZERO else None
    expected_win_rate = wins / count if count else None
    _close_float_or_none(
        observed["gross_expectancy_bp"],
        expected_bp,
        field_name=f"{label}.gross_expectancy_bp",
        tolerance=_SUMMARY_RATIO_TOLERANCE,
    )
    _close_float_or_none(
        observed["net_expectancy_r"],
        expected_r,
        field_name=f"{label}.net_expectancy_r",
        tolerance=_SUMMARY_RATIO_TOLERANCE,
    )
    _close_float_or_none(
        observed["win_rate"],
        expected_win_rate,
        field_name=f"{label}.win_rate",
    )
    return count, gross, net, cost, notional, planned, wins


def _assert_summary_row_equal(observed: object, expected: dict[str, Any], *, label: str) -> None:
    count, gross, net, cost, notional, planned, wins = _validate_summary_row(
        observed, label=label, allow_zero=True
    )
    assert type(observed) is dict
    expected_count = expected["trade_count"]
    if count != expected_count:
        raise ValueError(f"{label}.trade_count mismatch")
    expected_gross = _report_decimal(
        expected["gross_pnl_before_costs"], field_name=f"{label} expected gross"
    )
    expected_net = _report_decimal(expected["net_pnl"], field_name=f"{label} expected net")
    expected_cost = _report_decimal(expected["total_cost"], field_name=f"{label} expected cost")
    expected_notional = _report_decimal(
        expected["entry_notional_sum"], field_name=f"{label} expected notional"
    )
    expected_planned = _report_decimal(
        expected["planned_risk_sum"], field_name=f"{label} expected planned"
    )
    if (
        gross != expected_gross
        or net != expected_net
        or cost != expected_cost
        or notional != expected_notional
        or planned != expected_planned
        or wins != expected["win_count"]
    ):
        raise ValueError(f"{label} summary row values mismatch")


def _validate_regime_context_section(
    groups: object,
    *,
    section: str,
    trades: list[dict[str, Any]],
    artifact_label: str,
) -> None:
    if type(groups) is not dict:
        raise ValueError(f"{artifact_label} regime_analysis missing {section}")
    prefix = f"{artifact_label} regime {section}"
    row_count = 0
    row_gross = _ZERO
    row_net = _ZERO
    row_cost = _ZERO
    row_notional = _ZERO
    row_planned = _ZERO
    row_wins = 0
    for group_name, row in groups.items():
        if type(group_name) is not str or not group_name:
            raise ValueError(f"{prefix} group name must be a non-empty string")
        if section == "by_trend_context":
            if group_name not in _TREND_CONTEXTS:
                raise ValueError(f"{prefix} invalid group name {group_name!r}")
        elif section == "by_volatility_context":
            if group_name not in _VOLATILITY_CONTEXTS:
                raise ValueError(f"{prefix} invalid group name {group_name!r}")
        else:
            if group_name.count("|") != 1:
                raise ValueError(f"{prefix} invalid group name {group_name!r}")
            trend_name, volatility_name = group_name.split("|")
            if trend_name not in _TREND_CONTEXTS or volatility_name not in _VOLATILITY_CONTEXTS:
                raise ValueError(f"{prefix} invalid group name {group_name!r}")
        count, gross, net, cost, notional, planned, wins = _validate_summary_row(
            row, label=f"{prefix}.{group_name}", allow_zero=False
        )
        row_count += count
        row_gross += gross
        row_net += net
        row_cost += cost
        row_notional += notional
        row_planned += planned
        row_wins += wins
    total_count = len(trades)
    total_gross = sum((Decimal(t["gross_pnl"]) for t in trades), _ZERO)
    total_net = sum((Decimal(t["net_pnl"]) for t in trades), _ZERO)
    total_cost = sum((Decimal(t["total_cost"]) for t in trades), _ZERO)
    total_notional = sum((Decimal(t["entry_notional"]) for t in trades), _ZERO)
    total_planned = sum((Decimal(t["planned_risk_amount"]) for t in trades), _ZERO)
    total_wins = sum((1 for t in trades if Decimal(t["net_pnl"]) > _ZERO), 0)
    if (
        row_count != total_count
        or _q(row_gross) != _q(total_gross)
        or _q(row_net) != _q(total_net)
        or _q(row_cost) != _q(total_cost)
        or _q(row_notional) != _q(total_notional)
        or row_wins != total_wins
        or abs(row_planned - _q(total_planned)) > Decimal("0.000001") * max(1, len(groups))
    ):
        raise ValueError(f"{artifact_label} regime {section} contradicts trade totals")


def _validate_regime_analysis(
    raw_regime: object,
    trades: list[dict[str, Any]],
    *,
    artifact_label: str,
) -> dict[str, Any]:
    if type(raw_regime) is not dict:
        raise ValueError(f"{artifact_label} regime_analysis must be an object")
    if set(raw_regime) != _REGIME_ANALYSIS_KEYS:
        raise ValueError(f"{artifact_label} regime_analysis schema mismatch")
    for field_name in (
        "note",
        "trend_context_definition",
        "volatility_context_definition",
    ):
        _require_str(raw_regime[field_name], field_name=f"{artifact_label} regime {field_name}")
    expected_half = _derive_half_year_report(trades)
    observed_half = raw_regime["by_calendar_half_year"]
    if type(observed_half) is not dict or set(observed_half) != set(expected_half):
        raise ValueError(f"{artifact_label} regime half-year keys mismatch")
    for key, row in expected_half.items():
        if type(key) is not str or _HALF_YEAR_RE.fullmatch(key) is None:
            raise ValueError(f"{artifact_label} regime half-year key mismatch")
        _assert_summary_row_equal(
            observed_half[key],
            row,
            label=f"{artifact_label} regime half-year {key}",
        )
    for section in (
        "by_trend_context",
        "by_volatility_context",
        "by_combined_context",
    ):
        _validate_regime_context_section(
            raw_regime[section],
            section=section,
            trades=trades,
            artifact_label=artifact_label,
        )
    return copy.deepcopy(raw_regime)


def _validate_regime_against_candles(
    raw_regime: dict[str, Any],
    candles: Sequence[Any],
    trades: list[dict[str, Any]],
    *,
    artifact_label: str,
) -> None:
    from .metrics import regime_analysis

    expected = regime_analysis(list(candles), [Trade(**trade) for trade in trades])
    for field_name in (
        "note",
        "trend_context_definition",
        "volatility_context_definition",
    ):
        if (
            type(raw_regime[field_name]) is not str
            or raw_regime[field_name] != expected[field_name]
        ):
            raise ValueError(
                f"{artifact_label} regime {field_name} contradicts authoritative candles"
            )
    for section in (
        "by_calendar_half_year",
        "by_trend_context",
        "by_volatility_context",
        "by_combined_context",
    ):
        observed_section = raw_regime[section]
        expected_section = expected[section]
        if type(observed_section) is not dict or set(observed_section) != set(expected_section):
            raise ValueError(f"{artifact_label} regime {section} contradicts authoritative candles")
        for key, expected_row in expected_section.items():
            _assert_summary_row_equal(
                observed_section[key],
                expected_row,
                label=f"{artifact_label} regime {section}.{key}",
            )


@dataclass(frozen=True)
class ValidatedSourceArtifact:
    label: str
    window: PeriodWindow
    decision: str
    canonical_config: dict[str, Any]
    trades: list[dict[str, Any]]
    events: list[dict[str, Any]]
    initial_equity: Decimal
    final_equity: Decimal
    net_pnl_sum: Decimal
    scenario_returns: dict[str, float]
    benchmark_returns: dict[str, float]
    risk_limits_ok: bool
    ledger_ok: bool
    base_curve: list[dict[str, Any]]
    base_exposure: dict[str, Decimal]
    gap_stop_report: dict[str, Any]
    regime_analysis: dict[str, Any]


_REQUIRED_ARTIFACT_KEYS = frozenset(
    {
        "schema_version",
        "harness_version",
        "statistics_method_version",
        "benchmark_method_version",
        "strategy_id",
        "strategy_version",
        "preregistration_sha256",
        "config_hash",
        "repository_commit",
        "period",
        "config",
        "cost_scenario",
        "cost_scenarios_bp_per_side",
        "candidate",
        "scenario_evidence",
        "daily_equity_curve",
        "statistics",
        "ledger_audit",
        "decision",
        "decision_reason",
        "gates",
        "gate_metrics",
        "benchmarks",
        "gap_stop_report",
        "regime_analysis",
    }
)


def _validate_artifact_provenance(
    output: object,
    *,
    expected_label: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    if type(output) is not dict:
        raise ValueError(f"{expected_label} artifact must be a JSON object")
    _assert_finite_json(output, path=f"{expected_label} artifact")
    output_dict: dict[str, Any] = output
    if set(output_dict) != _REQUIRED_ARTIFACT_KEYS:
        missing = _REQUIRED_ARTIFACT_KEYS - set(output_dict)
        extra = set(output_dict) - _REQUIRED_ARTIFACT_KEYS
        if missing:
            raise ValueError(
                f"{expected_label} artifact is missing required fields: {sorted(missing)}"
            )
        raise ValueError(
            f"{expected_label} artifact has unexpected top-level fields: {sorted(extra)}"
        )
    for field, expected in (
        ("schema_version", HARNESS_VERSION),
        ("harness_version", HARNESS_VERSION),
        ("statistics_method_version", STATISTICS_METHOD_VERSION),
        ("benchmark_method_version", BENCHMARK_METHOD_VERSION),
        ("strategy_id", STRATEGY_ID),
        ("strategy_version", STRATEGY_VERSION),
        ("preregistration_sha256", PREREGISTRATION_SHA256),
        ("cost_scenario", "base"),
    ):
        value = output_dict[field]
        if type(value) is not str or value != expected:
            raise ValueError(f"{expected_label} artifact {field} mismatch")
    repository_commit = output_dict["repository_commit"]
    if repository_commit is not None and type(repository_commit) is not str:
        raise ValueError(f"{expected_label} artifact repository_commit schema mismatch")
    if type(output_dict["decision_reason"]) is not str:
        raise ValueError(f"{expected_label} artifact decision_reason must be a string")
    declared_hash = output_dict["config_hash"]
    if type(declared_hash) is not str or not declared_hash:
        raise FrozenConfigurationError(
            f"{expected_label} artifact config_hash must be a non-empty string"
        )
    validate_artifact_cost_table(output_dict["cost_scenarios_bp_per_side"])
    decision = output_dict["decision"]
    if type(decision) is not str or decision not in {"PASS", "FAIL", "INCONCLUSIVE"}:
        raise ValueError("invalid input artifact decision")
    if type(output_dict["config"]) is not dict:
        raise FrozenConfigurationError("artifact embedded config must be an object")
    validate_artifact_config(
        output_dict["config"],
        declared_config_hash=declared_hash,
    )
    candidate = output_dict["candidate"]
    if type(candidate) is not dict or set(candidate) != _CANDIDATE_KEYS:
        raise ValueError(f"{expected_label} artifact candidate schema mismatch")
    for field in ("initial_equity", "final_equity", "reconciliation_residual"):
        if type(candidate[field]) is not str:
            raise ValueError(f"{expected_label} artifact candidate {field} must be a string")
    for field in ("bars_processed", "trade_count"):
        _require_int(
            candidate[field],
            field_name=f"{expected_label} artifact candidate {field}",
            nonnegative=True,
        )
    _require_bool(
        candidate["reconciliation_ok"],
        field_name=f"{expected_label} artifact candidate reconciliation_ok",
    )
    _require_float_or_none(
        candidate["net_return"],
        field_name=f"{expected_label} artifact candidate net_return",
        allow_none=False,
    )
    for field in ("trades", "events", "mark_to_market_curve"):
        if type(candidate[field]) is not list:
            raise ValueError(f"{expected_label} artifact candidate {field} must be a list")
    statistics = output_dict["statistics"]
    if type(statistics) is not dict or set(statistics) != _STATISTICS_KEYS:
        raise ValueError(f"{expected_label} artifact statistics schema mismatch")
    if type(statistics["trade"]) is not dict:
        raise ValueError(f"{expected_label} artifact is missing trade statistics")
    if type(statistics["portfolio_bootstraps"]) is not dict:
        raise ValueError(f"{expected_label} artifact portfolio_bootstraps schema mismatch")
    if type(statistics["folds"]) is not dict:
        raise ValueError(f"{expected_label} artifact folds schema mismatch")
    if type(statistics["exposure"]) is not dict:
        raise ValueError(f"{expected_label} artifact exposure schema mismatch")
    if type(statistics["scenario_summaries"]) is not dict:
        raise ValueError(f"{expected_label} artifact scenario_summaries schema mismatch")
    if type(statistics["cost_sensitivity"]) is not dict:
        raise ValueError(f"{expected_label} artifact cost_sensitivity schema mismatch")
    _require_bool(
        statistics["risk_limits_ok"],
        field_name=f"{expected_label} artifact statistics risk_limits_ok",
    )
    _require_int(
        statistics["daily_return_count"],
        field_name=f"{expected_label} artifact statistics daily_return_count",
        nonnegative=True,
    )
    _require_float_or_none(
        statistics["max_drawdown"],
        field_name=f"{expected_label} artifact statistics max_drawdown",
        allow_none=False,
    )
    if type(output_dict["ledger_audit"]) is not dict:
        raise ValueError(f"{expected_label} artifact is missing ledger audit")
    if type(output_dict["benchmarks"]) is not dict:
        raise ValueError(f"{expected_label} artifact benchmarks schema mismatch")
    if type(output_dict["gap_stop_report"]) is not dict:
        raise ValueError(f"{expected_label} artifact gap_stop_report schema mismatch")
    if type(output_dict["regime_analysis"]) is not dict:
        raise ValueError(f"{expected_label} artifact regime_analysis schema mismatch")
    if type(output_dict["daily_equity_curve"]) is not list:
        raise ValueError(f"{expected_label} artifact daily_equity_curve schema mismatch")
    return output_dict, output_dict["config"]


def _curve_tokens(rows: list[dict[str, Any]]) -> list[tuple[str, Decimal, Decimal, Decimal]]:
    return [
        (
            row["timestamp"],
            Decimal(canonical_decimal_string(row["cash"], field_name="curve cash")),
            Decimal(canonical_decimal_string(row["position_value"], field_name="curve position")),
            Decimal(canonical_decimal_string(row["equity"], field_name="curve equity")),
        )
        for row in rows
    ]


def validate_source_artifact(
    output: object,
    *,
    expected_label: str,
    candles: Sequence[Any] | None = None,
) -> ValidatedSourceArtifact:
    """Apply the complete Stage 3BA artifact trust-boundary pipeline.

    Order is fixed: mandatory authoritative-candle presence -> JSON
    finiteness/exact-type checks -> frozen configuration and provenance
    identity -> exact artifact/period schema and boundary -> canonical
    trade/event parsing -> duplicate/conflict rejection -> lifecycle
    reconciliation -> full economic/accounting/risk validation under all
    frozen cost scenarios -> exact report/benchmark/curve/scenario evidence
    verification -> derived counts and returns.  Authoritative candles are
    mandatory: embedded close evidence alone is never trusted for mark
    validity, benchmark references, or regime grouping.
    """

    validate_config(FROZEN_CONFIG)
    if candles is None:
        raise ValueError(f"{expected_label} authoritative candles are required")
    if isinstance(candles, str | bytes | bytearray) or not isinstance(candles, Sequence):
        raise ValueError(f"{expected_label} authoritative candles must be a sequence")
    candle_list = list(candles)
    artifact, _embedded_config = _validate_artifact_provenance(
        output, expected_label=expected_label
    )
    period_schema = extract_period_metadata(artifact, expected_label=expected_label)
    if type(artifact["decision"]) is not str or artifact["decision"] != "INCONCLUSIVE":
        raise ValueError(
            f"{expected_label} source-period artifact decision must be INCONCLUSIVE "
            "because single-period G2 sample context is incomplete"
        )
    candidate = artifact["candidate"]
    raw_trades = candidate["trades"]
    raw_events = candidate["events"]
    if type(raw_trades) is not list:
        raise ValueError(f"{expected_label} artifact trades must be a list")
    if type(raw_events) is not list:
        raise ValueError(f"{expected_label} artifact events must be a list")
    trades = canonicalize_trades(raw_trades, label=expected_label)
    events = canonicalize_events(
        raw_events, label=expected_label, bars=period_schema.bars_processed
    )
    window = validate_period_window(artifact, expected_label=expected_label)
    for index, trade in enumerate(trades):
        validate_trade_time_and_bar(trade, window=window, index=index)
    reconcile_trades_and_events(trades, events, window=window)
    if candidate["trade_count"] != len(trades):
        raise ValueError(f"{expected_label} artifact trade_count does not match actual trades")
    statistics = artifact["statistics"]
    if statistics["trade"].get("trade_count") != len(trades):
        raise ValueError(
            f"{expected_label} artifact statistics trade_count does not match actual trades"
        )

    # Validate the base candidate through the same complete economic pipeline
    # represented by its integrity-bound scenario evidence.
    scenarios, candle_closes = _validate_scenario_evidence(
        artifact["scenario_evidence"],
        window=window,
        artifact_label=expected_label,
    )
    _validate_authoritative_candles(
        candle_list,
        canonical_closes=candle_closes,
        window=window,
        artifact_label=expected_label,
    )
    base_scenario = scenarios["base"]
    if candidate["bars_processed"] != window.bars_processed:
        raise ValueError(f"{expected_label} artifact bars_processed mismatch")
    if (
        _dec(candidate["initial_equity"], field_name=f"{expected_label} initial_equity")
        != base_scenario["initial_equity"]
    ):
        raise ValueError(f"{expected_label} artifact initial equity does not match frozen config")
    final_equity = _dec(candidate["final_equity"], field_name=f"{expected_label} final_equity")
    if final_equity != base_scenario["final_equity"]:
        raise ValueError(f"{expected_label} artifact final equity does not reconcile to evidence")
    if candidate["reconciliation_ok"] is not True:
        raise ValueError(f"{expected_label} artifact reconciliation_ok must be true")
    if (
        _dec(
            candidate["reconciliation_residual"],
            field_name=f"{expected_label} reconciliation_residual",
        )
        != _ZERO
    ):
        raise ValueError(f"{expected_label} artifact reconciliation residual must be zero")
    if trades != base_scenario["trades"]:
        raise ValueError(f"{expected_label} candidate trades contradict scenario evidence")
    if events != base_scenario["events"]:
        raise ValueError(f"{expected_label} candidate events contradict scenario evidence")
    base_curve = _canonical_curve_rows(
        candidate["mark_to_market_curve"], window=window, label=f"{expected_label} candidate"
    )
    if _curve_tokens(base_curve) != _curve_tokens(base_scenario["curve"]):
        raise ValueError(f"{expected_label} candidate curve contradicts scenario evidence")

    scenario_returns = _validate_scenario_summaries(
        statistics["scenario_summaries"],
        scenarios,
        artifact_label=expected_label,
    )
    _validate_cost_sensitivity(
        statistics["cost_sensitivity"],
        scenario_returns,
        artifact_label=expected_label,
    )
    _validate_trade_report(
        statistics["trade"],
        trades,
        artifact_label=expected_label,
    )
    _validate_portfolio_section(
        statistics["portfolio_bootstraps"],
        artifact_label=expected_label,
    )
    _validate_folds_section(
        statistics["folds"],
        trades,
        window=window,
        artifact_label=expected_label,
    )
    _validate_exposure_section(
        statistics["exposure"],
        base_scenario["exposure"],
        artifact_label=expected_label,
    )
    _validate_daily_curve(
        artifact["daily_equity_curve"],
        base_curve,
        artifact_label=expected_label,
        final_equity=final_equity,
    )
    daily_count = len(artifact["daily_equity_curve"]) - 1
    if statistics["daily_return_count"] != daily_count:
        raise ValueError(f"{expected_label} statistics daily_return_count mismatch")
    if statistics["portfolio_bootstraps"]["daily_return_count"] != daily_count:
        raise ValueError(f"{expected_label} portfolio daily_return_count mismatch")
    _close_float(
        statistics["max_drawdown"],
        _curve_drawdown(Decimal("1000"), base_curve),
        field_name=f"{expected_label} statistics max_drawdown",
    )
    risk_ok = all(scenario["risk_limits_ok"] for scenario in scenarios.values())
    if statistics["risk_limits_ok"] is not risk_ok:
        raise ValueError(f"{expected_label} statistics risk_limits_ok contradicts evidence")
    expected_base_return = float(
        base_scenario["final_equity"] / base_scenario["initial_equity"] - _ONE
    )
    _close_float(
        candidate["net_return"],
        expected_base_return,
        field_name=f"{expected_label} candidate net_return",
    )
    _validate_ledger_audit(
        artifact["ledger_audit"],
        scenarios,
        artifact_label=expected_label,
    )
    benchmark_returns = _validate_benchmarks(
        artifact["benchmarks"],
        scenarios=scenarios,
        window=window,
        artifact_label=expected_label,
        authoritative_candles=candle_list,
    )
    derived_gap = _derive_gap_stop_report(trades)
    _assert_gap_report_equal(
        artifact["gap_stop_report"],
        derived_gap,
        label=expected_label,
    )
    validated_regime = _validate_regime_analysis(
        artifact["regime_analysis"],
        trades,
        artifact_label=expected_label,
    )
    _validate_regime_against_candles(
        validated_regime,
        candle_list,
        trades,
        artifact_label=expected_label,
    )
    return ValidatedSourceArtifact(
        label=expected_label,
        window=window,
        decision="INCONCLUSIVE",
        canonical_config=canonical_dict_for_config(FROZEN_CONFIG),
        trades=trades,
        events=events,
        initial_equity=Decimal("1000"),
        final_equity=final_equity,
        net_pnl_sum=base_scenario["net_pnl_sum"],
        scenario_returns=scenario_returns,
        benchmark_returns=benchmark_returns,
        risk_limits_ok=risk_ok,
        ledger_ok=True,
        base_curve=base_curve,
        base_exposure=base_scenario["exposure"],
        gap_stop_report=derived_gap,
        regime_analysis=validated_regime,
    )
