"""Stage 3O unit tests for deterministic decimal parameter transport.

These tests exercise canonicalization, equivalence, precision, and rejection
of invalid inputs using synthetic fixtures only. No candle data, backtest,
validation, or OOS action occurs.
"""

from __future__ import annotations

import pytest

from decimal import Decimal

from app.services.backtest.decimal_canonical import (
    CANONICAL_DECIMAL_RE,
    canonical_decimal_string,
)


@pytest.mark.parametrize(
    "valid_input",
    [
        "0",
        "0.0",
        "0.00",
        "0.02",
        "2",
        "2.0",
        "2.00",
        "0.01",
        "100",
        "100.123",
        "-0.02",
        "-2",
        "-100.123",
    ],
)
def test_canonical_accepts_valid_strings(valid_input: str) -> None:
    """Valid canonical decimal strings are accepted and returned unchanged."""
    result = canonical_decimal_string(valid_input)
    assert result == valid_input


@pytest.mark.parametrize(
    "invalid_input",
    [
        "02",       # leading zero in integer part
        "00.5",     # leading zeros
        "1e-2",     # exponent notation
        "inf",      # not a valid Decimal
        "nan",      # not a valid Decimal
        "+0.02",    # leading plus sign
        " 0.02",    # whitespace
        "0.02 ",    # trailing whitespace
        "",         # empty string
        "0.02a",    # trailing alpha
    ],
)
def test_canonical_rejects_invalid_strings(invalid_input: str) -> None:
    """Invalid decimal strings raise ValueError."""
    with pytest.raises(ValueError, match="invalid canonical decimal string"):
        canonical_decimal_string(invalid_input)


def test_non_string_rejected() -> None:
    """Non-string inputs raise ValueError."""
    for value in [0.02, 0.02, 2, True, None, {}]:
        with pytest.raises(ValueError, match="decimal parameter must be a canonical string"):
            canonical_decimal_string(value)


def test_non_finite_rejected() -> None:
    """Non-finite decimals raise ValueError."""
    with pytest.raises(ValueError):
        canonical_decimal_string("inf")  # regex should reject, but just in case