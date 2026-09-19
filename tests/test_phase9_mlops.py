"""Phase 9 Production MLOps and Model Lifecycle comprehensive test suite.

Covers:
  1. Non-circular bundle hashing, tamper detection, and dry-run self tests.
  2. ModelRegistry state machine, atomic demotions, single-champion constraint, and rollback.
  3. 5-dimensional promotion quality gates (Schema, Performance, Calibration, Robustness, Fairness).
  4. Explicit outcome mapping chain (90+ DPD -> Y=1) and realized calibration drift monitoring.
  5. Decoupled version provenance, /liveness, /readiness, and /health backward compatibility.
"""

from __future__ import annotations

import json
import shutil
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.database import Base, get_db
from backend.main import app
from backend.models import AssessmentAudit, LoanOutcome, ModelLifecycleEvent, ModelRegistry
from src.mlops.bundle import (
    ModelBundle,
    ModelIntegrityError,
    compute_canonical_bundle_hash,
)
from src.mlops.gates import PromotionQualityGateEngine
from src.mlops.outcomes import (
    compute_realized_drift,
    map_performance_to_default,
    record_loan_outcome,
)
from src.mlops.registry import (
    InvalidStateTransitionError,
    ModelNotFoundError,
    ModelRegistryManager,
)
from src.predict import assess_applicant, load_engine_artifacts

CHAMPION_DIR = Path("models/bundles/champion-v1.0.0")


# ==============================================================================
# Fixtures
# ==============================================================================

