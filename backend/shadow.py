"""Champion–challenger shadow scoring.

Every recorded assessment is also scored by the challenger bundle (CHALLENGER_BUNDLE_DIR,
default models/bundles/challenger-v2.0.0) and stored beside it in shadow_scores. The
challenger never affects the response or the decision: it runs after the champion's audit
record is committed, in its own transaction, and any failure is logged and swallowed.
ENABLE_SHADOW=0 turns it off.
"""

from __future__ import annotations

import logging
import os
import time
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from backend.models import ShadowScore
from src.decision import apply_hard_rules, evaluate_decision
from src.history import history_provided
from src.validation import IDENTIFIER_COLUMN

logger = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CHALLENGER = ROOT / "models" / "bundles" / "challenger-v2.0.0"


def shadow_enabled() -> bool:
    return os.getenv("ENABLE_SHADOW", "1").strip().lower() not in {"0", "false", "no", "off"}


def challenger_dir() -> Path:
    return Path(os.getenv("CHALLENGER_BUNDLE_DIR") or DEFAULT_CHALLENGER)


@lru_cache(maxsize=4)
def _load(path: str):
    from src.mlops.bundle import ModelBundle

    return ModelBundle.load(path)


def challenger_bundle():
    """The verified challenger bundle, or None when shadow scoring is off or it is missing."""
    if not shadow_enabled():
        return None
    path = challenger_dir()
    if not (path / "bundle_manifest.json").is_file():
        return None
    # Once the challenger is promoted to serve, scoring it in shadow would compare it with itself.
    from src.predict import configured_champion_dir

    serving = configured_champion_dir()
    if serving is not None and serving.resolve() == path.resolve():
        return None
    return _load(str(path))


def score_challenger(applicant: dict[str, Any]) -> dict[str, Any] | None:
    """The challenger's raw probability, calibrated PD and decision for one application."""
    bundle = challenger_bundle()
    if bundle is None:
        return None
    frame = pd.DataFrame([applicant])
    if IDENTIFIER_COLUMN not in frame.columns:
        frame[IDENTIFIER_COLUMN] = 100000
    started = time.perf_counter()
    raw = float(bundle.predict_raw_proba(frame)[0])
    calibrated = float(bundle.calibrator.predict_proba(np.array([raw]))[0])
    decision = apply_hard_rules(evaluate_decision(calibrated), applicant)
    return {
        "bundle_id": bundle.bundle_id,
        "bundle_hash": bundle.bundle_hash,
        "raw_probability": raw,
        "calibrated_pd": calibrated,
        "decision": decision["decision"],
        "history_provided": bool(history_provided(frame).iloc[0]),
        "latency_ms": round((time.perf_counter() - started) * 1000, 2),
    }


def record_shadow(db: Session, assessment_id: str, applicant: dict[str, Any]) -> dict[str, Any] | None:
    """Score and store the challenger for a committed assessment. Never raises."""
    try:
        scored = score_challenger(applicant)
        if scored is None:
            return None
        db.add(ShadowScore(assessment_id=assessment_id, created_at=datetime.now(timezone.utc), **scored))
        db.commit()
        return scored
    except Exception as exc:  # the champion's decision must stand whatever happens here
        db.rollback()
        logger.warning("Shadow scoring failed for %s: %s", assessment_id, exc)
        return None


def _quantiles(values: list[float]) -> dict[str, float] | None:
    if not values:
        return None
    arr = np.asarray(values)
    return {q: round(float(np.quantile(arr, p)), 4) for q, p in (("p10", 0.1), ("p50", 0.5), ("p90", 0.9))}


def _realized(y: list[int], champion: list[float], challenger: list[float]) -> dict[str, Any] | None:
    from sklearn.metrics import brier_score_loss, roc_auc_score

    if len(y) < 30 or len(set(y)) < 2:
        return {"matured": len(y), "status": "insufficient"}
    return {
        "matured": len(y),
        "status": "ok",
        "champion": {"roc_auc": round(float(roc_auc_score(y, champion)), 4), "brier": round(float(brier_score_loss(y, champion)), 4)},
        "challenger": {"roc_auc": round(float(roc_auc_score(y, challenger)), 4), "brier": round(float(brier_score_loss(y, challenger)), 4)},
    }


