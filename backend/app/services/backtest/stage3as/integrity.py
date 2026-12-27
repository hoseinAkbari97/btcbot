"""Stage 3AW artifact canonicalization, period, and event reconciliation.

This module owns the trust-boundary primitives used when an evaluation artifact
is accepted from outside the generating process.  It is intentionally free of
reporting and statistics: artifacts must pass these checks before any count or
gate is derived.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal, InvalidOperation
from functools import lru_cache
from typing import Any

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
    if period.get("label") != expected_label:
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
_COST_ORDER = ("optimistic", "base", "conservative")
_SCENARIO_EVIDENCE_KEYS = frozenset(
    {
        "schema_version",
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
_SCENARIO_EVIDENCE_SCHEMA = "stage3ay-scenario-evidence-v1"


def _q(value: Decimal) -> Decimal:
    return value.quantize(_PRICE_QUANTUM, rounding=ROUND_HALF_UP)


def _floor_to_step(value: Decimal, step: Decimal = _QUANTITY_STEP) -> Decimal:
    return (value / step).to_integral_value(rounding=ROUND_DOWN) * step


def _dec(value: object, *, field_name: str) -> Decimal:
    return Decimal(canonical_decimal_string(value, field_name=field_name))


def _close_float(observed: object, expected: float, *, field_name: str) -> None:
    if type(observed) is bool or not isinstance(observed, int | float):
        raise ValueError(f"{field_name} must be a numeric value")
    if abs(float(observed) - expected) > _FLOAT_TOLERANCE:
        raise ValueError(f"{field_name} does not match canonical derived evidence")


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
            implied_mark = position_value / Decimal(active_trade["quantity"])
            if implied_mark <= _ZERO or not implied_mark.is_finite():
                raise ValueError(f"{label} curve row {bar} implied mark is invalid")
            if abs(_q(Decimal(active_trade["quantity"]) * implied_mark) - position_value) > (
                _PRICE_QUANTUM
            ):
                raise ValueError(f"{label} curve row {bar} MTM conversion inconsistent")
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
) -> dict[str, Any]:
    label = f"{artifact_label} scenario {name}"
    if type(raw_result) is not dict or set(raw_result) != _SCENARIO_RESULT_KEYS:
        raise ValueError(f"{label} evidence schema mismatch")
    if raw_result["cost_scenario"] != name:
        raise ValueError(f"{label} cost_scenario mismatch")
    if raw_result["bars_processed"] != window.bars_processed:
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


def _validate_scenario_evidence(
    raw_evidence: object,
    *,
    window: PeriodWindow,
    artifact_label: str,
) -> dict[str, dict[str, Any]]:
    if type(raw_evidence) is not dict or set(raw_evidence) != _SCENARIO_EVIDENCE_KEYS:
        raise ValueError(f"{artifact_label} scenario_evidence schema mismatch")
    if raw_evidence["schema_version"] != _SCENARIO_EVIDENCE_SCHEMA:
        raise ValueError(f"{artifact_label} scenario_evidence schema_version mismatch")
    raw_scenarios = raw_evidence["scenarios"]
    if type(raw_scenarios) is not dict or set(raw_scenarios) != set(_COST_ORDER):
        raise ValueError(f"{artifact_label} scenario_evidence scenario keys mismatch")
    return {
        name: _validate_scenario_result(
            raw_scenarios[name],
            name=name,
            window=window,
            artifact_label=artifact_label,
        )
        for name in _COST_ORDER
    }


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
    if not {
        "net_returns",
        "optimistic_ge_base",
        "base_ge_conservative",
        "monotonic_non_increasing",
    } <= set(raw_sensitivity):
        raise ValueError(f"{artifact_label} cost_sensitivity is incomplete")
    net_returns = raw_sensitivity["net_returns"]
    if type(net_returns) is not dict or set(net_returns) != set(_COST_ORDER):
        raise ValueError(f"{artifact_label} cost_sensitivity net_returns keys mismatch")
    returns_obj = raw_sensitivity.get("returns")
    for name in _COST_ORDER:
        _close_float(
            net_returns[name],
            scenario_returns[name],
            field_name=f"{artifact_label} cost_sensitivity net_returns.{name}",
        )
        if returns_obj is not None:
            if type(returns_obj) is not dict or set(returns_obj) != set(_COST_ORDER):
                raise ValueError(f"{artifact_label} cost_sensitivity returns keys mismatch")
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
    base = raw_audit.get("base")
    by_scenario = raw_audit.get("by_scenario")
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


def _assert_summary_row_equal(observed: object, expected: dict[str, Any], *, label: str) -> None:
    if type(observed) is not dict or set(observed) != set(expected):
        raise ValueError(f"{label} summary row schema mismatch")
    for key, expected_value in expected.items():
        observed_value = observed[key]
        if key in {"gross_pnl_before_costs", "net_pnl", "total_cost"}:
            if _dec(observed_value, field_name=f"{label}.{key}") != Decimal(str(expected_value)):
                raise ValueError(f"{label}.{key} mismatch")
        elif isinstance(expected_value, float):
            _close_float(observed_value, expected_value, field_name=f"{label}.{key}")
        elif observed_value != expected_value:
            raise ValueError(f"{label}.{key} mismatch")


def _validate_regime_analysis(
    raw_regime: object,
    trades: list[dict[str, Any]],
    *,
    artifact_label: str,
) -> None:
    if type(raw_regime) is not dict:
        raise ValueError(f"{artifact_label} regime_analysis must be an object")
    if "by_calendar_half_year" not in raw_regime:
        raise ValueError(f"{artifact_label} regime_analysis missing by_calendar_half_year")
    expected_half = _derive_half_year_report(trades)
    observed_half = raw_regime["by_calendar_half_year"]
    if type(observed_half) is not dict or set(observed_half) != set(expected_half):
        raise ValueError(f"{artifact_label} regime half-year keys mismatch")
    for key, row in expected_half.items():
        _assert_summary_row_equal(
            observed_half[key],
            row,
            label=f"{artifact_label} regime half-year {key}",
        )
    total_count = len(trades)
    total_gross = sum((Decimal(t["gross_pnl"]) for t in trades), _ZERO)
    total_net = sum((Decimal(t["net_pnl"]) for t in trades), _ZERO)
    total_cost = sum((Decimal(t["total_cost"]) for t in trades), _ZERO)
    for section in (
        "by_trend_context",
        "by_volatility_context",
        "by_combined_context",
    ):
        groups = raw_regime.get(section)
        if type(groups) is not dict:
            raise ValueError(f"{artifact_label} regime_analysis missing {section}")
        row_count = 0
        row_gross = _ZERO
        row_net = _ZERO
        row_cost = _ZERO
        for group_name, row in groups.items():
            if type(row) is not dict:
                raise ValueError(
                    f"{artifact_label} regime {section}.{group_name} must be an object"
                )
            expected_row = _summary_row([])
            if set(row) != set(expected_row):
                raise ValueError(f"{artifact_label} regime {section}.{group_name} schema mismatch")
            count = row["trade_count"]
            if type(count) is not int or count <= 0:
                raise ValueError(f"{artifact_label} regime {section}.{group_name} count invalid")
            row_count += count
            gross = Decimal(
                canonical_decimal_string(row["gross_pnl_before_costs"], field_name="regime gross")
            )
            net = Decimal(canonical_decimal_string(row["net_pnl"], field_name="regime net"))
            cost = Decimal(canonical_decimal_string(row["total_cost"], field_name="regime cost"))
            row_gross += gross
            row_net += net
            row_cost += cost
            if net != gross - cost:
                raise ValueError(
                    f"{artifact_label} regime {section}.{group_name} net/gross/cost mismatch"
                )
            if row["win_rate"] is not None and (
                type(row["win_rate"]) is bool
                or not isinstance(row["win_rate"], int | float)
                or not 0.0 <= float(row["win_rate"]) <= 1.0
            ):
                raise ValueError(f"{artifact_label} regime win_rate invalid")
        if (
            row_count != total_count
            or row_gross != total_gross
            or row_net != total_net
            or row_cost != total_cost
        ):
            raise ValueError(f"{artifact_label} regime {section} contradicts trade totals")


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
        "period",
        "config",
        "cost_scenario",
        "cost_scenarios_bp_per_side",
        "candidate",
        "scenario_evidence",
        "statistics",
        "ledger_audit",
        "decision",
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
    output_dict: dict[str, Any] = output
    missing = _REQUIRED_ARTIFACT_KEYS - set(output_dict)
    if missing:
        raise ValueError(f"{expected_label} artifact is missing required fields: {sorted(missing)}")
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
    declared_hash = output_dict["config_hash"]
    if type(declared_hash) is not str or not declared_hash:
        raise FrozenConfigurationError(
            f"{expected_label} artifact config_hash must be a non-empty string"
        )
    validate_artifact_cost_table(output_dict["cost_scenarios_bp_per_side"])
    if output_dict["decision"] not in {"PASS", "FAIL", "INCONCLUSIVE"}:
        raise ValueError("invalid input artifact decision")
    if type(output_dict["config"]) is not dict:
        raise FrozenConfigurationError("artifact embedded config must be an object")
    validate_artifact_config(
        output_dict["config"],
        declared_config_hash=declared_hash,
    )
    if type(output_dict["candidate"]) is not dict:
        raise ValueError(f"{expected_label} artifact is missing candidate data")
    if type(output_dict["statistics"]) is not dict:
        raise ValueError(f"{expected_label} artifact is missing statistics")
    if type(output_dict["ledger_audit"]) is not dict:
        raise ValueError(f"{expected_label} artifact is missing ledger audit")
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
) -> ValidatedSourceArtifact:
    """Apply the complete Stage 3AY artifact trust-boundary pipeline.

    Order is fixed: frozen configuration/provenance identity -> artifact schema
    and period boundary -> canonical trade/event parsing -> duplicate/conflict
    rejection -> lifecycle reconciliation -> full economic/accounting/risk
    validation under all frozen cost scenarios -> canonical report/benchmark/
    curve/scenario evidence verification -> derived counts and returns.  No
    gate or report value is consumed from caller claims without independently
    matching canonical evidence.
    """

    validate_config(FROZEN_CONFIG)
    artifact, _embedded_config = _validate_artifact_provenance(
        output, expected_label=expected_label
    )
    period_schema = extract_period_metadata(artifact, expected_label=expected_label)
    if artifact["decision"] != "INCONCLUSIVE":
        raise ValueError(
            f"{expected_label} source-period artifact decision must be INCONCLUSIVE "
            "because single-period G2 sample context is incomplete"
        )
    candidate = artifact["candidate"]
    raw_trades = candidate.get("trades")
    raw_events = candidate.get("events")
    if raw_trades is None or not isinstance(raw_trades, list):
        raise ValueError(f"{expected_label} artifact trades must be a list")
    if raw_events is None or not isinstance(raw_events, list):
        raise ValueError(f"{expected_label} artifact events must be a list")
    if type(candidate.get("trade_count")) is not int:
        raise ValueError(f"{expected_label} artifact trade_count does not match actual trades")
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
    reported_trade_stats = statistics.get("trade")
    if type(reported_trade_stats) is not dict:
        raise ValueError(f"{expected_label} artifact is missing trade statistics")
    if reported_trade_stats.get("trade_count") != len(trades):
        raise ValueError(
            f"{expected_label} artifact statistics trade_count does not match actual trades"
        )

    # Validate the base candidate through the same complete economic pipeline
    # represented by its integrity-bound scenario evidence.
    scenarios = _validate_scenario_evidence(
        artifact["scenario_evidence"],
        window=window,
        artifact_label=expected_label,
    )
    base_scenario = scenarios["base"]
    if candidate.get("bars_processed") != window.bars_processed:
        raise ValueError(f"{expected_label} artifact bars_processed mismatch")
    if (
        _dec(candidate.get("initial_equity"), field_name=f"{expected_label} initial_equity")
        != base_scenario["initial_equity"]
    ):
        raise ValueError(f"{expected_label} artifact initial equity does not match frozen config")
    final_equity = _dec(candidate.get("final_equity"), field_name=f"{expected_label} final_equity")
    if final_equity != base_scenario["final_equity"]:
        raise ValueError(f"{expected_label} artifact final equity does not reconcile to evidence")
    if candidate.get("reconciliation_ok") is not True:
        raise ValueError(f"{expected_label} artifact reconciliation_ok must be true")
    if (
        _dec(
            candidate.get("reconciliation_residual"),
            field_name=f"{expected_label} reconciliation_residual",
        )
        != _ZERO
    ):
        raise ValueError(f"{expected_label} artifact reconciliation residual must be zero")
    if trades != base_scenario["trades"]:
        raise ValueError(f"{expected_label} candidate trades contradict scenario evidence")
    if events != base_scenario["events"]:
        raise ValueError(f"{expected_label} candidate events contradict scenario evidence")
    raw_base_curve = candidate.get("mark_to_market_curve")
    base_curve = _canonical_curve_rows(
        raw_base_curve, window=window, label=f"{expected_label} candidate"
    )
    if _curve_tokens(base_curve) != _curve_tokens(base_scenario["curve"]):
        raise ValueError(f"{expected_label} candidate curve contradicts scenario evidence")

    scenario_returns = _validate_scenario_summaries(
        statistics.get("scenario_summaries"),
        scenarios,
        artifact_label=expected_label,
    )
    _validate_cost_sensitivity(
        statistics.get("cost_sensitivity"),
        scenario_returns,
        artifact_label=expected_label,
    )
    risk_ok = all(scenario["risk_limits_ok"] for scenario in scenarios.values())
    if statistics.get("risk_limits_ok") is not risk_ok:
        raise ValueError(f"{expected_label} statistics risk_limits_ok contradicts evidence")
    expected_base_return = float(
        base_scenario["final_equity"] / base_scenario["initial_equity"] - _ONE
    )
    _close_float(
        candidate.get("net_return"),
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
    )
    derived_gap = _derive_gap_stop_report(trades)
    _assert_gap_report_equal(
        artifact["gap_stop_report"],
        derived_gap,
        label=expected_label,
    )
    _validate_regime_analysis(
        artifact["regime_analysis"],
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
        regime_analysis=artifact["regime_analysis"],
    )
