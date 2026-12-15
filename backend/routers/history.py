"""The audit ledger: history list and detail, reviewer decision, counteroffer issue and applicant letter."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import desc, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from backend import ai
from backend.database import get_db
from backend.deps import client_key, input_error
from backend.models import AssessmentAudit, CounterOffer, DecisionLetter, ReviewDecision
from backend.ratelimit import rate_limit
from backend.reviews import classify_review_outcome
from backend.schemas import (
    AssessmentDetailResponse,
    AssessmentHistoryItem,
    AssessmentHistoryResponse,
    CounterofferIssueRequest,
    CounterofferRecord,
    DecisionLetterRecord,
    LetterRequest,
    ReviewCreateRequest,
    ReviewResponse,
)
from src.pricing import DEFAULT_PRICING_POLICY, price_applicant
from src.validation import DataValidationError

router = APIRouter()


def _live_only(query, include_demo: bool = False):
    """Leave guided-tour demo cases out of a ledger query (source='tour') unless asked."""
    return query if include_demo else query.where(AssessmentAudit.source == "live")


@router.get(
    "/history",
    response_model=AssessmentHistoryResponse,
    status_code=status.HTTP_200_OK,
    summary="List paginated historical assessments",
)
def get_history(
    limit: int = Query(default=20, ge=1, le=100, description="Number of items to return"),
    offset: int = Query(default=0, ge=0, description="Offset for pagination"),
    decision: Literal["APPROVE", "MANUAL_REVIEW", "REJECT"] | None = Query(default=None, description="Filter by decision"),
    risk_category: Literal["LOW", "MEDIUM", "HIGH"] | None = Query(default=None, description="Filter by risk category"),
    review_status: str | None = Query(
        default=None,
        pattern="^(pending|reviewed)$",
        description="pending: manual-review cases with no underwriter decision; reviewed: cases with one",
    ),
    ambiguous: bool | None = Query(default=None, description="true: only cases whose PD range crossed a policy threshold"),
    sort: str = Query(default="newest", pattern="^(newest|oldest)$", description="Order by recorded time"),
    q: str | None = Query(
        default=None,
        min_length=1,
        max_length=36,
        pattern="^[0-9a-fA-F-]+$",
        description="Case-ID search: assessment IDs starting with this text (case-insensitive)",
    ),
    include_demo: bool = Query(default=False, description="Also list guided-tour demo cases (source='tour')"),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Retrieve historical loan assessments from the audit ledger with optional filtering."""
    query = _live_only(select(AssessmentAudit).options(selectinload(AssessmentAudit.review)), include_demo)
    count_query = _live_only(select(func.count(AssessmentAudit.id)), include_demo)

    if review_status == "pending":
        pending = (AssessmentAudit.decision == "MANUAL_REVIEW") & ~AssessmentAudit.review.has()
        query = query.where(pending)
        count_query = count_query.where(pending)
    elif review_status == "reviewed":
        query = query.where(AssessmentAudit.review.has())
        count_query = count_query.where(AssessmentAudit.review.has())

    if ambiguous:
        flagged = AssessmentAudit.uncertainty["band_ambiguous"].as_boolean().is_(True)
        query = query.where(flagged)
        count_query = count_query.where(flagged)

    if decision:
        query = query.where(AssessmentAudit.decision == decision.upper())
        count_query = count_query.where(AssessmentAudit.decision == decision.upper())

    if q:
        prefix = AssessmentAudit.assessment_id.ilike(f"{q.lower()}%")
        query = query.where(prefix)
        count_query = count_query.where(prefix)

    if risk_category:
        query = query.where(AssessmentAudit.risk_category == risk_category.upper())
        count_query = count_query.where(AssessmentAudit.risk_category == risk_category.upper())

    total_count = db.scalar(count_query) or 0
    records = db.scalars(
        query.order_by(AssessmentAudit.created_at if sort == "oldest" else desc(AssessmentAudit.created_at))
        .offset(offset)
        .limit(limit)
    ).all()

    items = [
        AssessmentHistoryItem(
            assessment_id=rec.assessment_id,
            created_at=rec.created_at.isoformat() if rec.created_at else None,
            raw_probability=rec.raw_probability,
            calibrated_pd=rec.calibrated_pd,
            risk_category=rec.risk_category,
            decision=rec.decision,
            model_version=rec.model_version,
            policy_version=rec.policy_version,
            bundle_id=rec.bundle_id,
            ood_severity=(rec.ood_assessment or {}).get("severity"),
            ambiguous=bool((rec.uncertainty or {}).get("band_ambiguous")),
            review_final_decision=rec.review.final_decision if rec.review else None,
            review_outcome_type=rec.review.outcome_type if rec.review else None,
            source=rec.source or "live",
        )
        for rec in records
    ]

    return {
        "items": items,
        "total_count": total_count,
        "limit": limit,
        "offset": offset,
    }


