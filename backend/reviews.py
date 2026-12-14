"""Underwriter review decisions: classification and queue statistics.

A review records the human decision on a case. It never modifies the model's audit record:
the policy recommendation and the final decision are stored side by side, so overrides
can be measured.

Outcome types (credit-risk convention):
  RESOLVED            a MANUAL_REVIEW case decided by the underwriter
  CONFIRMED           an automatic APPROVE / REJECT upheld by the reviewer
  LOW_SIDE_OVERRIDE   approved although the policy said REJECT
  HIGH_SIDE_OVERRIDE  declined although the policy said APPROVE
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.models import AssessmentAudit, ReviewDecision

FINAL_DECISIONS = ("APPROVE", "REJECT")

REVIEW_REASON_CATEGORIES: dict[str, str] = {
    "INCOME_VERIFIED": "Income or employment verified",
    "AFFORDABILITY": "Affordability concern",
    "ADDITIONAL_INFORMATION": "Additional information supplied",
    "CREDIT_HISTORY": "Credit history checked outside the model",
    "DATA_QUALITY": "Application data looked wrong or unusual",
    "POLICY_EXCEPTION": "Policy exception approved",
    "OTHER": "Other (explained in the note)",
}


def classify_review_outcome(model_decision: str, final_decision: str) -> str:
    """Name what the reviewer did relative to the policy recommendation."""
    if model_decision == "MANUAL_REVIEW":
        return "RESOLVED"
    if model_decision == final_decision:
        return "CONFIRMED"
    if model_decision == "REJECT" and final_decision == "APPROVE":
        return "LOW_SIDE_OVERRIDE"
    if model_decision == "APPROVE" and final_decision == "REJECT":
        return "HIGH_SIDE_OVERRIDE"
    raise ValueError(f"Cannot classify review of {model_decision!r} as {final_decision!r}")


def _live_reviews(query):
    """Restrict a ReviewDecision query to reviews of live (not guided-tour) cases."""
    return query.join(AssessmentAudit, AssessmentAudit.assessment_id == ReviewDecision.assessment_id).where(AssessmentAudit.source == "live")


def review_summary(db: Session) -> dict[str, Any]:
    """Queue size, resolutions and override rate across the whole ledger."""
    decision_counts = dict(
        db.execute(
            select(AssessmentAudit.decision, func.count()).where(AssessmentAudit.source == "live").group_by(AssessmentAudit.decision)
        ).all()
    )
    outcome_counts = dict(
        db.execute(_live_reviews(select(ReviewDecision.outcome_type, func.count())).group_by(ReviewDecision.outcome_type)).all()
    )
    resolved = dict(
        db.execute(
            _live_reviews(select(ReviewDecision.final_decision, func.count()))
            .where(ReviewDecision.outcome_type == "RESOLVED")
            .group_by(ReviewDecision.final_decision)
        ).all()
    )
    categories = dict(
        db.execute(_live_reviews(select(ReviewDecision.reason_category, func.count())).group_by(ReviewDecision.reason_category)).all()
    )

    manual_total = int(decision_counts.get("MANUAL_REVIEW", 0))
    resolved_total = int(outcome_counts.get("RESOLVED", 0))
    low = int(outcome_counts.get("LOW_SIDE_OVERRIDE", 0))
    high = int(outcome_counts.get("HIGH_SIDE_OVERRIDE", 0))
    automatic = int(decision_counts.get("APPROVE", 0)) + int(decision_counts.get("REJECT", 0))

    return {
        "pending": manual_total - resolved_total,
        "manual_review_total": manual_total,
        "reviewed_total": int(sum(outcome_counts.values())),
        "resolved": {"APPROVE": int(resolved.get("APPROVE", 0)), "REJECT": int(resolved.get("REJECT", 0))},
        "confirmed": int(outcome_counts.get("CONFIRMED", 0)),
        "overrides": {"low_side": low, "high_side": high},
        "automatic_decisions_total": automatic,
        # Share of automatic (APPROVE / REJECT) policy decisions that a reviewer reversed.
        "override_rate": round((low + high) / automatic, 4) if automatic else None,
        "reason_categories": {key: int(categories.get(key, 0)) for key in REVIEW_REASON_CATEGORIES},
    }
