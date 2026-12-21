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
from decimal import Decimal, InvalidOperation
from typing import Any

from app.services.backtest.stage3aq import (
    PREREGISTRATION_SHA256,
    STRATEGY_ID,
    STRATEGY_VERSION,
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
    if type(value) is Decimal:
        decimal = value
    elif type(value) is int:
        decimal = Decimal(value)
    elif type(value) is str:
        text = value.strip()
        if not text or _DECIMAL_RE.fullmatch(text) is None:
            raise ValueError(f"{field_name} is not a valid exact decimal string")
        try:
            decimal = Decimal(text)
        except InvalidOperation as exc:
            raise ValueError(f"{field_name} is not a valid exact decimal string") from exc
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
            item[field] = canonical
        normalized[name] = item
    return normalized


def validate_artifact_config(
    raw_config: object,
    *,
    declared_config_hash: object = None,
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
            canonical = canonical_decimal_string(value, field_name=f"artifact config {name}")
            expected_canonical = canonical_decimal_string(
                expected, field_name=f"frozen config {name}"
            )
            if canonical != expected_canonical:
                raise FrozenConfigurationError(
                    f"artifact embedded config {name} does not match frozen configuration"
                )
            # The validated value is numerically exact; reconstruct the frozen
            # Decimal representation only after equality has been established.
            reconstructed[name] = expected
        elif name == "block_sensitivity_days":
            if type(value) not in (list, tuple) or any(type(day) is not int for day in value):
                raise FrozenConfigurationError(
                    "artifact embedded block_sensitivity_days must be an integer list"
                )
            if tuple(value) != expected:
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
        if type(item) is not dict or set(item) != {"start", "end_exclusive", "authorized"}:
            raise FrozenConfigurationError(f"artifact embedded split {name} schema mismatch")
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
    if declared_config_hash is not None:
        if type(declared_config_hash) is not str or declared_config_hash != observed_hash:
            raise FrozenConfigurationError("input artifact config hash mismatch")
    return observed_hash


def validate_artifact_cost_table(raw: object) -> None:
    validate_config(FROZEN_CONFIG)
    normalized = _validate_embedded_cost_table(
        raw, field_name="artifact cost_scenarios_bp_per_side"
    )
    if normalized != FROZEN_COST_SCENARIOS:
        raise FrozenConfigurationError("artifact cost table does not match frozen cost scenarios")


@dataclass(frozen=True)
class ValidatedSourceArtifact:
    label: str
    window: PeriodWindow
    canonical_config: dict[str, Any]
    trades: list[dict[str, Any]]
    events: list[dict[str, Any]]
    initial_equity: Decimal
    final_equity: Decimal
    net_pnl_sum: Decimal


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
    validate_artifact_cost_table(output_dict["cost_scenarios_bp_per_side"])
    if output_dict["decision"] not in {"PASS", "FAIL", "INCONCLUSIVE"}:
        raise ValueError("invalid input artifact decision")
    if type(output_dict["config"]) is not dict:
        raise FrozenConfigurationError("artifact embedded config must be an object")
    validate_artifact_config(
        output_dict["config"],
        declared_config_hash=output_dict["config_hash"],
    )
    if type(output_dict["candidate"]) is not dict:
        raise ValueError(f"{expected_label} artifact is missing candidate data")
    if type(output_dict["statistics"]) is not dict:
        raise ValueError(f"{expected_label} artifact is missing statistics")
    if type(output_dict["ledger_audit"]) is not dict:
        raise ValueError(f"{expected_label} artifact is missing ledger audit")
    return output_dict, output_dict["config"]


def validate_source_artifact(
    output: object,
    *,
    expected_label: str,
) -> ValidatedSourceArtifact:
    """Apply the complete Stage 3AW artifact trust-boundary pipeline.

    Order is fixed: frozen configuration identity -> artifact schema and
    provenance -> canonical trade/event parsing -> duplicate/conflict rejection
    -> frozen split membership -> execution event reconciliation -> derived
    count and equity reconciliation.  No count or gate may be derived from
    unvalidated artifact fields.
    """

    validate_config(FROZEN_CONFIG)
    artifact, _embedded_config = _validate_artifact_provenance(
        output, expected_label=expected_label
    )
    # Schema/provenance phase: extract serialized period metadata only.
    period_schema = extract_period_metadata(artifact, expected_label=expected_label)
    candidate = artifact["candidate"]
    raw_trades = candidate.get("trades")
    raw_events = candidate.get("events")
    if raw_trades is None or not isinstance(raw_trades, list):
        raise ValueError(f"{expected_label} artifact trades must be a list")
    if raw_events is None or not isinstance(raw_events, list):
        raise ValueError(f"{expected_label} artifact events must be a list")
    if type(candidate.get("trade_count")) is not int:
        raise ValueError(f"{expected_label} artifact trade_count does not match actual trades")
    # Canonicalize and reject duplicate/conflicting records before membership.
    trades = canonicalize_trades(raw_trades, label=expected_label)
    events = canonicalize_events(
        raw_events, label=expected_label, bars=period_schema.bars_processed
    )
    # Derive frozen period membership from the canonical entry timestamps.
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
    try:
        initial = Decimal(
            canonical_decimal_string(
                candidate["initial_equity"],
                field_name=f"{expected_label} initial_equity",
            )
        )
        final = Decimal(
            canonical_decimal_string(
                candidate["final_equity"],
                field_name=f"{expected_label} final_equity",
            )
        )
    except KeyError as exc:
        raise ValueError(f"{expected_label} artifact has invalid equity data") from exc
    if initial != Decimal("1000"):
        raise ValueError(f"{expected_label} artifact initial equity does not match frozen config")
    net_sum = sum((Decimal(row["net_pnl"]) for row in trades), Decimal("0"))
    if initial + net_sum != final:
        raise ValueError(f"{expected_label} artifact final equity does not reconcile to trades")
    return ValidatedSourceArtifact(
        label=expected_label,
        window=window,
        canonical_config=canonical_dict_for_config(FROZEN_CONFIG),
        trades=trades,
        events=events,
        initial_equity=initial,
        final_equity=final,
        net_pnl_sum=net_sum,
    )
