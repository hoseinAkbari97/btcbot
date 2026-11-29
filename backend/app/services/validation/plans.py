"""Build immutable validation plans and their stable identities."""

from __future__ import annotations

from app.schemas.validation import ValidationPlan, ValidationPlanDefinition
from app.services.provenance.canonical import canonical_digest

from .partitions import validate_partition_order

#: Lifecycle and authorization state is not part of the frozen research design.
_PLAN_FINGERPRINT_EXCLUSIONS = (
    "created_at",
    "authorization_reference",
    "authorization_status",
)


def validation_plan_fingerprint(definition: ValidationPlanDefinition) -> str:
    """Fingerprint the frozen research definition, not its lifecycle state."""
    payload = definition.model_dump(mode="json")
    return canonical_digest(payload, exclude=_PLAN_FINGERPRINT_EXCLUSIONS)


def build_validation_plan(definition: ValidationPlanDefinition) -> ValidationPlan:
    """Return a deterministic, immutable plan with explicit partition checks."""
    issues = validate_partition_order(definition.partitions)
    if issues:
        raise ValueError("invalid validation partitions: " + "; ".join(issues))
    fingerprint = validation_plan_fingerprint(definition)
    return ValidationPlan.model_validate(
        {
            **definition.model_dump(),
            "plan_id": "vp_" + fingerprint[:32],
            "plan_fingerprint": fingerprint,
        }
    )
