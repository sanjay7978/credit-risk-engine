"""Assess, batch, what-if simulation and counterfactual search."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Query, status
from sqlalchemy.orm import Session

from backend.database import SessionLocal, get_db
from backend.deps import input_error, logger, server_error
from backend.logging_config import request_id_var as _request_id_var
from backend.models import AssessmentAudit
from backend.ratelimit import rate_limit
from backend.schemas import (
    ApplicantRequest,
    AssessmentResponse,
    BatchAssessmentRequest,
    BatchAssessmentResponse,
    CounterfactualRequest,
    CounterfactualResponse,
    SimulationRequest,
    SimulationResponse,
)
from backend.shadow import record_shadow
from src.counterfactual import find_counterfactual, simulate_scenario
from src.mlops.config import DEFAULT_ENV_CONFIG
from src.predict import assess_applicant
from src.validation import DataValidationError

# Advisory OOD check on every recorded assessment (ENABLE_OOD_SAFEGUARD, default on).
OOD_ENABLED = DEFAULT_ENV_CONFIG.enable_ood_safeguard

# Advisory PD range and band-ambiguity flag on every recorded assessment (ENABLE_UNCERTAINTY, default on).
UNCERTAINTY_ENABLED = DEFAULT_ENV_CONFIG.enable_uncertainty

router = APIRouter()


def _build_audit_record(assessment_id: str, applicant_dict: dict[str, Any], result: dict[str, Any], source: str = "live") -> AssessmentAudit:
    """Map one assess_applicant() result onto an immutable audit row."""
    policy_version = (
        result.get("policy", {}).get("policy_version", "illustrative_policy_v2")
        if isinstance(result.get("policy"), dict)
        else "illustrative_policy_v2"
    )
    return AssessmentAudit(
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
        bundle_id=result.get("bundle_id"),
        bundle_hash=result.get("bundle_hash"),
        ood_assessment=result.get("ood_assessment"),
        uncertainty=result.get("uncertainty"),
        principal_reasons=result.get("principal_reasons"),
        policy_rules=result.get("policy_rules", []),
        source=source,
    )


def _shadow_score_in_background(assessment_id: str, applicant_dict: dict[str, Any]) -> None:
    """Score the challenger after the response is sent, on its own DB session. Never raises."""
    try:
        with SessionLocal() as session:
            record_shadow(session, assessment_id, applicant_dict)
    except Exception:
        logger.warning("Background shadow scoring failed for %s.", assessment_id, exc_info=True)


def _batch_failure_message(index: int, exc: Exception) -> str:
    """A client-safe reason one batch applicant failed: our own validation text, else a generic sentence.
    The real exception is logged server-side with the request ID."""
    if isinstance(exc, DataValidationError):
        return str(exc)
    logger.error("Batch applicant %d could not be assessed (request ID: %s)", index, _request_id_var.get(), exc_info=exc)
    return f"The applicant data could not be scored (request ID: {_request_id_var.get()})."


@router.post(
    "/assess",
    dependencies=[Depends(rate_limit("write"))],
    response_model=AssessmentResponse,
    status_code=status.HTTP_200_OK,
    summary="Assess loan applicant risk with audit persistence",
)
def assess(
    applicant: ApplicantRequest,
    background_tasks: BackgroundTasks,
    source: Literal["live", "tour"] = Query(default="live", description="'tour' marks the guided-tour demo case, kept out of ledger aggregates"),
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
        raise input_error("Validation failed for applicant data", exc) from exc

    # Step 2: ML Inference & Decision Policy
    try:
        result = assess_applicant(applicant_dict, enable_ood=OOD_ENABLED, enable_uncertainty=UNCERTAINTY_ENABLED)
    except (DataValidationError, ValueError) as exc:
        raise input_error("Validation failed for applicant data", exc) from exc
    except Exception as exc:
        raise server_error(status.HTTP_500_INTERNAL_SERVER_ERROR, "An error occurred during risk assessment.", exc) from exc

    # Step 3: Immutable Audit Persistence
    assessment_id = str(uuid.uuid4())
    try:
        audit_record = _build_audit_record(assessment_id, applicant_dict, result, source)
        db.add(audit_record)
        db.commit()
    except Exception as exc:
        db.rollback()
        raise server_error(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Database audit persistence failed. The assessment could not be committed to audit logs.",
            exc,
        ) from exc

    # Step 4: Shadow-score the challenger beside the committed record after the response is sent
    # (never affects the decision, and does not add its latency to this request)
    background_tasks.add_task(_shadow_score_in_background, assessment_id, applicant_dict)

    # Step 5: Return response with assessment_id
    result["assessment_id"] = assessment_id
    return result


@router.post(
    "/assess/batch",
    dependencies=[Depends(rate_limit("write"))],
    response_model=BatchAssessmentResponse,
    status_code=status.HTTP_200_OK,
    summary="Batch assessment (up to BATCH_MAX_APPLICANTS applicants, default 25)",
)
def assess_batch(
    batch_request: BatchAssessmentRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Perform batch risk assessments, persisting each successful record to the audit ledger.

    An applicant that cannot be assessed does not fail the batch: it is reported in `failures`
    (its index and a safe message) and counted in `total_failed`, and only the successful
    assessments are committed.
    """
    assessments: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []
    total_requested = len(batch_request.applicants)
    decision_counts = {"APPROVE": 0, "MANUAL_REVIEW": 0, "REJECT": 0}
    risk_counts = {"LOW": 0, "MEDIUM": 0, "HIGH": 0}
    pd_sum = 0.0
    recorded: list[tuple[str, dict[str, Any]]] = []

    for index, applicant in enumerate(batch_request.applicants):
        try:
            applicant_dict = applicant.to_applicant_dict()
            result = assess_applicant(applicant_dict, enable_ood=OOD_ENABLED, enable_uncertainty=UNCERTAINTY_ENABLED)
            assessment_id = str(uuid.uuid4())
            audit_record = _build_audit_record(assessment_id, applicant_dict, result)
        except Exception as exc:
            failures.append({"index": index, "message": _batch_failure_message(index, exc)})
            continue

        db.add(audit_record)
        result["assessment_id"] = assessment_id
        assessments.append(result)
        recorded.append((assessment_id, applicant_dict))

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
        raise server_error(status.HTTP_503_SERVICE_UNAVAILABLE, "Failed to persist batch assessments to database.", exc) from exc

    # Shadow-score the challenger beside each committed record, after the response (never affects the decisions).
    for assessment_id, applicant_dict in recorded:
        background_tasks.add_task(_shadow_score_in_background, assessment_id, applicant_dict)

    mean_pd = round(pd_sum / len(assessments), 4) if assessments else 0.0

    return {
        "total_requested": total_requested,
        "total_successful": len(assessments),
        "total_failed": len(failures),
        "failures": failures,
        "assessments": assessments,
        "summary": {
            "decision_distribution": decision_counts,
            "risk_distribution": risk_counts,
            "mean_calibrated_pd": mean_pd,
        },
    }


@router.post(
    "/assess/simulate",
    dependencies=[Depends(rate_limit("light"))],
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
        raise input_error("Simulation validation failed", exc) from exc
    except Exception as exc:
        raise server_error(status.HTTP_500_INTERNAL_SERVER_ERROR, "An error occurred during what-if simulation.", exc) from exc


@router.post(
    "/assess/counterfactual",
    dependencies=[Depends(rate_limit("heavy"))],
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
        raise input_error("Counterfactual validation failed", exc) from exc
    except Exception as exc:
        raise server_error(status.HTTP_500_INTERNAL_SERVER_ERROR, "An error occurred during counterfactual search.", exc) from exc
