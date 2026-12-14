"""FastAPI application for the Explainable Credit Risk Decision Engine."""

from __future__ import annotations

import json
import logging
import os
import re
import secrets
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException, Query, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import desc, func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from backend import ai
from backend.logging_config import configure_logging, request_id_var as _request_id_var
from backend.database import SessionLocal, check_database_health, get_db
from backend.models import AssessmentAudit, CounterOffer, DecisionLetter, GuideAnswer, LoanOutcome, ModelLifecycleEvent, ModelRegistry, ReviewDecision
from backend.ratelimit import client_ip, rate_limit
from backend.reviews import classify_review_outcome, review_summary
from backend.shadow import record_shadow, shadow_summary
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
    CounterofferIssueRequest,
    CounterofferRecord,
    CounterofferSearchRequest,
    CounterofferSearchResponse,
    RiskMapResponse,
    DecisionLetterRecord,
    FillFormRequest,
    FillFormResponse,
    GuideRequest,
    GuideResponse,
    LetterRequest,
    LoanOutcomeCreateRequest,
    PolicyResponse,
    PriceRequest,
    PriceResponse,
    PricingPolicyResponse,
    PromoteCandidateRequest,
    RecentReviewItem,
    ReviewCreateRequest,
    ReviewResponse,
    ReviewSummaryResponse,
    RollbackCandidateRequest,
    SimulationRequest,
    SimulationResponse,
)
from src.mlops.bundle import ModelBundle, ModelIntegrityError
from src.mlops.config import DEFAULT_ENV_CONFIG
from src.mlops.registry import (
    InvalidStateTransitionError,
    ModelNotFoundError,
    ModelRegistryManager,
    ensure_serving_bundle_registered,
    load_gate_results,
    resolve_active_champion_bundle,
)
from src.decision import DEFAULT_POLICY
from src.counterfactual import find_counterfactual, simulate_scenario
from src.counteroffer import find_counteroffers
from src.risk_map import build_risk_map
from src.pricing import DEFAULT_PRICING_POLICY, PricingPolicy, price_applicant
from src.mlops.outcomes import compute_realized_drift
from src.monitoring import traffic_drift_report
from src.predict import assess_applicant
from src.validation import DataValidationError

configure_logging()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """On startup, make sure the registry knows the bundle that serves. A down database or a
    registry error is logged and startup continues."""
    try:
        ensure_serving_bundle_registered()
    except Exception:  # ensure_... never raises; this is belt and braces for startup
        logger.warning("Serving-bundle registration failed at startup.", exc_info=True)
    yield


app = FastAPI(
    lifespan=lifespan,
    title="Explainable Credit Risk & Loan Default Decision Engine",
    description="Enterprise API serving calibrated default probability, local TreeSHAP reason codes, policy decisions, audit persistence, What-If simulation, and counterfactual decision intelligence.",
    version="1.2.0",
)

LOCAL_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]


def cors_origins(value: str | None) -> list[str]:
    """Allowed browser origins: CORS_ORIGINS (comma-separated) in a deployment, else local dev.

    Bare hosts get https://. A bare Render service name (no dot, as render.yaml's `host`
    property supplies it, e.g. `credit-risk-web-23vi`) is its public `<name>.onrender.com`.
    """
    if not value or not value.strip():
        return LOCAL_ORIGINS
    origins = []
    for item in value.split(","):
        item = item.strip().rstrip("/")
        if item:
            if "://" not in item:
                item = f"https://{item if '.' in item else item + '.onrender.com'}"
            origins.append(item)
    return origins


logger = logging.getLogger("credit_risk.api")  # never log applicant data
access_logger = logging.getLogger("credit_risk.access")

_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


@app.middleware("http")
async def request_id_middleware(request: Request, call_next):
    """Tag every request with an ID (echoed in X-Request-ID) and turn unhandled errors into a clean 500.

    Registered before CORSMiddleware so it sits inside it: the 500 below still gets CORS headers.
    """
    incoming = request.headers.get("x-request-id", "")
    request_id = incoming if _REQUEST_ID_RE.match(incoming) else uuid.uuid4().hex
    request.state.request_id = request_id
    token = _request_id_var.set(request_id)
    started = time.perf_counter()
    try:
        try:
            response = await call_next(request)
        except Exception:
            logger.exception("Unhandled error on %s %s (request ID: %s)", request.method, request.url.path, request_id)
            response = JSONResponse(status_code=500, content={"detail": "Internal server error.", "request_id": request_id})
        access_logger.info(
            "%s %s -> %s",
            request.method,
            request.url.path,
            response.status_code,
            extra={
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "duration_ms": round((time.perf_counter() - started) * 1000, 1),
            },
        )
    finally:
        _request_id_var.reset(token)
    response.headers["X-Request-ID"] = request_id
    return response


