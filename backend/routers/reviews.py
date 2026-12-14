"""Review queue summary and the most recent reviewer decisions."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import AssessmentAudit, ReviewDecision
from backend.reviews import review_summary
from backend.schemas import RecentReviewItem, ReviewSummaryResponse

router = APIRouter()


@router.get("/reviews/summary", response_model=ReviewSummaryResponse, summary="Review queue size, resolutions and override rate")
def get_review_summary(db: Session = Depends(get_db)) -> dict[str, Any]:
    return review_summary(db)


@router.get("/reviews", response_model=list[RecentReviewItem], summary="Most recent reviewer decisions")
def list_recent_reviews(
    limit: int = Query(default=10, ge=1, le=100),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = db.execute(
        select(ReviewDecision, AssessmentAudit.calibrated_pd, AssessmentAudit.policy_version)
        .join(AssessmentAudit, AssessmentAudit.assessment_id == ReviewDecision.assessment_id)
        .where(AssessmentAudit.source == "live")
        .order_by(desc(ReviewDecision.created_at))
        .limit(limit)
    ).all()
    return [{**review.to_dict(), "calibrated_pd": pd, "policy_version": policy} for review, pd, policy in rows]
