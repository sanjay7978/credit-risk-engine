"""Model registry and shadow-scoring endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.deps import logger, require_admin_token, server_error
from backend.logging_config import request_id_var as _request_id_var
from backend.schemas import LoanOutcomeCreateRequest, PromoteCandidateRequest, RollbackCandidateRequest
from backend.shadow import shadow_summary
from src.mlops.bundle import ModelIntegrityError
from src.mlops.registry import (
    InvalidStateTransitionError,
    ModelNotFoundError,
    ModelRegistryManager,
    ensure_serving_bundle_registered,
    load_gate_results,
    resolve_active_champion_bundle,
)

router = APIRouter()


@router.get("/mlops/shadow/summary", status_code=status.HTTP_200_OK, summary="Champion vs challenger: offline evidence and live shadow agreement")
def mlops_shadow_summary(window: int = Query(default=1000, ge=10, le=10000), db: Session = Depends(get_db)) -> dict[str, Any]:
    """Compare the challenger (scored in shadow, never deciding) with the champion.

    Offline: the test-split comparison and promotion-gate results packed with the challenger.
    Live: decision agreement and PD differences on the most recent shadow-scored assessments,
    and realized performance once loan outcomes mature.
    """
    return shadow_summary(db, window=window)


@router.get("/mlops/champion", status_code=status.HTTP_200_OK, summary="The model bundle that is serving, with registry info and gate results")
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


@router.get("/mlops/models", status_code=status.HTTP_200_OK, summary="List registered models across all lifecycle states")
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


@router.post("/mlops/promote", status_code=status.HTTP_200_OK, dependencies=[Depends(require_admin_token)], summary="Registry bookkeeping: record a candidate as the registry champion (does not change what serves)")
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
        raise server_error(status.HTTP_500_INTERNAL_SERVER_ERROR, "An error occurred while updating the model registry.", exc) from exc


@router.post("/mlops/rollback", status_code=status.HTTP_200_OK, dependencies=[Depends(require_admin_token)], summary="Registry bookkeeping: roll the registry champion back (does not change what serves)")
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
        raise server_error(status.HTTP_500_INTERNAL_SERVER_ERROR, "An error occurred while updating the model registry.", exc) from exc


@router.post("/mlops/outcomes", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_admin_token)], summary="Record realized loan outcome")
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
        raise server_error(status.HTTP_500_INTERNAL_SERVER_ERROR, "An error occurred while updating the model registry.", exc) from exc