@app.exception_handler(RequestValidationError)
async def request_validation_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """FastAPI's 422, minus each error's echoed `input` (a NaN/Infinity there can't be serialized)."""
    errors = [{"loc": list(e["loc"]), "msg": e["msg"], "type": e["type"]} for e in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": errors})


def _server_error(status_code: int, message: str, exc: BaseException) -> HTTPException:
    """Log the real exception server-side; the client gets the sentence and the request ID only."""
    request_id = _request_id_var.get()
    logger.error("%s (request ID: %s)", message, request_id, exc_info=exc)
    return HTTPException(status_code=status_code, detail=f"{message} (request ID: {request_id})")


def _input_error(prefix: str, exc: Exception) -> HTTPException:
    """422 for bad applicant data: our own DataValidationError text is user-facing, anything else is not."""
    if isinstance(exc, DataValidationError):
        return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"{prefix}: {exc}")
    return _server_error(status.HTTP_422_UNPROCESSABLE_ENTITY, "The applicant data could not be scored.", exc)


def _batch_failure_message(index: int, exc: Exception) -> str:
    """A client-safe reason one batch applicant failed: our own validation text, else a generic sentence.
    The real exception is logged server-side with the request ID."""
    if isinstance(exc, DataValidationError):
        return str(exc)
    logger.error("Batch applicant %d could not be assessed (request ID: %s)", index, _request_id_var.get(), exc_info=exc)
    return f"The applicant data could not be scored (request ID: {_request_id_var.get()})."


def require_admin_token(x_admin_token: str | None = Header(default=None)) -> None:
    """Gate for the /mlops write routes. Fails closed when ADMIN_TOKEN is not configured."""
    expected = os.getenv("ADMIN_TOKEN", "")
    if not expected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Admin endpoints are disabled: ADMIN_TOKEN is not configured.",
        )
    if not x_admin_token or not secrets.compare_digest(x_admin_token.encode(), expected.encode()):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Admin authentication required.",
            headers={"WWW-Authenticate": "X-Admin-Token"},
        )


MAX_BODY_BYTES = 1_000_000  # a 100-applicant /assess/batch is about 60 KB


