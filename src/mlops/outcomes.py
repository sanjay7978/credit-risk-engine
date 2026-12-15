"""Delayed loan repayment outcome tracking and realized model performance drift monitoring.

Implements explicit mapping chain:
  - 90+ DPD / Charge-off -> Y = 1 (Default)
  - Paid off / Settled   -> Y = 0 (Non-default)
  - Active < 90 DPD      -> Y = None (Censored / Pending)
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Optional

import numpy as np
from sklearn.metrics import brier_score_loss, roc_auc_score
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from backend.models import AssessmentAudit, LoanOutcome
from src.validation import DataValidationError

logger = logging.getLogger(__name__)

# Explicit performance status to default definition
PERFORMANCE_STATUS_MAP: dict[str, dict[str, Any]] = {
    "paid_off": {"default": 0, "censored": False},
    "settled": {"default": 0, "censored": False},
    "current": {"default": None, "censored": True},
    "dpd_30": {"default": None, "censored": True},
    "dpd_60": {"default": None, "censored": True},
    "dpd_90_plus": {"default": 1, "censored": False},
    "charge_off": {"default": 1, "censored": False},
}


def map_performance_to_default(performance_status: str, days_past_due: int = 0) -> Optional[int]:
    """Determine binary default outcome (Y in {0, 1}) or censored (None) based on repayment status."""
    # Rule 1: 90+ DPD is strictly default regardless of named label
    if days_past_due >= 90:
        return 1

    status_lower = performance_status.lower().strip()
    if status_lower not in PERFORMANCE_STATUS_MAP:
        raise DataValidationError(
            f"Unrecognized performance status '{performance_status}'. "
            f"Valid statuses: {list(PERFORMANCE_STATUS_MAP.keys())}"
        )

    return PERFORMANCE_STATUS_MAP[status_lower]["default"]


def record_loan_outcome(
    db: Session,
    assessment_id: str,
    maturity_months: int,
    performance_status: str,
    days_past_due: int = 0,
    loss_given_default: Optional[float] = None,
    metadata_info: Optional[dict[str, Any]] = None,
) -> LoanOutcome:
    """Record or update loan repayment outcome linked to an assessment audit record."""
    # Verify assessment exists
    audit_record = db.query(AssessmentAudit).filter_by(assessment_id=assessment_id).first()
    if not audit_record:
        raise DataValidationError(f"Assessment ID '{assessment_id}' not found in audit ledger.")

    realized_default = map_performance_to_default(performance_status, days_past_due)

    # Check for existing outcome
    existing = db.query(LoanOutcome).filter_by(assessment_id=assessment_id).first()
    now = datetime.now(timezone.utc)

    if existing:
        existing.maturity_months = maturity_months
        existing.performance_status = performance_status
        existing.days_past_due = days_past_due
        existing.realized_default = realized_default
        existing.loss_given_default = loss_given_default
        existing.recorded_at = now
        if metadata_info:
            existing.metadata_info = metadata_info
        db.commit()
        db.refresh(existing)
        logger.info(f"Updated outcome for assessment {assessment_id} (default={realized_default})")
        return existing

    new_outcome = LoanOutcome(
        assessment_id=assessment_id,
        recorded_at=now,
        maturity_months=maturity_months,
        performance_status=performance_status,
        days_past_due=days_past_due,
        realized_default=realized_default,
        loss_given_default=loss_given_default,
        metadata_info=metadata_info,
    )
    db.add(new_outcome)
    db.commit()
    db.refresh(new_outcome)
    logger.info(f"Recorded new outcome for assessment {assessment_id} (default={realized_default})")
    return new_outcome


def compute_realized_drift(
    db: Session,
    min_sample_size: int = 30,
    bundle_id: Optional[str] = None,
) -> dict[str, Any]:
    """Compute realized performance and calibration drift metrics on mature cohorts.

    Qualified alert policies:
      - CRITICAL: Brier > 0.120, Calibration Ratio < 0.70 or > 1.40, ROC-AUC < 0.650
      - WARNING:  Brier > 0.085, Calibration Ratio < 0.85 or > 1.20, ROC-AUC < 0.680
      - INFO:     Performance within nominal operating limits
    """
    query = (
        db.query(AssessmentAudit.calibrated_pd, LoanOutcome.realized_default, AssessmentAudit.bundle_id)
        .join(LoanOutcome, AssessmentAudit.assessment_id == LoanOutcome.assessment_id)
        .filter(LoanOutcome.realized_default.isnot(None), AssessmentAudit.source == "live")
    )

    if bundle_id:
        query = query.filter(AssessmentAudit.bundle_id == bundle_id)

    records = query.all()
    sample_size = len(records)

    if sample_size < min_sample_size:
        return {
            "status": "INSUFFICIENT_DATA",
            "message": f"Sample size ({sample_size}) is below minimum statistical threshold ({min_sample_size}).",
            "sample_size": sample_size,
            "min_required": min_sample_size,
            "alert_level": "INFO",
        }

    pds = np.array([r[0] for r in records], dtype=float)
    y_true = np.array([r[1] for r in records], dtype=int)

    obs_default_rate = float(np.mean(y_true))
    mean_predicted_pd = float(np.mean(pds))
    brier = float(brier_score_loss(y_true, pds))

    # ROC-AUC if both classes present
    unique_classes = np.unique(y_true)
    if len(unique_classes) > 1:
        roc_auc = float(roc_auc_score(y_true, pds))
    else:
        roc_auc = None

    # Calibration ratio: predicted / observed
    cal_ratio = (mean_predicted_pd / obs_default_rate) if obs_default_rate > 0 else 1.0

    # Determine alert level
    alerts: list[str] = []
    alert_level = "INFO"

    if brier > 0.120 or (cal_ratio < 0.70 or cal_ratio > 1.40) or (roc_auc is not None and roc_auc < 0.650):
        alert_level = "CRITICAL"
        if brier > 0.120:
            alerts.append(f"Realized Brier score {brier:.4f} exceeds critical limit 0.1200")
        if cal_ratio < 0.70 or cal_ratio > 1.40:
            alerts.append(f"Realized calibration ratio {cal_ratio:.3f} deviates from expected baseline 1.00")
        if roc_auc is not None and roc_auc < 0.650:
            alerts.append(f"Realized ROC-AUC {roc_auc:.4f} degraded below critical floor 0.6500")
    elif brier > 0.085 or (cal_ratio < 0.85 or cal_ratio > 1.20) or (roc_auc is not None and roc_auc < 0.680):
        alert_level = "WARNING"
        if brier > 0.085:
            alerts.append(f"Realized Brier score {brier:.4f} exceeds warning threshold 0.0850")
        if cal_ratio < 0.85 or cal_ratio > 1.20:
            alerts.append(f"Realized calibration ratio {cal_ratio:.3f} shows moderate drift")
        if roc_auc is not None and roc_auc < 0.680:
            alerts.append(f"Realized ROC-AUC {roc_auc:.4f} below warning threshold 0.6800")
    else:
        alerts.append("All realized performance and calibration drift metrics within nominal limits.")

    return {
        "status": "EVALUATED",
        "sample_size": sample_size,
        "observed_default_rate": round(obs_default_rate, 4),
        "mean_predicted_pd": round(mean_predicted_pd, 4),
        "realized_brier_score": round(brier, 4),
        "realized_roc_auc": round(roc_auc, 4) if roc_auc is not None else None,
        "calibration_ratio": round(cal_ratio, 4),
        "alert_level": alert_level,
        "alerts": alerts,
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
    }