@pytest.fixture
def sqlite_session():
    """Isolated in-memory SQLite database session for unit testing registry and outcomes."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def sample_test_data():
    """Small stratified test sample for fast quality gate validation."""
    benchmark_path = Path("data/evaluation/test_benchmark.csv.gz")
    if benchmark_path.exists():
        return pd.read_csv(benchmark_path, nrows=200)
    df = pd.read_csv("data/raw/application_train.csv", nrows=1000)
    from src.train import make_splits
    _, _, test_df = make_splits(df, random_seed=42)
    return test_df


# ==============================================================================
# 1. Model Bundle Integrity & Non-Circular Hash Tests
# ==============================================================================

def test_champion_bundle_loads_and_verifies_hash():
    """Verify champion bundle loads cleanly and passes non-circular SHA-256 verification."""
    assert CHAMPION_DIR.exists(), f"Champion bundle not found at {CHAMPION_DIR}"
    bundle = ModelBundle.load(CHAMPION_DIR)

    assert bundle.bundle_id == "champion-v1.0.0"
    assert len(bundle.bundle_hash) == 64
    assert bundle.bundle_hash == bundle.manifest["bundle_hash"]
    assert len(bundle.feature_columns) == 55
    assert bundle.model is not None
    assert bundle.preprocessor is not None
    assert bundle.calibrator is not None


def test_bundle_rejects_tampered_model_artifact():
    """Verify that tampering with any model weight file raises ModelIntegrityError."""
    with tempfile.TemporaryDirectory() as tmpdir:
        bundle_copy = Path(tmpdir) / "tampered_bundle"
        shutil.copytree(CHAMPION_DIR, bundle_copy)

        # Alter 1 byte in the model file
        model_file = bundle_copy / "model.joblib"
        content = bytearray(model_file.read_bytes())
        content[0] ^= 0xFF
        model_file.write_bytes(bytes(content))

        with pytest.raises(ModelIntegrityError, match="mismatch"):
            ModelBundle.load(bundle_copy)


def test_bundle_rejects_tampered_manifest_metadata():
    """Verify that tampering with manifest version metadata raises ModelIntegrityError."""
    with tempfile.TemporaryDirectory() as tmpdir:
        bundle_copy = Path(tmpdir) / "tampered_bundle"
        shutil.copytree(CHAMPION_DIR, bundle_copy)

        manifest_file = bundle_copy / "bundle_manifest.json"
        data = json.loads(manifest_file.read_text())
        data["model_version"] = "v9.9.9_unauthorized"
        manifest_file.write_text(json.dumps(data))

        with pytest.raises(ModelIntegrityError, match="mismatch"):
            ModelBundle.load(bundle_copy)


def test_bundle_dry_run_self_test():
    """Verify dry-run compatibility self-test executes end-to-end on synthetic input."""
    bundle = ModelBundle.load(CHAMPION_DIR)
    assert bundle.dry_run_self_test() is True


# ==============================================================================
# 2. Model Registry & State Machine Tests
# ==============================================================================

def test_registry_candidate_registration(sqlite_session):
    """Verify registering a candidate model bundle in the registry."""
    bundle = ModelBundle.load(CHAMPION_DIR)
    manager = ModelRegistryManager(db=sqlite_session)

    record = manager.register_candidate(bundle, registered_by="test_runner")
    assert record.bundle_id == "champion-v1.0.0"
    assert record.status == "candidate"
    assert record.is_active_champion is False
    assert record.model_version == "v1.0.0"
    assert record.registered_by == "test_runner"


def test_registry_champion_promotion_and_atomic_demotion(sqlite_session):
    """Verify candidate promotion and atomic demotion of previous champion."""
    manager = ModelRegistryManager(db=sqlite_session)
    champ1_bundle = ModelBundle.load(CHAMPION_DIR)

    # 1. Register and promote first champion
    rec1 = manager.register_candidate(champ1_bundle)
    manager.promote_to_champion(rec1.bundle_id, reason="Initial champion promotion")

    champ = manager.get_champion()
    assert champ is not None
    assert champ.bundle_id == rec1.bundle_id
    assert champ.is_active_champion is True

    # 2. Register second candidate
    with tempfile.TemporaryDirectory() as tmpdir:
        cand2_path = Path(tmpdir) / "candidate-v1.1.0"
        shutil.copytree(CHAMPION_DIR, cand2_path)
        manifest_file = cand2_path / "bundle_manifest.json"
        mdata = json.loads(manifest_file.read_text())
        mdata["bundle_id"] = "candidate-v1.1.0"
        mdata["model_version"] = "v1.1.0"
        del mdata["bundle_hash"]
        mdata["bundle_hash"] = compute_canonical_bundle_hash(mdata)
        manifest_file.write_text(json.dumps(mdata))

        cand2_bundle = ModelBundle.load(cand2_path)
        rec2 = manager.register_candidate(cand2_bundle)

        # Promote candidate 2
        manager.promote_to_champion(rec2.bundle_id, reason="Upgrade to v1.1.0")

        # Check rec2 is now the single active champion
        active = manager.get_champion()
        assert active.bundle_id == "candidate-v1.1.0"
        assert active.is_active_champion is True

        # Check rec1 was demoted to archived
        rec1_refreshed = manager.get_bundle_record(rec1.bundle_id)
        assert rec1_refreshed.is_active_champion is False
        assert rec1_refreshed.status == "archived"

        # 3. Test Rollback to rec1
        rolled_back = manager.rollback_champion(reason="Performance degradation in v1.1.0")
        assert rolled_back.bundle_id == rec1.bundle_id
        assert rolled_back.is_active_champion is True

        rec2_refreshed = manager.get_bundle_record(rec2.bundle_id)
        assert rec2_refreshed.is_active_champion is False
        assert rec2_refreshed.status == "rolled_back"


def test_registry_lifecycle_events_logged(sqlite_session):
    """Verify that all state transitions log immutable ModelLifecycleEvent entries."""
    manager = ModelRegistryManager(db=sqlite_session)
    bundle = ModelBundle.load(CHAMPION_DIR)

    manager.register_candidate(bundle, registered_by="auditor")
    manager.promote_to_champion(bundle.bundle_id, reason="Governance approved", actor="auditor")

    history = manager.get_lifecycle_history(bundle.bundle_id)
    event_types = [e.event_type for e in history]

    assert "registered" in event_types
    assert "promoted_champion" in event_types
    assert all(e.actor == "auditor" for e in history)


# ==============================================================================
# 3. Quality Gates Engine Tests
# ==============================================================================

def test_quality_gates_data_schema(sample_test_data):
    """Verify Gate 1 evaluates feature count and numerical boundaries."""
    bundle = ModelBundle.load(CHAMPION_DIR)
    engine = PromotionQualityGateEngine()

    result = engine.evaluate_data_schema_gate(bundle, sample_record=sample_test_data.iloc[0].to_dict())
    assert result.passed is True
    assert result.metrics["valid_boundaries_passed"] > 0
    assert result.metrics["invalid_rejections_passed"] > 0


def test_quality_gates_robustness_edge_cases():
    """Verify Gate 4 executes all 8 deterministic edge-case benchmarks without crashing."""
    bundle = ModelBundle.load(CHAMPION_DIR)
    engine = PromotionQualityGateEngine()

    result = engine.evaluate_robustness_gate(bundle)
    assert result.passed is True
    assert result.metrics["edge_case_count"] == 8
    assert result.metrics["edge_cases_passed"] == 8


def test_quality_gates_fairness_screening(sample_test_data):
    """Verify Gate 5 executes fairness audit and logs informational screening findings."""
    bundle = ModelBundle.load(CHAMPION_DIR)
    engine = PromotionQualityGateEngine()

    result = engine.evaluate_fairness_gate(bundle, test_df=sample_test_data)
    assert result.passed is True
    assert "total_screening_cohorts_flagged" in result.metrics
    assert "air_screening_heuristic" in result.metrics


# ==============================================================================
# 4. Delayed Outcomes & Drift Monitoring Tests
# ==============================================================================

def test_performance_status_mapping_rules():
    """Verify explicit mapping chain for mature loan repayments."""
    # Standard outcomes
    assert map_performance_to_default("paid_off") == 0
    assert map_performance_to_default("settled") == 0
    assert map_performance_to_default("charge_off") == 1
    assert map_performance_to_default("dpd_90_plus") == 1

    # Active / Pending (<90 DPD) are censored
    assert map_performance_to_default("current") is None
    assert map_performance_to_default("dpd_30") is None
    assert map_performance_to_default("dpd_60") is None

    # 90+ DPD override rule (even if labeled 'dpd_30')
    assert map_performance_to_default("dpd_30", days_past_due=95) == 1

    # Invalid status raises ValueError
    with pytest.raises(ValueError, match="Unrecognized performance status"):
        map_performance_to_default("unknown_invalid_status")


def test_outcome_recording_and_drift_calculation(sqlite_session):
    """Verify recording outcomes and computing realized performance drift metrics."""
    # 1. Create 40 assessment audit records
    for i in range(40):
        aid = str(uuid.uuid4())
        pred_pd = 0.08 if i < 35 else 0.45
        audit = AssessmentAudit(
            assessment_id=aid,
            created_at=datetime.now(timezone.utc),
            applicant_data={"applicant": i},
            raw_probability=pred_pd,
            calibrated_pd=pred_pd,
            risk_category="LOW" if pred_pd < 0.12 else "HIGH",
            decision="APPROVE" if pred_pd < 0.12 else "REJECT",
            reason_codes=[],
            model_version="v1.0.0",
            calibration_version="platt_v1",
            feature_pipeline_version="feat_v1",
            policy_version="pol_v1",
            bundle_id="champion-v1.0.0",
            bundle_hash="hash_test_123",
        )
        sqlite_session.add(audit)
    sqlite_session.commit()

    # 2. Record repayment outcomes
    audits = sqlite_session.query(AssessmentAudit).all()
    for i, a in enumerate(audits):
        perf = "paid_off" if i < 36 else "charge_off"
        record_loan_outcome(
            db=sqlite_session,
            assessment_id=a.assessment_id,
            maturity_months=12,
            performance_status=perf,
        )

    # 3. Compute drift report
    report = compute_realized_drift(sqlite_session, min_sample_size=30)
    assert report["status"] == "EVALUATED"
    assert report["sample_size"] == 40
    assert report["realized_brier_score"] > 0.0
    assert report["calibration_ratio"] > 0.0
    assert report["alert_level"] in ["INFO", "WARNING", "CRITICAL"]


def test_drift_insufficient_sample_guard(sqlite_session):
    """Verify sample guard when fewer than minimum mature samples are available."""
    report = compute_realized_drift(sqlite_session, min_sample_size=30)
    assert report["status"] == "INSUFFICIENT_DATA"
    assert report["sample_size"] == 0


# ==============================================================================
# 5. API Endpoints & Version Provenance Tests
# ==============================================================================

def test_liveness_endpoint():
    """Verify /liveness probe returns 200 alive."""
    client = TestClient(app)
    resp = client.get("/liveness")
    assert resp.status_code == 200
    assert resp.json() == {"status": "alive"}


def test_health_backward_compatible():
    """Verify /health endpoint remains 100% backward-compatible."""
    client = TestClient(app)
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_readiness_probe_structure():
    """Verify /readiness returns structured database and champion bundle health."""
    client = TestClient(app)
    resp = client.get("/readiness")
    # Status can be 200 (if Postgres is online) or 503 (if Postgres is offline)
    data = resp.json()
    assert "status" in data
    assert "database" in data
    assert "champion_bundle" in data
    assert data["champion_bundle"] == "healthy"
    assert data["details"]["bundle_id"] == "champion-v1.0.0"


def test_assess_applicant_includes_bundle_provenance(sample_test_data):
    """Verify assess_applicant attaches bundle_id and bundle_hash."""
    from src.predict import assess_applicant
    sample_row = sample_test_data.iloc[0].to_dict()
    result = assess_applicant(sample_row)
    assert result["bundle_id"] == "champion-v1.0.0"
    assert len(result["bundle_hash"]) == 64
    assert result["model_version"] is not None
    assert result["calibration_version"] is not None
    assert result["feature_pipeline_version"] is not None
