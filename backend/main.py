"""FastAPI application for the Explainable Credit Risk Decision Engine."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import desc, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import AssessmentAudit
from backend.schemas import (
    ApplicantRequest,
    AssessmentDetailResponse,
    AssessmentHistoryItem,
    AssessmentHistoryResponse,
    AssessmentResponse,
    BatchAssessmentRequest,
    BatchAssessmentResponse,
    CounterfactualRequest,
    CounterfactualResponse,
    SimulationRequest,
    SimulationResponse,
)
from src.counterfactual import find_counterfactual, simulate_scenario
from src.predict import assess_applicant
from src.validation import DataValidationError

app = FastAPI(
    title="Explainable Credit Risk & Loan Default Decision Engine",
    description="Enterprise API serving calibrated default probability, local TreeSHAP reason codes, policy decisions, audit persistence, What-If simulation, and counterfactual decision intelligence.",
    version="1.2.0",
)

# Enable CORS for local web development
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "*",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

PRESETS_PATH = Path(__file__).parent / "presets.json"


@app.get("/health", status_code=status.HTTP_200_OK)
def health_check() -> dict[str, str]:
    """Liveness health check endpoint."""
    return {"status": "ok"}


@app.get("/presets", status_code=status.HTTP_200_OK)
def get_presets() -> dict[str, Any]:
    """Return authentic applicant presets from the Home Credit dataset for demonstration."""
    if PRESETS_PATH.exists():
        return json.loads(PRESETS_PATH.read_text())
    return {}


@app.post(
    "/assess",
    response_model=AssessmentResponse,
    status_code=status.HTTP_200_OK,
    summary="Assess loan applicant risk with audit persistence",
)
def assess(
    applicant: ApplicantRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Execute end-to-end credit risk assessment for a single applicant and persist audit log.

    Flow:
    1. Input validation (handled by Pydantic schema).
    2. ML assessment (XGBoost -> Platt Calibration -> TreeSHAP reason codes -> Decision policy).
    3. Audit persistence into PostgreSQL (UUID primary identifier).
       If database persistence fails, an HTTP 503 is returned to prevent untracked credit decisions.
    4. Return full assessment payload including unique assessment_id.
    """
    try:
        applicant_dict = applicant.to_applicant_dict()
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Validation failed for applicant data: {exc}",
        ) from exc

    # Step 2: ML Inference & Decision Policy
    try:
        result = assess_applicant(applicant_dict)
    except (DataValidationError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Validation failed for applicant data: {exc}",
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"An error occurred during risk assessment: {exc}",
        ) from exc

    # Step 3: Immutable Audit Persistence
    assessment_id = str(uuid.uuid4())
    try:
        policy_version = (
            result.get("policy", {}).get("policy_version", "illustrative_policy_v1")
            if isinstance(result.get("policy"), dict)
            else "illustrative_policy_v1"
        )
        audit_record = AssessmentAudit(
            assessment_id=assessment_id,
            created_at=datetime.now(timezone.utc),
            applicant_data=applicant_dict,
            raw_probability=float(result["raw_probability"]),
            calibrated_pd=float(result["pd"]),
            risk_category=str(result["risk_category"]),
            decision=str(result["decision"]),
            reason_codes=result.get("reason_codes", []),
            model_version=str(result.get("model_version", "xgboost_calibrated_v1")),
            calibration_version=str(result.get("calibration_version", "platt_scaling_validation_v1")),
            feature_pipeline_version=str(result.get("feature_pipeline_version", "phase1_features_v1")),
            policy_version=str(policy_version),
        )
        db.add(audit_record)
        db.commit()
    except Exception as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Database audit persistence failed. The assessment could not be committed to audit logs: {exc}",
        ) from exc

    # Step 4: Return response with assessment_id
    result["assessment_id"] = assessment_id
    return result


