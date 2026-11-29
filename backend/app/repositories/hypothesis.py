"""Bounded, append-only persistence for Stage 3J hypothesis research.

Frozen definitions and evidence rows are inserted once and never rewritten.
Lifecycle transitions are conditional updates that cannot silently overwrite a
concurrent status change. Repeated link/assessment submissions are idempotent
because their identifiers are derived from the exact evidence payload.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.hypothesis import (
    HypothesisAssessmentRecord,
    HypothesisEventRecord,
    HypothesisLinkRecord,
    HypothesisRecord,
    HypothesisVersionRecord,
)
from app.schemas.hypothesis import (
    HypothesisDefinition,
    HypothesisStatus,
    HypothesisVersion,
)
from app.services.hypothesis.identity import definition_payload, verify_definition_fingerprint
from app.services.provenance.canonical import canonical_digest

_MAX_LIST = 500


class HypothesisConflictError(ValueError):
    """A hypothesis, version, or evidence row already exists."""


class HypothesisNotFoundError(ValueError):
    """The requested hypothesis or version does not exist."""


class HypothesisIntegrityError(ValueError):
    """A stored definition and its fingerprint disagree."""


class HypothesisTransitionConflictError(ValueError):
    """The lifecycle status changed before the transition was recorded."""


def definition_from_version(
    version: HypothesisVersion | HypothesisVersionRecord,
) -> HypothesisDefinition:
    """Return only the frozen definition fields of a versioned definition.

    Both the in-memory schema from a mutation and the persisted ORM row are
    accepted because assessments must reconstruct the exact stored definition.
    """
    definition = (
        version.definition
        if isinstance(version, HypothesisVersionRecord)
        else definition_payload(version)
    )
    payload = {
        key: value
        for key, value in definition.items()
        if key in HypothesisDefinition.model_fields
    }
    return HypothesisDefinition.model_validate(payload)


def link_identifier(
    *,
    hypothesis_id: str,
    hypothesis_version: int,
    definition_fingerprint: str,
    payload: dict[str, Any],
) -> str:
    digest = canonical_digest(
        {
            "hypothesis_id": hypothesis_id,
            "hypothesis_version": hypothesis_version,
            "definition_fingerprint": definition_fingerprint,
            **payload,
        }
    )
    return f"hl_{digest[:32]}"


def assessment_identifier(
    *,
    hypothesis_id: str,
    hypothesis_version: int,
    criteria_fingerprint: str,
    input_fingerprint: str,
) -> str:
    digest = canonical_digest(
        {
            "hypothesis_id": hypothesis_id,
            "hypothesis_version": hypothesis_version,
            "criteria_fingerprint": criteria_fingerprint,
            "input_fingerprint": input_fingerprint,
        }
    )
    return f"ha_{digest[:32]}"


class HypothesisRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    @staticmethod
    def _limit(limit: int) -> int:
        return max(1, min(limit, _MAX_LIST))

    async def get(self, hypothesis_id: str) -> HypothesisRecord | None:
        record = await self.session.scalar(
            select(HypothesisRecord).where(
                HypothesisRecord.hypothesis_id == hypothesis_id
            )
        )
        return record if isinstance(record, HypothesisRecord) else None

    async def require(self, hypothesis_id: str) -> HypothesisRecord:
        record = await self.get(hypothesis_id)
        if record is None:
            raise HypothesisNotFoundError(f"hypothesis {hypothesis_id!r} not found")
        return record

    async def list_hypotheses(
        self, *, limit: int = 50, offset: int = 0
    ) -> tuple[list[HypothesisRecord], bool]:
        safe_offset = max(0, offset)
        safe_limit = self._limit(limit)
        result = await self.session.scalars(
            select(HypothesisRecord)
            .order_by(HypothesisRecord.created_at.desc(), HypothesisRecord.id.desc())
            .limit(safe_limit + 1)
            .offset(safe_offset)
        )
        rows = list(result)
        return rows[:safe_limit], len(rows) > safe_limit

    async def get_version(
        self, hypothesis_id: str, version: int
    ) -> HypothesisVersionRecord | None:
        record = await self.session.scalar(
            select(HypothesisVersionRecord).where(
                HypothesisVersionRecord.hypothesis_id == hypothesis_id,
                HypothesisVersionRecord.version == version,
            )
        )
        return record if isinstance(record, HypothesisVersionRecord) else None

    async def require_version(
        self, hypothesis_id: str, version: int
    ) -> HypothesisVersionRecord:
        record = await self.get_version(hypothesis_id, version)
        if record is None:
            raise HypothesisNotFoundError(
                f"hypothesis {hypothesis_id!r} version {version} not found"
            )
        if not verify_definition_fingerprint(
            HypothesisDefinition.model_validate(record.definition),
            record.definition_fingerprint,
        ):
            raise HypothesisIntegrityError(
                f"hypothesis {hypothesis_id!r} version {version} fingerprint mismatch"
            )
        return record

    async def create(self, version: HypothesisVersion) -> HypothesisRecord:
        """Create a new hypothesis and its first immutable version."""
        definition = definition_from_version(version)
        if not verify_definition_fingerprint(
            definition, version.definition_fingerprint
        ):
            raise HypothesisIntegrityError("definition does not match its fingerprint")
        if await self.get(version.hypothesis_id) is not None:
            raise HypothesisConflictError(
                f"hypothesis {version.hypothesis_id!r} already exists"
            )
        parent = HypothesisRecord(
            hypothesis_id=version.hypothesis_id,
            current_version=1,
            status="draft",
            research_family=definition.research_family,
            latest_fingerprint=version.definition_fingerprint,
        )
        child = HypothesisVersionRecord(
            hypothesis_id=version.hypothesis_id,
            version=1,
            definition=definition_payload(definition),
            definition_fingerprint=version.definition_fingerprint,
            previous_fingerprint=None,
            change_rationale=version.change_rationale,
        )
        try:
            async with self.session.begin_nested():
                self.session.add(parent)
                self.session.add(child)
        except IntegrityError as error:
            raise HypothesisConflictError(
                f"hypothesis {version.hypothesis_id!r} already exists"
            ) from error
        return parent

    async def create_revision(self, version: HypothesisVersion) -> HypothesisRecord:
        """Append a distinguishable version to an existing hypothesis."""
        parent = await self.require(version.hypothesis_id)
        if version.version != parent.current_version + 1:
            raise HypothesisConflictError(
                f"expected version {parent.current_version + 1}, got {version.version}"
            )
        if await self.get_version(version.hypothesis_id, version.version) is not None:
            raise HypothesisConflictError(f"version {version.version} already exists")
        definition = definition_from_version(version)
        if not verify_definition_fingerprint(
            definition, version.definition_fingerprint
        ):
            raise HypothesisIntegrityError("definition does not match its fingerprint")
        if version.previous_fingerprint != parent.latest_fingerprint:
            raise HypothesisIntegrityError("revision does not follow the latest version")

        result = await self.session.execute(
            update(HypothesisRecord)
            .where(
                HypothesisRecord.hypothesis_id == version.hypothesis_id,
                HypothesisRecord.current_version == parent.current_version,
            )
            .values(
                current_version=version.version,
                latest_fingerprint=version.definition_fingerprint,
                research_family=definition.research_family,
            )
        )
        if result.rowcount != 1:
            raise HypothesisConflictError("hypothesis version changed concurrently")
        child = HypothesisVersionRecord(
            hypothesis_id=version.hypothesis_id,
            version=version.version,
            definition=definition_payload(definition),
            definition_fingerprint=version.definition_fingerprint,
            previous_fingerprint=version.previous_fingerprint,
            change_rationale=version.change_rationale,
        )
        try:
            async with self.session.begin_nested():
                self.session.add(child)
        except IntegrityError as error:
            raise HypothesisConflictError("revision fingerprint already exists") from error
        parent.current_version = version.version
        parent.latest_fingerprint = version.definition_fingerprint
        parent.research_family = definition.research_family
        return parent

    async def list_versions(
        self, hypothesis_id: str, *, limit: int = 200
    ) -> list[HypothesisVersionRecord]:
        result = await self.session.scalars(
            select(HypothesisVersionRecord)
            .where(HypothesisVersionRecord.hypothesis_id == hypothesis_id)
            .order_by(HypothesisVersionRecord.version)
            .limit(self._limit(limit))
        )
        return list(result)

    async def create_link(self, record: HypothesisLinkRecord) -> HypothesisLinkRecord:
        """Insert an evidence link once; identical submissions return the original."""
        existing = await self.session.get(HypothesisLinkRecord, record.id)
        if existing is not None:
            return existing
        try:
            async with self.session.begin_nested():
                self.session.add(record)
        except IntegrityError as error:
            existing = await self.session.get(HypothesisLinkRecord, record.id)
            if existing is not None:
                return existing
            raise HypothesisConflictError("hypothesis link conflict") from error
        return record

    async def list_links(
        self, hypothesis_id: str, *, limit: int = _MAX_LIST
    ) -> list[HypothesisLinkRecord]:
        result = await self.session.scalars(
            select(HypothesisLinkRecord)
            .where(HypothesisLinkRecord.hypothesis_id == hypothesis_id)
            .order_by(HypothesisLinkRecord.created_at, HypothesisLinkRecord.id)
            .limit(self._limit(limit))
        )
        return list(result)

    async def create_assessment(
        self, record: HypothesisAssessmentRecord
    ) -> HypothesisAssessmentRecord:
        """Insert an immutable assessment; repeated identical input is idempotent."""
        existing = await self.session.get(HypothesisAssessmentRecord, record.id)
        if existing is not None:
            return existing
        try:
            async with self.session.begin_nested():
                self.session.add(record)
        except IntegrityError as error:
            existing = await self.session.get(HypothesisAssessmentRecord, record.id)
            if existing is not None:
                return existing
            raise HypothesisConflictError("hypothesis assessment conflict") from error
        return record

    async def list_assessments(
        self, hypothesis_id: str, *, limit: int = _MAX_LIST
    ) -> list[HypothesisAssessmentRecord]:
        result = await self.session.scalars(
            select(HypothesisAssessmentRecord)
            .where(HypothesisAssessmentRecord.hypothesis_id == hypothesis_id)
            .order_by(
                HypothesisAssessmentRecord.created_at.desc(),
                HypothesisAssessmentRecord.id.desc(),
            )
            .limit(self._limit(limit))
        )
        return list(result)

    async def transition(
        self,
        hypothesis_id: str,
        *,
        from_status: HypothesisStatus,
        to_status: HypothesisStatus,
        event: HypothesisEventRecord,
    ) -> HypothesisRecord:
        """Conditionally change lifecycle state and append the audit event."""
        result = await self.session.execute(
            update(HypothesisRecord)
            .where(
                HypothesisRecord.hypothesis_id == hypothesis_id,
                HypothesisRecord.status == from_status,
            )
            .values(status=to_status)
        )
        if result.rowcount != 1:
            raise HypothesisTransitionConflictError(
                f"hypothesis {hypothesis_id!r} is no longer {from_status!r}"
            )
        try:
            async with self.session.begin_nested():
                self.session.add(event)
        except IntegrityError as error:
            raise HypothesisConflictError("hypothesis event conflict") from error
        parent = await self.require(hypothesis_id)
        return parent

    async def list_events(
        self, hypothesis_id: str, *, limit: int = _MAX_LIST
    ) -> list[HypothesisEventRecord]:
        result = await self.session.scalars(
            select(HypothesisEventRecord)
            .where(HypothesisEventRecord.hypothesis_id == hypothesis_id)
            .order_by(HypothesisEventRecord.created_at, HypothesisEventRecord.id)
            .limit(self._limit(limit))
        )
        return list(result)

    async def count_family(self, research_family: str) -> int:
        count = await self.session.scalar(
            select(func.count())
            .select_from(HypothesisRecord)
            .where(HypothesisRecord.research_family == research_family)
        )
        return int(count or 0)