class BodySizeLimitMiddleware:
    """Answer 413 when a request body is over the limit (by Content-Length, or once streaming exceeds it).

    Added before CORSMiddleware so CORS stays outermost and the 413 carries CORS headers.
    """

    def __init__(self, app, max_bytes: int = MAX_BODY_BYTES) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def _reject(self, send) -> None:
        body = json.dumps({"detail": f"Request body too large (limit {self.max_bytes} bytes)."}).encode()
        await send({"type": "http.response.start", "status": 413,
                    "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
        await send({"type": "http.response.body", "body": body})

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        declared = dict(scope["headers"]).get(b"content-length")
        if declared is not None and declared.isdigit() and int(declared) > self.max_bytes:
            await self._reject(send)
            return
        # Buffer the (at most max_bytes) body so a streamed body over the limit is refused before the app runs.
        messages, total = [], 0
        while True:
            message = await receive()
            messages.append(message)
            if message["type"] != "http.request":
                break
            total += len(message.get("body", b""))
            if total > self.max_bytes:
                await self._reject(send)
                return
            if not message.get("more_body", False):
                break
        replay = iter(messages)

        async def replay_receive():
            return next(replay, None) or await receive()

        await self.app(scope, replay_receive, send)


app.add_middleware(BodySizeLimitMiddleware)

# Enable CORS: the deployed site only when CORS_ORIGINS is set, otherwise local development.
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins(os.getenv("CORS_ORIGINS")),
    allow_credentials=False,  # the app uses no cookies
    allow_methods=["*"],
    allow_headers=["*"],
)

PRESETS_PATH = Path(__file__).parent / "presets.json"
MONITORING_REFERENCE_PATH = Path(__file__).resolve().parent.parent / "models" / "monitoring_reference.json"

# Advisory OOD check on every recorded assessment (ENABLE_OOD_SAFEGUARD, default on).
OOD_ENABLED = DEFAULT_ENV_CONFIG.enable_ood_safeguard

# Advisory PD range and band-ambiguity flag on every recorded assessment (ENABLE_UNCERTAINTY, default on).
UNCERTAINTY_ENABLED = DEFAULT_ENV_CONFIG.enable_uncertainty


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


def _live_only(query, include_demo: bool = False):
    """Leave guided-tour demo cases out of a ledger query (source='tour') unless asked."""
    return query if include_demo else query.where(AssessmentAudit.source == "live")


def _shadow_score_in_background(assessment_id: str, applicant_dict: dict[str, Any]) -> None:
    """Score the challenger after the response is sent, on its own DB session. Never raises."""
    try:
        with SessionLocal() as session:
            record_shadow(session, assessment_id, applicant_dict)
    except Exception:
        logger.warning("Background shadow scoring failed for %s.", assessment_id, exc_info=True)


@app.get("/liveness", status_code=status.HTTP_200_OK)
def liveness_check() -> dict[str, str]:
    """Liveness probe: verifies the API process is alive and responsive."""
    return {"status": "alive"}


@app.get("/health", status_code=status.HTTP_200_OK)
def health_check() -> dict[str, str]:
    """Liveness health check endpoint (backward-compatible alias)."""
    return {"status": "ok"}


def _registry_status(db: Session, bundle_id: str, bundle_hash: str) -> dict[str, Any] | None:
    """What the model registry says about the serving bundle, or None when it has no matching row (or is down)."""
    try:
        record = ModelRegistryManager(db=db).get_bundle_record(bundle_id)
    except Exception:
        logger.warning("Could not read the model registry (request ID: %s)", _request_id_var.get(), exc_info=True)
        return None
    if record is None or record.bundle_hash != bundle_hash:
        return None
    return {"status": record.status, "is_active_champion": record.is_active_champion}


@app.get("/readiness", status_code=status.HTTP_200_OK)
def readiness_check(response: Response, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Readiness probe: verifies database connection and champion model bundle integrity."""
    db_ok = check_database_health()
    bundle_ok = False
    bundle_info: dict[str, Any] = {}

    try:
        champion_bundle = resolve_active_champion_bundle(db=db)
        bundle_ok = True
        bundle_info = {
            "bundle_id": champion_bundle.bundle_id,
            "bundle_hash": champion_bundle.bundle_hash,
            "model_version": champion_bundle.manifest.get("model_version", "unknown"),
            "policy_version": champion_bundle.manifest.get("policy_version", "unknown"),
            "registry": _registry_status(db, champion_bundle.bundle_id, champion_bundle.bundle_hash),
        }
    except Exception as exc:
        logger.exception("Champion bundle failed to load (request ID: %s)", _request_id_var.get())
        bundle_info = {"error": "bundle failed to load"}

    if not db_ok or not bundle_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {
            "status": "unready",
            "database": "connected" if db_ok else "disconnected",
            "champion_bundle": "healthy" if bundle_ok else "unhealthy",
            "details": bundle_info,
        }

    return {
        "status": "ready",
        "database": "connected",
        "champion_bundle": "healthy",
        "details": bundle_info,
    }


@app.get("/policy", response_model=PolicyResponse, status_code=status.HTTP_200_OK, summary="The decision policy in force: thresholds and hard rules")
def get_policy() -> dict[str, Any]:
    """The default DecisionPolicy that /assess applies. Illustrative project assumptions, not an industry standard."""
    return {
        "policy_version": DEFAULT_POLICY.policy_version,
        "thresholds": DEFAULT_POLICY.thresholds,
        "hard_rules": {
            "min_annual_income": DEFAULT_POLICY.min_annual_income,
            "max_credit_to_income": DEFAULT_POLICY.max_credit_to_income,
            "max_annuity_to_income": DEFAULT_POLICY.max_annuity_to_income,
            "max_credit_amount": DEFAULT_POLICY.max_credit_amount,
        },
        "disclaimer": (
            "These thresholds and hard rules are illustrative project assumptions. They are not official "
            "banking, bureau or regulatory credit standards, and not a lending recommendation."
        ),
    }


@app.get("/presets", status_code=status.HTTP_200_OK)
def get_presets() -> dict[str, Any]:
    """Return the three synthetic sample applicants (invented values, not dataset rows)."""
    if PRESETS_PATH.exists():
        return json.loads(PRESETS_PATH.read_text())
    return {}


@app.post(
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
        raise _input_error("Validation failed for applicant data", exc) from exc

    # Step 2: ML Inference & Decision Policy
    try:
        result = assess_applicant(applicant_dict, enable_ood=OOD_ENABLED, enable_uncertainty=UNCERTAINTY_ENABLED)
    except (DataValidationError, ValueError) as exc:
        raise _input_error("Validation failed for applicant data", exc) from exc
    except Exception as exc:
        raise _server_error(status.HTTP_500_INTERNAL_SERVER_ERROR, "An error occurred during risk assessment.", exc) from exc

    # Step 3: Immutable Audit Persistence
    assessment_id = str(uuid.uuid4())
    try:
        audit_record = _build_audit_record(assessment_id, applicant_dict, result, source)
        db.add(audit_record)
        db.commit()
    except Exception as exc:
        db.rollback()
        raise _server_error(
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


@app.get(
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
    try:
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
    except SQLAlchemyError as exc:
        raise _server_error(status.HTTP_503_SERVICE_UNAVAILABLE, "Database error while querying history.", exc) from exc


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
        raise _server_error(status.HTTP_503_SERVICE_UNAVAILABLE, "Database error while fetching assessment detail.", exc) from exc


@app.post(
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
    except HTTPException:
        raise
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A reviewer decision is already recorded for this case.") from exc
    except SQLAlchemyError as exc:
        db.rollback()
        raise _server_error(status.HTTP_503_SERVICE_UNAVAILABLE, "Database error while recording the review. Nothing was recorded.", exc) from exc


@app.get("/reviews/summary", response_model=ReviewSummaryResponse, summary="Review queue size, resolutions and override rate")
def get_review_summary(db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        return review_summary(db)
    except SQLAlchemyError as exc:
        raise _server_error(status.HTTP_503_SERVICE_UNAVAILABLE, "Database error while summarizing reviews.", exc) from exc


@app.get("/reviews", response_model=list[RecentReviewItem], summary="Most recent reviewer decisions")
def list_recent_reviews(
    limit: int = Query(default=10, ge=1, le=100),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    try:
        rows = db.execute(
            select(ReviewDecision, AssessmentAudit.calibrated_pd, AssessmentAudit.policy_version)
            .join(AssessmentAudit, AssessmentAudit.assessment_id == ReviewDecision.assessment_id)
            .where(AssessmentAudit.source == "live")
            .order_by(desc(ReviewDecision.created_at))
            .limit(limit)
        ).all()
        return [{**review.to_dict(), "calibrated_pd": pd, "policy_version": policy} for review, pd, policy in rows]
    except SQLAlchemyError as exc:
        raise _server_error(status.HTTP_503_SERVICE_UNAVAILABLE, "Database error while listing reviews.", exc) from exc


@app.post(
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
        raise _server_error(status.HTTP_503_SERVICE_UNAVAILABLE, "Failed to persist batch assessments to database.", exc) from exc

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


@app.post(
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
        raise _input_error("Simulation validation failed", exc) from exc
    except Exception as exc:
        raise _server_error(status.HTTP_500_INTERNAL_SERVER_ERROR, "An error occurred during what-if simulation.", exc) from exc


@app.post(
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
        raise _input_error("Counterfactual validation failed", exc) from exc
    except Exception as exc:
        raise _server_error(status.HTTP_500_INTERNAL_SERVER_ERROR, "An error occurred during counterfactual search.", exc) from exc




@lru_cache(maxsize=1)
def _monitoring_reference() -> dict[str, Any]:
    """Reference profile built by scripts/build_monitoring_reference.py."""
    return json.loads(MONITORING_REFERENCE_PATH.read_text())


def _pricing_policy(assumptions: Any) -> PricingPolicy:
    """The served pricing assumptions, with any per-request overrides applied."""
    overrides = assumptions.model_dump(exclude_none=True) if assumptions is not None else None
    return DEFAULT_PRICING_POLICY.with_overrides(overrides)


@app.get("/pricing/policy", response_model=PricingPolicyResponse, summary="The served (illustrative) pricing assumptions")
def pricing_policy() -> dict[str, Any]:
    return DEFAULT_PRICING_POLICY.to_dict()


@app.post(
    "/assess/price",
    dependencies=[Depends(rate_limit("light"))],
    response_model=PriceResponse,
    status_code=status.HTTP_200_OK,
    summary="Break-even and suggested interest rate for an application (not recorded)",
)
def price(request: PriceRequest) -> dict[str, Any]:
    """Price the application at its requested terms, or at the given amount and term.

    Each rate is scored at the monthly payment it implies, through the unchanged pipeline.
    Illustrative pricing assumptions; nothing is written to the audit ledger.
    """
    try:
        policy = _pricing_policy(request.assumptions)
        return price_applicant(request.applicant.to_applicant_dict(), amount=request.amount, months=request.months, policy=policy)
    except (DataValidationError, ValueError) as exc:
        raise _input_error("Pricing validation failed", exc) from exc


@app.post(
    "/assess/counteroffers",
    dependencies=[Depends(rate_limit("heavy"))],
    response_model=CounterofferSearchResponse,
    status_code=status.HTTP_200_OK,
    summary="Priced counteroffers that change only the loan amount and term (not recorded)",
)
def counteroffers(request: CounterofferSearchRequest) -> dict[str, Any]:
    """Search smaller amounts and other terms for offers the policy would approve.

    Only the loan terms change; income, employment and every other input stay as submitted.
    Model-based and illustrative; nothing is written to the audit ledger.
    """
    try:
        policy = _pricing_policy(request.assumptions)
        return find_counteroffers(request.applicant.to_applicant_dict(), policy=policy)
    except (DataValidationError, ValueError) as exc:
        raise _input_error("Counteroffer validation failed", exc) from exc


@app.post(
    "/assess/risk-map",
    dependencies=[Depends(rate_limit("heavy"))],
    response_model=RiskMapResponse,
    status_code=status.HTTP_200_OK,
    summary="The decision across a grid of loan amounts and terms (not recorded)",
)
def risk_map(request: CounterofferSearchRequest) -> dict[str, Any]:
    """Score the applicant at 23 amounts x 12 terms and find the closest approvable terms.

    Only the loan terms change, at the pricing policy's reference rate. Model-based and
    illustrative; nothing is written to the audit ledger.
    """
    try:
        policy = _pricing_policy(request.assumptions)
        return build_risk_map(request.applicant.to_applicant_dict(), policy=policy)
    except (DataValidationError, ValueError) as exc:
        raise _input_error("Risk map validation failed", exc) from exc


@app.post(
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
    except HTTPException:
        raise
    except (DataValidationError, ValueError) as exc:
        raise _input_error("Counteroffer validation failed", exc) from exc
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A counteroffer is already recorded for this case.") from exc
    except SQLAlchemyError as exc:
        db.rollback()
        raise _server_error(status.HTTP_503_SERVICE_UNAVAILABLE, "Database error while recording the counteroffer. Nothing was recorded.", exc) from exc


def _client_key(request: Request) -> str:
    """Per-visitor key for the AI rate limits (see backend/ratelimit.py client_ip)."""
    return client_ip(request)


@app.get("/ai/status", status_code=status.HTTP_200_OK, summary="Whether the AI features are on, the model, and today's estimated spend")
def get_ai_status() -> dict[str, Any]:
    return {**ai.ai_status(), "suggested_questions": ai.SUGGESTED_QUESTIONS, "documents": [title for _, title, _ in ai.guide_documents()]}


def _stored_answer(db: Session, key: str) -> dict[str, Any] | None:
    """A stored answer to the same opening question, if the documents haven't changed since."""
    try:
        row = db.scalar(select(GuideAnswer).where(GuideAnswer.question_key == key, GuideAnswer.corpus_version == ai.corpus_version()))
        if row is None:
            return None
        row.hits = (row.hits or 0) + 1
        row.last_hit_at = datetime.now(timezone.utc)
        db.commit()
        return {**row.answer, "saved": True}
    except SQLAlchemyError:
        db.rollback()
        return None


def _store_answer(db: Session, key: str, question: str, answer: dict[str, Any]) -> None:
    try:
        db.add(GuideAnswer(question_key=key, corpus_version=ai.corpus_version(), question=question[:1000], answer=answer, model=answer.get("model")))
        db.commit()
    except (IntegrityError, SQLAlchemyError):  # another request stored it first, or the database is down
        db.rollback()


@app.post("/ai/guide", response_model=GuideResponse, status_code=status.HTTP_200_OK, summary="Ask the project guide (answers from the project documents)")
def ask_project_guide(payload: GuideRequest, request: Request, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Answer a visitor's question about the project from its own documents.

    Answers to opening questions are stored and reused when the same question is asked again
    (matched regardless of case and punctuation), until the documents change.
    """
    messages = [m.model_dump() for m in payload.messages]
    key = ai.question_key(messages[0]["content"]) if len(messages) == 1 else None
    if key:
        stored = _stored_answer(db, key)
        if stored is not None:
            return stored
    try:
        answer = ai.ask_guide(messages, _client_key(request))
        if key:
            _store_answer(db, key, messages[0]["content"], answer)
        return answer
    except ai.AIUnavailable as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except ai.AILimitReached as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc
    except ai.AIRefused as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="The guide can't answer that. Try asking about how the project works.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except Exception as exc:  # the AI service failing must not look like an engine failure
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="The AI service could not be reached. Try again shortly.") from exc


@app.post("/ai/fill-form", response_model=FillFormResponse, status_code=status.HTTP_200_OK, summary="Read a plain-text description of an applicant into form fields")
def fill_form_from_text(payload: FillFormRequest, request: Request) -> dict[str, Any]:
    """Extract application fields from a description. Nothing is recorded or stored.

    The AI only reads the text; the server keeps a value only if the quoted words are in the
    text, the number can be read from them, the category is one the model knows and the value
    passes the same limits as /assess. The person still reviews the form and submits it.
    """
    try:
        return ai.fill_form(payload.text, _client_key(request))
    except ai.AIUnavailable as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except ai.AILimitReached as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc
    except ai.AIRefused as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="The AI can't read that description. Try describing the applicant and the loan they want.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except Exception as exc:  # the AI service failing must not look like an engine failure
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="The AI service could not be reached. Try again shortly.") from exc


@app.post(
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
    try:
        record = db.scalar(select(AssessmentAudit).where(AssessmentAudit.assessment_id == assessment_id))
        if record is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Assessment audit record '{assessment_id}' not found.")
        try:
            facts = ai.letter_facts(record)
        except ai.LetterIneligible as exc:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
        drafted = ai.draft_letter(facts, _client_key(request), use_ai=(payload or LetterRequest()).use_ai)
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
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        raise _server_error(status.HTTP_503_SERVICE_UNAVAILABLE, "Database error while recording the letter.", exc) from exc


@app.get("/monitoring/summary", status_code=status.HTTP_200_OK, summary="Drift of recent recorded assessments against the reference population")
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

    try:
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
    except SQLAlchemyError as exc:
        raise _server_error(status.HTTP_503_SERVICE_UNAVAILABLE, "Database error while reading assessments.", exc) from exc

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


# Phase 9: Model Lifecycle & MLOps Endpoints
@app.get("/mlops/shadow/summary", status_code=status.HTTP_200_OK, summary="Champion vs challenger: offline evidence and live shadow agreement")
def mlops_shadow_summary(window: int = Query(default=1000, ge=10, le=10000), db: Session = Depends(get_db)) -> dict[str, Any]:
    """Compare the challenger (scored in shadow, never deciding) with the champion.

    Offline: the test-split comparison and promotion-gate results packed with the challenger.
    Live: decision agreement and PD differences on the most recent shadow-scored assessments,
    and realized performance once loan outcomes mature.
    """
    try:
        return shadow_summary(db, window=window)
    except SQLAlchemyError as exc:
        raise _server_error(status.HTTP_503_SERVICE_UNAVAILABLE, "Database error while summarizing shadow scores.", exc) from exc


@app.get("/mlops/champion", status_code=status.HTTP_200_OK, summary="The model bundle that is serving, with registry info and gate results")
def get_mlops_champion(db: Session = Depends(get_db)) -> dict[str, Any]:
    """The bundle that actually serves (CHAMPION_BUNDLE_DIR, else champion-v1.0.0): its id, hash,
    manifest and gate results.

    The same resolver as /readiness and scoring decides which bundle this is. When the registry has
    a row for it, the response is that row (status, promotion history, stored gate results); a
    serving bundle with no row is registered on the spot. If the registry is unavailable the
    response is the bundle's own manifest with status "champion_active_unregistered_db". Gate results
    fall back to the bundle's gates_summary.json.
    """
    try:
        bundle = resolve_active_champion_bundle()
    except Exception as exc:
        logger.error("Serving champion bundle could not be loaded (request ID: %s)", _request_id_var.get(), exc_info=exc)
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No active champion found.") from exc

    gates = load_gate_results(bundle)
    record = None
    try:
        record = ModelRegistryManager(db=db).get_bundle_record(bundle.bundle_id)
        if record is None:
            record = ensure_serving_bundle_registered(bundle, db=db)
    except Exception:
        logger.warning("Model registry unavailable for /mlops/champion (request ID: %s)", _request_id_var.get(), exc_info=True)
        record = None

    if record is not None and record.bundle_hash == bundle.bundle_hash:
        body = record.to_dict()
        body["gate_evaluation_results"] = body["gate_evaluation_results"] or gates
        body["serving"] = True
        return body
    return {
        "status": "champion_active_unregistered_db",
        "bundle_id": bundle.bundle_id,
        "bundle_hash": bundle.bundle_hash,
        "model_version": bundle.manifest.get("model_version"),
        "manifest": bundle.manifest,
        "gate_evaluation_results": gates,
        "serving": True,
    }


@app.get("/mlops/models", status_code=status.HTTP_200_OK, summary="List registered models across all lifecycle states")
def list_mlops_models(
    model_status: str | None = Query(default=None, alias="status", description="Filter by status"),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """List all registered model packages and their lifecycle statuses."""
    manager = ModelRegistryManager(db=db)
    models = manager.list_models(status=model_status)
    return [m.to_dict() for m in models]


_REGISTRY_ONLY_NOTE = (
    "Registry bookkeeping only: the serving model is set by CHAMPION_BUNDLE_DIR and is unchanged. "
    "Status pages report the bundle that is serving."
)


@app.post("/mlops/promote", status_code=status.HTTP_200_OK, dependencies=[Depends(require_admin_token)], summary="Registry bookkeeping: record a candidate as the registry champion (does not change what serves)")
def promote_candidate(request: PromoteCandidateRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Record a registered candidate as the registry's champion, demoting the previous one.

    This is registry bookkeeping only. What serves is set by the CHAMPION_BUNDLE_DIR deployment
    setting (and a restart), which /readiness, /mlops/champion and scoring all follow; promoting here
    does not switch the serving model, and the response says so.
    """
    manager = ModelRegistryManager(db=db)
    try:
        promoted = manager.promote_to_champion(
            bundle_id=request.bundle_id,
            reason=request.reason,
            actor=request.actor,
        )
        return {"status": "success", "promoted": promoted.to_dict(), "serving_changed": False, "note": _REGISTRY_ONLY_NOTE}
    except ModelNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ModelIntegrityError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:
        raise _server_error(status.HTTP_500_INTERNAL_SERVER_ERROR, "An error occurred while updating the model registry.", exc) from exc


@app.post("/mlops/rollback", status_code=status.HTTP_200_OK, dependencies=[Depends(require_admin_token)], summary="Registry bookkeeping: roll the registry champion back (does not change what serves)")
def rollback_champion(request: RollbackCandidateRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Roll the registry's champion back to a target or previous bundle.

    Registry bookkeeping only, like /mlops/promote: it does not change the serving model. To roll
    the serving model back, point CHAMPION_BUNDLE_DIR at the earlier bundle and restart.
    """
    manager = ModelRegistryManager(db=db)
    try:
        rolled_back = manager.rollback_champion(
            target_bundle_id=request.target_bundle_id,
            reason=request.reason,
            actor=request.actor,
        )
        return {"status": "success", "restored_champion": rolled_back.to_dict(), "serving_changed": False, "note": _REGISTRY_ONLY_NOTE}
    except ModelNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except InvalidStateTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:
        raise _server_error(status.HTTP_500_INTERNAL_SERVER_ERROR, "An error occurred while updating the model registry.", exc) from exc


@app.post("/mlops/outcomes", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_admin_token)], summary="Record realized loan outcome")
def record_outcome(request: LoanOutcomeCreateRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Record mature loan performance outcome for ground truth drift monitoring."""
    from src.mlops.outcomes import record_loan_outcome
    try:
        outcome = record_loan_outcome(
            db=db,
            assessment_id=request.assessment_id,
            maturity_months=request.maturity_months,
            performance_status=request.performance_status,
            days_past_due=request.days_past_due,
            loss_given_default=request.loss_given_default,
            metadata_info=request.metadata_info,
        )
        return {"status": "success", "outcome": outcome.to_dict()}
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:
        raise _server_error(status.HTTP_500_INTERNAL_SERVER_ERROR, "An error occurred while updating the model registry.", exc) from exc


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.main:app", host="0.0.0.0", port=8000, reload=True)

