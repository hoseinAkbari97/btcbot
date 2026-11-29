"""Deny-by-default authorization interface for validation partitions.

No production authorization provider is registered here. A reference is
accepted only when an injected provider returns an explicit, active record that
names the stage, gate and partition role. This module never creates a record.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal, Protocol

from app.schemas.validation import PartitionRole

AuthorizationState = Literal[
    "authorized", "unavailable", "not_authorized", "revoked", "invalid"
]


@dataclass(frozen=True)
class AuthorizationDecision:
    """Result of checking one partition role against recorded authorization."""

    allowed: bool
    state: AuthorizationState
    reference: str | None
    reason: str


@dataclass(frozen=True)
class AuthorizationRecord:
    """An externally supplied authorization record; never invented here."""

    reference: str
    stage: str
    gate: str
    status: str
    roles: tuple[str, ...]


class AuthorizationProvider(Protocol):
    """Read-only lookup of an existing governance record."""

    def find(self, reference: str) -> AuthorizationRecord | None:
        """Return a recorded authorization, or ``None`` when it is unknown."""
        ...


class UnavailableAuthorizationProvider:
    """Production default: no usable validation/OOS authorization exists."""

    def find(self, reference: str) -> AuthorizationRecord | None:
        return None


class AuthorizationGate:
    """Checks partition access without changing any authorization state."""

    def __init__(self, providers: Sequence[AuthorizationProvider] = ()) -> None:
        self.providers = tuple(providers) or (UnavailableAuthorizationProvider(),)

    def authorize(
        self, role: PartitionRole, reference: str | None = None
    ) -> AuthorizationDecision:
        if reference is None or not reference.strip():
            return AuthorizationDecision(
                allowed=False,
                state="unavailable",
                reference=None,
                reason="no authorization reference was supplied",
            )
        token = reference.strip()
        for provider in self.providers:
            record = provider.find(token)
            if record is None:
                continue
            if not record.stage.strip() or not record.gate.strip():
                return AuthorizationDecision(
                    allowed=False,
                    state="invalid",
                    reference=token,
                    reason="authorization record does not name a stage and gate",
                )
            if record.status != "active":
                return AuthorizationDecision(
                    allowed=False,
                    state="revoked",
                    reference=token,
                    reason="authorization record is not active",
                )
            if role not in record.roles:
                return AuthorizationDecision(
                    allowed=False,
                    state="not_authorized",
                    reference=token,
                    reason=f"authorization does not cover role {role}",
                )
            return AuthorizationDecision(
                allowed=True,
                state="authorized",
                reference=token,
                reason="explicit active authorization names this stage, gate and role",
            )
        return AuthorizationDecision(
            allowed=False,
            state="not_authorized",
            reference=token,
            reason="no recorded authorization matches this reference",
        )
