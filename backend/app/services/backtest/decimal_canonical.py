"""Canonical decimal-string transport for strategy parameters.

Strategy parameters that represent ``Decimal`` values must be transported as
canonical decimal strings so that precision is preserved exactly and the
frozen experiment configuration / fingerprint is deterministic across JSON
transports.

Canonical grammar (Stage 3M / Stage 3O):
    ``^-?(0|[1-9][0-9]*)(\\.[0-9]+)?$``

- Optional leading minus sign.
- Integer part is either ``0`` or a non-zero digit followed by any digits
  (no leading zeros).
- Optional fractional part: a decimal point followed by one or more digits.
- No exponent notation, ``NaN``, ``Infinity``, ``+``, whitespace, booleans,
  ints, or floats.
- Trailing zeros are preserved (they are part of the frozen definition).

Equivalent textual inputs that differ only in ways the grammar forbids (exponent
notation, leading zeros, whitespace, sign) are rejected rather than silently
rewritten, so that the owner-approved text is what gets frozen.
"""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Any

__all__ = ["canonical_decimal_string", "CANONICAL_DECIMAL_RE"]

CANONICAL_DECIMAL_RE = re.compile(r"^-?(0|[1-9][0-9]*)(\.[0-9]+)?$")


def canonical_decimal_string(value: Any) -> str:
    """Validate and return a canonical decimal string.

    Raises ``ValueError`` for any value that is not a ``str`` matching the
    canonical grammar, or that represents a non-finite decimal.
    """
    if not isinstance(value, str):
        raise ValueError(
            f"decimal parameter must be a canonical string, got {type(value).__name__}"
        )
    if not CANONICAL_DECIMAL_RE.match(value):
        raise ValueError(f"invalid canonical decimal string: {value!r}")
    try:
        parsed = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError(f"invalid decimal: {value!r}") from exc
    if not parsed.is_finite():
        raise ValueError(f"non-finite decimal: {value!r}")
    return value