def offline_evidence(bundle) -> dict[str, Any]:
    """Test-split comparison and gate results shipped with the challenger bundle (aggregates)."""
    import json

    out: dict[str, Any] = {"metrics": None, "gates": None}
    for key, name in (("metrics", "evaluation_metrics.json"), ("gates", "gates_summary.json")):
        path = Path(bundle.bundle_dir) / name
        if path.is_file():
            out[key] = json.loads(path.read_text())
    return out


def shadow_summary(db: Session, window: int = 1000) -> dict[str, Any]:
    """Champion vs challenger on the most recent shadow-scored assessments."""
    from sqlalchemy import select

    from backend.models import AssessmentAudit, LoanOutcome

    bundle = challenger_bundle()
    base = {"enabled": shadow_enabled(), "challenger": None, "offline": None}
    if bundle is None:
        return {**base, "status": "no_challenger", "live": None}
    base["challenger"] = {"bundle_id": bundle.bundle_id, "bundle_hash": bundle.bundle_hash, "model_version": bundle.model_version, "feature_pipeline_version": bundle.feature_pipeline_version}
    base["offline"] = offline_evidence(bundle)

    rows = db.execute(
        select(AssessmentAudit.assessment_id, AssessmentAudit.created_at, AssessmentAudit.calibrated_pd, AssessmentAudit.decision,
               ShadowScore.calibrated_pd, ShadowScore.decision, ShadowScore.history_provided, ShadowScore.latency_ms, LoanOutcome.realized_default)
        .join(ShadowScore, ShadowScore.assessment_id == AssessmentAudit.assessment_id)
        .outerjoin(LoanOutcome, LoanOutcome.assessment_id == AssessmentAudit.assessment_id)
        .where(ShadowScore.bundle_id == bundle.bundle_id, AssessmentAudit.source == "live")
        .order_by(AssessmentAudit.created_at.desc())
        .limit(window)
    ).all()
    decisions = ["APPROVE", "MANUAL_REVIEW", "REJECT"]
    matrix = {c: {s: 0 for s in decisions} for c in decisions}
    diffs, latencies, disagreements = [], [], []
    y, champ_pd, chall_pd = [], [], []
    for aid, created, c_pd, c_dec, s_pd, s_dec, hist, latency, realized in rows:
        if c_dec in matrix and s_dec in matrix[c_dec]:
            matrix[c_dec][s_dec] += 1
        diffs.append(s_pd - c_pd)
        if latency is not None:
            latencies.append(latency)
        if c_dec != s_dec and len(disagreements) < 10:
            disagreements.append({"assessment_id": aid, "created_at": created.isoformat() if created else None, "champion": {"pd": c_pd, "decision": c_dec}, "challenger": {"pd": s_pd, "decision": s_dec}, "history_provided": bool(hist)})
        if realized is not None:
            y.append(int(realized)); champ_pd.append(c_pd); chall_pd.append(s_pd)
    n = len(rows)
    agree = sum(matrix[d][d] for d in decisions)
    live = {
        "window": window,
        "scored": n,
        "history_provided_share": round(sum(1 for r in rows if r[6]) / n, 4) if n else None,
        "agreement_rate": round(agree / n, 4) if n else None,
        "decision_matrix": matrix,
        "mean_pd": {"champion": round(float(np.mean([r[2] for r in rows])), 4), "challenger": round(float(np.mean([r[4] for r in rows])), 4)} if n else None,
        "pd_difference": _quantiles(diffs),
        "latency_ms": {"p50": round(float(np.quantile(latencies, 0.5)), 2), "p95": round(float(np.quantile(latencies, 0.95)), 2)} if latencies else None,
        "disagreements": disagreements,
        "realized": _realized(y, champ_pd, chall_pd),
    }
    return {**base, "status": "ok" if n else "no_scores", "live": live}
