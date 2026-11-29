"""Minimal Stage 3J hypothesis research API.

All writes are append-only or conditional lifecycle updates. Verification and
execution facts are derived from existing services; no request may declare a
run verified, grant OOS access, or turn a hypothesis status into a profitability
claim.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db_session
from app.repositories.hypothesis import (
    HypothesisConflictError,
    HypothesisIntegrityError,
    HypothesisNotFoundError,
    HypothesisTransitionConflictError,
)
from app.schemas.hypothesis_api import (
    HypothesisActionResponse,
    HypothesisAssessmentCreateRequest,
    HypothesisCreateRequest,
    HypothesisDetailResponse,
    HypothesisLinkCreateRequest,
    HypothesisListResponse,
    HypothesisRevisionRequest,
    HypothesisTransitionRequest,
)
from app.services.hypothesis.service import HypothesisService, HypothesisServiceError

router = APIRouter(prefix="/api/v1/hypotheses", tags=["hypotheses"])


def _service(session: AsyncSession = Depends(get_db_session)) -> HypothesisService:
    return HypothesisService(session)


def _error(exc: Exception) -> HTTPException:
    if isinstance(exc, HypothesisNotFoundError):
        return HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, HypothesisConflictError | HypothesisTransitionConflictError):
        return HTTPException(status_code=409, detail=str(exc))
    return HTTPException(status_code=422, detail=str(exc))


@router.post("", response_model=HypothesisActionResponse, status_code=201)
async def create_hypothesis(
    request: HypothesisCreateRequest,
    service: HypothesisService = Depends(_service),
) -> HypothesisActionResponse:
    try:
        record = await service.create(request)
    except (HypothesisIntegrityError, HypothesisServiceError, ValueError) as error:
        raise _error(error) from error
    return HypothesisActionResponse(
        hypothesis_id=record.hypothesis_id,
        state="created",
        artifact_id=record.hypothesis_id,
        note="draft hypothesis registered; status is not a profitability claim",
    )


@router.get("", response_model=HypothesisListResponse)
async def list_hypotheses(
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    service: HypothesisService = Depends(_service),
) -> HypothesisListResponse:
    return HypothesisListResponse.model_validate(
        await service.list(limit=limit, offset=offset)
    )


@router.get("/{hypothesis_id}", response_model=HypothesisDetailResponse)
async def get_hypothesis(
    hypothesis_id: str,
    service: HypothesisService = Depends(_service),
) -> HypothesisDetailResponse:
    try:
        return HypothesisDetailResponse.model_validate(
            await service.detail(hypothesis_id)
        )
    except HypothesisNotFoundError as error:
        raise _error(error) from error


@router.post(
    "/{hypothesis_id}/versions",
    response_model=HypothesisActionResponse,
    status_code=201,
)
async def revise_hypothesis(
    hypothesis_id: str,
    request: HypothesisRevisionRequest,
    service: HypothesisService = Depends(_service),
) -> HypothesisActionResponse:
    try:
        _, version = await service.revise(hypothesis_id, request)
    except (
        HypothesisNotFoundError,
        HypothesisConflictError,
        HypothesisIntegrityError,
        HypothesisServiceError,
        ValueError,
    ) as error:
        raise _error(error) from error
    return HypothesisActionResponse(
        hypothesis_id=hypothesis_id,
        state="revised",
        artifact_id=str(version),
        note="new immutable version appended",
    )


@router.post(
    "/{hypothesis_id}/links", response_model=HypothesisActionResponse, status_code=201
)
async def link_hypothesis_evidence(
    hypothesis_id: str,
    request: HypothesisLinkCreateRequest,
    service: HypothesisService = Depends(_service),
) -> HypothesisActionResponse:
    try:
        link = await service.link(hypothesis_id, request)
    except (
        HypothesisNotFoundError,
        HypothesisConflictError,
        HypothesisIntegrityError,
        HypothesisServiceError,
        ValueError,
    ) as error:
        raise _error(error) from error
    return HypothesisActionResponse(
        hypothesis_id=hypothesis_id,
        state="linked",
        artifact_id=link.id,
        note=(
            "verification and execution status were derived from existing records; "
            "client-supplied status labels were ignored"
        ),
    )


@router.post(
    "/{hypothesis_id}/assessments",
    response_model=HypothesisActionResponse,
    status_code=201,
)
async def assess_hypothesis(
    hypothesis_id: str,
    request: HypothesisAssessmentCreateRequest,
    service: HypothesisService = Depends(_service),
) -> HypothesisActionResponse:
    try:
        assessment = await service.assess(hypothesis_id, request)
    except (
        HypothesisNotFoundError,
        HypothesisConflictError,
        HypothesisIntegrityError,
        HypothesisServiceError,
        ValueError,
    ) as error:
        raise _error(error) from error
    return HypothesisActionResponse(
        hypothesis_id=hypothesis_id,
        state="assessed",
        artifact_id=assessment.id,
        note="transparent criterion outcomes stored; no composite score computed",
    )


@router.post("/{hypothesis_id}/transitions", response_model=HypothesisActionResponse)
async def transition_hypothesis(
    hypothesis_id: str,
    request: HypothesisTransitionRequest,
    service: HypothesisService = Depends(_service),
) -> HypothesisActionResponse:
    try:
        record = await service.transition(hypothesis_id, request)
    except (
        HypothesisNotFoundError,
        HypothesisTransitionConflictError,
        HypothesisServiceError,
        ValueError,
    ) as error:
        raise _error(error) from error
    return HypothesisActionResponse(
        hypothesis_id=record.hypothesis_id,
        state="transitioned",
        artifact_id=request.to_status,
        note="lifecycle event appended; status is not a profitability certificate",
    )