@app.get(
    "/history",
    response_model=AssessmentHistoryResponse,
    status_code=status.HTTP_200_OK,
    summary="List paginated historical assessments",
)
def get_history(
    limit: int = Query(default=20, ge=1, le=100, description="Number of items to return"),
    offset: int = Query(default=0, ge=0, description="Offset for pagination"),
    decision: str | None = Query(default=None, description="Filter by decision (APPROVE, MANUAL_REVIEW, REJECT)"),
    risk_category: str | None = Query(default=None, description="Filter by risk category (LOW, MEDIUM, HIGH)"),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Retrieve historical loan assessments from the audit ledger with optional filtering."""
    try:
        query = select(AssessmentAudit)
        count_query = select(func.count(AssessmentAudit.id))

        if decision:
            query = query.where(AssessmentAudit.decision == decision.upper())
            count_query = count_query.where(AssessmentAudit.decision == decision.upper())

        if risk_category:
            query = query.where(AssessmentAudit.risk_category == risk_category.upper())
            count_query = count_query.where(AssessmentAudit.risk_category == risk_category.upper())

        total_count = db.scalar(count_query) or 0
        records = db.scalars(
            query.order_by(desc(AssessmentAudit.created_at)).offset(offset).limit(limit)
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
            )
            for rec in records
        ]

        return {
            "items": items,
            "total_count": total_count,
            "limit": limit,
            "offset": offset,
        }
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Database error while querying history: {exc}",
        ) from exc


@app.get(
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
    try:
        record = db.scalar(
            select(AssessmentAudit).where(AssessmentAudit.assessment_id == assessment_id)
        )
        if not record:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Assessment audit record '{assessment_id}' not found.",
            )
        return record.to_dict()
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Database error while fetching assessment detail: {exc}",
        ) from exc


@app.post(
    "/assess/batch",
    response_model=BatchAssessmentResponse,
    status_code=status.HTTP_200_OK,
    summary="Batch assessment for up to 100 applicants",
)
def assess_batch(
    batch_request: BatchAssessmentRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Perform batch risk assessments, persisting each record to the audit ledger."""
    assessments: list[dict[str, Any]] = []
    total_requested = len(batch_request.applicants)
    decision_counts = {"APPROVE": 0, "MANUAL_REVIEW": 0, "REJECT": 0}
    risk_counts = {"LOW": 0, "MEDIUM": 0, "HIGH": 0}
    pd_sum = 0.0

    for applicant in batch_request.applicants:
        applicant_dict = applicant.to_applicant_dict()
        result = assess_applicant(applicant_dict)

        assessment_id = str(uuid.uuid4())
        policy_version = (
            result.get("policy", {}).get("policy_version", "illustrative_policy_v1")
            if isinstance(result.get("policy"), dict)
            else "illustrative_policy_v1"
        )
        audit_record = AssessmentAudit(
            assessment_id=assessment_id,
            created_at=datetime.now(timezone.utc),
            applicant_data=applicant_dict,
            raw_probability=float(result["raw_probability"]),
            calibrated_pd=float(result["pd"]),
            risk_category=str(result["risk_category"]),
            decision=str(result["decision"]),
            reason_codes=result.get("reason_codes", []),
            model_version=str(result.get("model_version", "xgboost_calibrated_v1")),
            calibration_version=str(result.get("calibration_version", "platt_scaling_validation_v1")),
            feature_pipeline_version=str(result.get("feature_pipeline_version", "phase1_features_v1")),
            policy_version=str(policy_version),
        )
        db.add(audit_record)
        result["assessment_id"] = assessment_id
        assessments.append(result)

        dec = str(result["decision"])
        if dec in decision_counts:
            decision_counts[dec] += 1
        rc = str(result["risk_category"])
        if rc in risk_counts:
            risk_counts[rc] += 1
        pd_sum += float(result["pd"])

    try:
        db.commit()
    except Exception as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Failed to persist batch assessments to database: {exc}",
        ) from exc

    mean_pd = round(pd_sum / total_requested, 4) if total_requested > 0 else 0.0

    return {
        "total_requested": total_requested,
        "total_successful": len(assessments),
        "total_failed": 0,
        "assessments": assessments,
        "summary": {
            "decision_distribution": decision_counts,
            "risk_distribution": risk_counts,
            "mean_calibrated_pd": mean_pd,
        },
    }


@app.post(
    "/assess/simulate",
    response_model=SimulationResponse,
    status_code=status.HTTP_200_OK,
    summary="Simulate What-If scenario by modifying applicant variables",
)
def simulate(request: SimulationRequest) -> dict[str, Any]:
    """Simulate loan risk prediction under hypothetical applicant modifications.

    Evaluates the scenario through the exact production pipeline (validation ->
    build_features -> ColumnTransformer -> XGBoost -> Platt calibration -> DecisionPolicy).
    Does NOT write to the audit database (exploratory scenario).
    """
    try:
        applicant_dict = request.applicant.to_applicant_dict()
        modifications_dict = request.modifications.model_dump(exclude_none=True)
        return simulate_scenario(applicant_dict, modifications_dict)
    except (DataValidationError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Simulation validation failed: {exc}",
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"An error occurred during what-if simulation: {exc}",
        ) from exc


@app.post(
    "/assess/counterfactual",
    response_model=CounterfactualResponse,
    status_code=status.HTTP_200_OK,
    summary="Discover minimal-change counterfactual scenario toward a target decision tier",
)
def counterfactual(request: CounterfactualRequest) -> dict[str, Any]:
    """Search for minimal, actionable, model-based scenario changes to achieve target decision.

    Deterministic search over actionable variables (credit, income, annuity, employment).
    Does NOT write to the audit database. Includes mandatory non-causal disclaimer.
    """
    try:
        applicant_dict = request.applicant.to_applicant_dict()
        return find_counterfactual(
            applicant_dict,
            target_decision=request.target_decision,
        )
    except (DataValidationError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Counterfactual validation failed: {exc}",
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"An error occurred during counterfactual search: {exc}",
        ) from exc


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.main:app", host="0.0.0.0", port=8000, reload=True)

