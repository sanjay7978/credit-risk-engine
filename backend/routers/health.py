"""Liveness, health, readiness, presets and the decision policy."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from backend.database import check_database_health, get_db
from backend.deps import logger
from backend.logging_config import request_id_var as _request_id_var
from backend.schemas import PolicyResponse
from src.decision import DEFAULT_POLICY
from src.mlops.registry import ModelRegistryManager, resolve_active_champion_bundle

PRESETS_PATH = Path(__file__).resolve().parent.parent / "presets.json"

router = APIRouter()


@router.get("/liveness", status_code=status.HTTP_200_OK)
def liveness_check() -> dict[str, str]:
    """Liveness probe: verifies the API process is alive and responsive."""
    return {"status": "alive"}


@router.get("/health", status_code=status.HTTP_200_OK)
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


@router.get("/readiness", status_code=status.HTTP_200_OK)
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


@router.get("/policy", response_model=PolicyResponse, status_code=status.HTTP_200_OK, summary="The decision policy in force: thresholds and hard rules")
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


@router.get("/presets", status_code=status.HTTP_200_OK)
def get_presets() -> dict[str, Any]:
    """Return the three synthetic sample applicants (invented values, not dataset rows)."""
    if PRESETS_PATH.exists():
        return json.loads(PRESETS_PATH.read_text())
    return {}