@router.get(
    "/history/{assessment_id}",
    response_model=AssessmentDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Get full audit assessment details by ID",
)
def get_assessment_detail(
    assessment_id: str,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Retrieve complete audit record including applicant input data snapshot and TreeSHAP reason codes."""
    record = db.scalar(
        select(AssessmentAudit).where(AssessmentAudit.assessment_id == assessment_id)
    )
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Assessment audit record '{assessment_id}' not found.",
        )
    return record.to_dict()


@router.post(
    "/history/{assessment_id}/review",
    dependencies=[Depends(rate_limit("write"))],
    response_model=ReviewResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Record the underwriter's decision on an assessment",
)
def record_review(
    assessment_id: str,
    request: ReviewCreateRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Record one immutable reviewer decision beside the model assessment.

    The audit record itself is never modified. Each case accepts one review; a second
    attempt returns 409 so the first decision cannot be silently replaced.
    """
    try:
        record = db.scalar(select(AssessmentAudit).where(AssessmentAudit.assessment_id == assessment_id))
        if not record:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Assessment audit record '{assessment_id}' not found.")
        if record.review is not None:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A reviewer decision is already recorded for this case.")
        review = ReviewDecision(
            review_id=str(uuid.uuid4()),
            assessment_id=assessment_id,
            created_at=datetime.now(timezone.utc),
            reviewer=request.reviewer,
            model_decision=record.decision,
            final_decision=request.final_decision,
            outcome_type=classify_review_outcome(record.decision, request.final_decision),
            reason_category=request.reason_category,
            note=request.note,
        )
        db.add(review)
        db.commit()
        db.refresh(review)
        return review.to_dict()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A reviewer decision is already recorded for this case.") from exc


@router.post(
    "/history/{assessment_id}/counteroffer",
    dependencies=[Depends(rate_limit("write"))],
    response_model=CounterofferRecord,
    status_code=status.HTTP_201_CREATED,
    summary="Issue a counteroffer on a declined or referred case",
)
def issue_counteroffer(
    assessment_id: str,
    request: CounterofferIssueRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Record one immutable counteroffer beside the model assessment.

    The server re-prices the chosen amount and term with the served assumptions and records
    them only if they qualify: an APPROVE decision at the suggested rate, within the rate cap
    and the range of terms the model has seen, with positive expected profit, and no more
    than the requested amount. The assessment itself is never modified; a second offer on
    the same case returns 409.
    """
    try:
        record = db.scalar(select(AssessmentAudit).where(AssessmentAudit.assessment_id == assessment_id))
        if not record:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Assessment audit record '{assessment_id}' not found.")
        if record.decision == "APPROVE":
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="This case was approved as requested; no counteroffer is needed.")
        if record.counteroffer is not None:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A counteroffer is already recorded for this case.")
        policy = DEFAULT_PRICING_POLICY
        requested_amount = float(record.applicant_data.get("AMT_CREDIT") or 0)
        if request.amount > requested_amount + 0.01:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="A counteroffer cannot exceed the requested amount.")
        if request.months not in policy.tenures:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"The term must be one of {list(policy.tenures)} months.")
        priced = price_applicant(record.applicant_data, amount=request.amount, months=request.months, policy=policy)
        quote = priced["suggested"]
        qualifies = (
            quote is not None
            and priced["suggested_within_max_apr"]
            and quote["decision"] == "APPROVE"
            and quote["within_training_range"]
            and quote["expected_profit"] > 0
        )
        if not qualifies:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="These terms do not qualify: at the suggested rate they are not an approve within the rate cap and the model's range, with positive expected profit.",
            )
        offer = CounterOffer(
            offer_id=str(uuid.uuid4()),
            assessment_id=assessment_id,
            created_at=datetime.now(timezone.utc),
            issued_by=request.issued_by,
            note=request.note,
            model_decision=record.decision,
            requested_amount=requested_amount,
            offered_amount=quote["amount"],
            months=quote["months"],
            apr=quote["apr"],
            monthly_payment=quote["payment"],
            offered_pd=quote["pd"],
            offered_decision=quote["decision"],
            expected_profit=quote["expected_profit"],
            policy_version=record.policy_version,
            pricing_version=policy.pricing_version,
            pricing_assumptions=policy.to_dict(),
        )
        db.add(offer)
        db.commit()
        db.refresh(offer)
        return offer.to_dict()
    except (DataValidationError, ValueError) as exc:
        raise input_error("Counteroffer validation failed", exc) from exc
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A counteroffer is already recorded for this case.") from exc


@router.post(
    "/history/{assessment_id}/letter",
    dependencies=[Depends(rate_limit("write"))],
    response_model=DecisionLetterRecord,
    status_code=status.HTTP_201_CREATED,
    summary="Draft and record the applicant letter for a declined or counteroffered case",
)
def draft_decision_letter(
    assessment_id: str,
    request: Request,
    payload: LetterRequest | None = None,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Draft a letter from the recorded case only: its stated principal reasons and any issued counteroffer.

    The AI words the letter; the server inserts the official reason statements and every
    amount, and uses the template when the AI is unavailable or its draft fails validation.
    The assessment is never modified; each draft is recorded and the latest is shown.
    """
    record = db.scalar(select(AssessmentAudit).where(AssessmentAudit.assessment_id == assessment_id))
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Assessment audit record '{assessment_id}' not found.")
    try:
        facts = ai.letter_facts(record)
    except ai.LetterIneligible as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    drafted = ai.draft_letter(facts, client_key(request), use_ai=(payload or LetterRequest()).use_ai)
    meta = drafted.pop("meta")
    letter = DecisionLetter(
        assessment_id=assessment_id,
        created_at=datetime.now(timezone.utc),
        kind=facts.kind,
        generated_by=meta["generated_by"],
        model=meta["model"],
        prompt_version=meta["prompt_version"],
        fallback_reason=(meta["fallback_reason"] or None) and meta["fallback_reason"][:300],
        content=drafted,
    )
    db.add(letter)
    db.commit()
    db.refresh(letter)
    return letter.to_dict()
