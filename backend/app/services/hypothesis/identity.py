"""Deterministic identity for immutable research hypothesis definitions."""

from __future__ import annotations

from collections.abc import Sequence

from app.schemas.hypothesis import Criterion, HypothesisDefinition, HypothesisVersion
from app.services.provenance.canonical import canonical_digest

#: Creation time is lifecycle metadata; identical research designs get one ID.
_DEFINITION_EXCLUSIONS = ("created_at",)


def definition_payload(definition: HypothesisDefinition) -> dict[str, object]:
    """Return the JSON-safe frozen design payload used for identity."""
    return definition.model_dump(mode="json")


def hypothesis_fingerprint(definition: HypothesisDefinition) -> str:
    """Fingerprint the testable design, excluding mutable lifecycle metadata."""
    return canonical_digest(
        definition_payload(definition), exclude=_DEFINITION_EXCLUSIONS
    )


def hypothesis_id_from_fingerprint(fingerprint: str) -> str:
    return f"hy_{fingerprint[:32]}"


def criteria_fingerprint(criteria: Sequence[Criterion]) -> str:
    """Fingerprint the exact criterion set used by an assessment."""
    return canonical_digest([item.model_dump(mode="python") for item in criteria])


def verify_definition_fingerprint(
    definition: HypothesisDefinition, fingerprint: str
) -> bool:
    return hypothesis_fingerprint(definition) == fingerprint


def build_initial_version(
    definition: HypothesisDefinition,
    *,
    change_rationale: str = "initial hypothesis registration",
) -> HypothesisVersion:
    """Derive the first immutable version and its stable hypothesis ID."""
    fingerprint = hypothesis_fingerprint(definition)
    return HypothesisVersion.model_validate(
        {
            **definition.model_dump(mode="python"),
            "hypothesis_id": hypothesis_id_from_fingerprint(fingerprint),
            "version": 1,
            "definition_fingerprint": fingerprint,
            "previous_fingerprint": None,
            "change_rationale": change_rationale,
        }
    )


def build_revision(
    definition: HypothesisDefinition,
    *,
    hypothesis_id: str,
    version: int,
    previous_fingerprint: str,
    change_rationale: str,
) -> HypothesisVersion:
    """Derive a distinguishable immutable revision of an existing hypothesis."""
    fingerprint = hypothesis_fingerprint(definition)
    return HypothesisVersion.model_validate(
        {
            **definition.model_dump(mode="python"),
            "hypothesis_id": hypothesis_id,
            "version": version,
            "definition_fingerprint": fingerprint,
            "previous_fingerprint": previous_fingerprint,
            "change_rationale": change_rationale,
        }
    )
