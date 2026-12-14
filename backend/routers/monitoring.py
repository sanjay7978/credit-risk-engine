"""Drift of recent recorded assessments against the reference population."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import AssessmentAudit
from src.mlops.outcomes import compute_realized_drift
from src.monitoring import traffic_drift_report

MONITORING_REFERENCE_PATH = Path(__file__).resolve().parent.parent.parent / "models" / "monitoring_reference.json"

router = APIRouter()


@lru_cache(maxsize=1)
def _monitoring_reference() -> dict[str, Any]:
    """Reference profile built by scripts/build_monitoring_reference.py."""
    return json.loads(MONITORING_REFERENCE_PATH.read_text())


@router.get("/monitoring/summary", status_code=status.HTTP_200_OK, summary="Drift of recent recorded assessments against the reference population")
def get_monitoring_summary(
    window: int = Query(default=500, ge=10, le=5000, description="Number of most recent assessments to compare"),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Input and prediction PSI, decision mix and OOD flag rate for the most recent assessments,
    plus realized performance once enough loan outcomes have been recorded."""
    try:
        reference = _monitoring_reference()
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Monitoring reference not found. Run: PYTHONPATH=. python scripts/build_monitoring_reference.py",
        ) from exc

    rows = db.execute(
        select(
            AssessmentAudit.applicant_data,
            AssessmentAudit.calibrated_pd,
            AssessmentAudit.decision,
            AssessmentAudit.created_at,
            AssessmentAudit.ood_assessment,
            AssessmentAudit.uncertainty,
        )
        .where(AssessmentAudit.source == "live")
        .order_by(desc(AssessmentAudit.created_at))
        .limit(window)
    ).all()
    realized = compute_realized_drift(db)

    report = traffic_drift_report(
        reference,
        [row.applicant_data for row in rows],
        [float(row.calibrated_pd) for row in rows],
        [row.decision for row in rows],
    )
    checked = [row.ood_assessment for row in rows if row.ood_assessment]
    flagged = sum(1 for ood in checked if ood.get("is_ood"))
    report["ood"] = {
        "checked": len(checked),
        "flagged": flagged,
        "rate": round(flagged / len(checked), 4) if checked else None,
        "by_severity": {s: sum(1 for ood in checked if ood.get("severity") == s) for s in ("NORMAL", "MODERATE", "HIGH")},
    }
    ranged = [row.uncertainty for row in rows if row.uncertainty and row.uncertainty.get("status") == "ok"]
    ambiguous = sum(1 for u in ranged if u.get("band_ambiguous"))
    widths = sorted(u["range"]["width"] for u in ranged)
    report["uncertainty"] = {
        "assessed": len(ranged),
        "unavailable": sum(1 for row in rows if row.uncertainty and row.uncertainty.get("status") != "ok"),
        "ambiguous": ambiguous,
        "ambiguous_rate": round(ambiguous / len(ranged), 4) if ranged else None,
        "median_width": widths[len(widths) // 2] if widths else None,
        "p95_width": widths[min(len(widths) - 1, int(len(widths) * 0.95))] if widths else None,
        "by_decision": {
            d: {
                "assessed": sum(1 for row in rows if row.decision == d and row.uncertainty and row.uncertainty.get("status") == "ok"),
                "ambiguous": sum(1 for row in rows if row.decision == d and row.uncertainty and row.uncertainty.get("band_ambiguous")),
            }
            for d in ("APPROVE", "MANUAL_REVIEW", "REJECT")
        },
    }
    report["window"] = {
        "requested": window,
        "first_recorded_at": rows[-1].created_at.isoformat() if rows else None,
        "last_recorded_at": rows[0].created_at.isoformat() if rows else None,
    }
    report["reference"] = {
        "version": reference["version"],
        "generated_at": reference["generated_at"],
        "source": reference["source"],
        "bundle_id": reference["bundle_id"],
        "policy_version": reference["policy_version"],
    }
    report["realized_performance"] = realized
    return report
