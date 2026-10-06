"""Live monitoring: recorded traffic compared with a stored reference profile."""

import json
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

import backend.main
from backend.database import SessionLocal
from backend.main import app
from backend.models import AssessmentAudit
from src.monitoring import (
    MIN_PSI_SAMPLE,
    MONITORED_FEATURES,
    build_reference_profile,
    calculate_psi,
    psi_against_profile,
    traffic_drift_report,
)

client = TestClient(app)
PRESETS = json.loads(Path("backend/presets.json").read_text())
REFERENCE = json.loads(Path("models/monitoring_reference.json").read_text())


def test_reference_profile_is_deciles_of_the_reference():
    values = np.random.default_rng(0).lognormal(size=5000)
    profile = build_reference_profile(values)
    assert len(profile["edges"]) == 9
    assert len(profile["proportions"]) == 10
    assert abs(sum(profile["proportions"]) - 1) < 1e-6
    assert profile["count"] == 5000


def test_profile_psi_matches_full_data_psi():
    rng = np.random.default_rng(1)
    reference, current = rng.normal(0, 1, 4000), rng.normal(0.4, 1.2, 800)
    stored = psi_against_profile(build_reference_profile(reference), current)
    assert stored["psi"] == pytest.approx(calculate_psi(reference, current)["psi"], abs=1e-3)
    assert stored["status"] == "significant_shift" or stored["psi"] >= 0.1


def test_profile_psi_is_stable_for_the_same_distribution():
    rng = np.random.default_rng(2)
    result = psi_against_profile(build_reference_profile(rng.normal(size=5000)), rng.normal(size=2000))
    assert result["status"] == "stable"
    assert len(result["bin_details"]) == 10


def test_report_withholds_psi_on_tiny_samples():
    applicants = [PRESETS["low_risk"]] * (MIN_PSI_SAMPLE - 1)
    report = traffic_drift_report(REFERENCE, applicants, [0.04] * len(applicants), ["APPROVE"] * len(applicants))
    assert report["sample_status"] == "insufficient"
    assert report["features"] == []
    assert report["prediction"] is None
    assert report["decision_mix"]["current"]["APPROVE"] == 1.0


def test_report_flags_a_population_unlike_the_reference():
    applicants = [PRESETS["high_risk"]] * 120
    report = traffic_drift_report(REFERENCE, applicants, [0.24] * 120, ["REJECT"] * 120)
    assert report["sample_status"] == "indicative"
    assert {f["feature"] for f in report["features"]} == set(MONITORED_FEATURES)
    assert all(f["status"] == "significant_shift" for f in report["features"])
    assert [f["psi"] for f in report["features"]] == sorted((f["psi"] for f in report["features"]), reverse=True)
    assert report["prediction"]["status"] == "significant_shift"
    assert report["prediction"]["reference_mean"] == REFERENCE["prediction"]["mean"]
    assert report["decision_mix"]["reference"] == REFERENCE["decision_mix"]


@pytest.fixture
def recent_rows():
    """Insert audit rows dated in the future, so they are the most recent, and remove them afterwards."""
    inserted: list[str] = []

    def insert(count: int, preset: str, pd_value: float, decision: str) -> None:
        _insert_recent(inserted, count, preset, pd_value, decision)

    yield insert
    db = SessionLocal()
    try:
        db.query(AssessmentAudit).filter(AssessmentAudit.assessment_id.in_(inserted)).delete(synchronize_session=False)
        db.commit()
    finally:
        db.close()


def _insert_recent(inserted: list[str], count: int, preset: str, pd_value: float, decision: str) -> None:
    db = SessionLocal()
    base = datetime.now(timezone.utc) + timedelta(days=365)
    try:
        for i in range(count):
            inserted.append(str(uuid.uuid4()))
            db.add(AssessmentAudit(
                assessment_id=inserted[-1],
                created_at=base + timedelta(seconds=i),
                applicant_data=PRESETS[preset],
                raw_probability=0.5,
                calibrated_pd=pd_value,
                risk_category="HIGH" if decision == "REJECT" else "LOW",
                decision=decision,
                reason_codes=[],
                model_version="xgboost_calibrated_v1",
                calibration_version="platt_v1.0.0",
                feature_pipeline_version="features_v1.0.0",
                policy_version="illustrative_policy_v1",
                ood_assessment={"is_ood": i % 4 == 0, "severity": "MODERATE" if i % 4 == 0 else "NORMAL"},
            ))
        db.commit()
    finally:
        db.close()


def test_summary_endpoint_reports_drift_ood_and_reference(recent_rows):
    recent_rows(60, "high_risk", 0.24, "REJECT")
    response = client.get("/monitoring/summary", params={"window": 60})
    assert response.status_code == 200
    body = response.json()
    assert body["sample_size"] == 60
    assert body["prediction"]["status"] == "significant_shift"
    assert body["decision_mix"]["current"]["REJECT"] == 1.0
    assert body["ood"] == {"checked": 60, "flagged": 15, "rate": 0.25, "by_severity": {"NORMAL": 45, "MODERATE": 15, "HIGH": 0}}
    assert body["reference"]["source"]["rows"] == REFERENCE["source"]["rows"]
    assert body["window"]["requested"] == 60
    assert body["realized_performance"]["status"] in {"INSUFFICIENT_DATA", "EVALUATED"}


def test_summary_validates_window():
    assert client.get("/monitoring/summary", params={"window": 5}).status_code == 422


def test_summary_explains_a_missing_reference(monkeypatch, tmp_path):
    monkeypatch.setattr(backend.main, "MONITORING_REFERENCE_PATH", tmp_path / "missing.json")
    backend.main._monitoring_reference.cache_clear()
    try:
        response = client.get("/monitoring/summary")
        assert response.status_code == 503
        assert "build_monitoring_reference" in response.json()["detail"]
    finally:
        backend.main._monitoring_reference.cache_clear()
