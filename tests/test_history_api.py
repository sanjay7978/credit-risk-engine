"""Integration tests for the Audit History endpoints (Phase 5)."""

import json
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from backend.database import SessionLocal
from backend.main import app
from backend.models import AssessmentAudit

client = TestClient(app)


@pytest.fixture
def sample_applicant_payload() -> dict:
    """Load valid applicant payload from backend presets."""
    preset_file = Path("backend/presets.json")
    if preset_file.exists():
        presets = json.loads(preset_file.read_text())
        return presets["low_risk"]
    return {
        "SK_ID_CURR": 900002,
        "AMT_INCOME_TOTAL": 180000.0,
        "AMT_CREDIT": 450000.0,
        "AMT_ANNUITY": 24750.0,
        "AMT_GOODS_PRICE": 405000.0,
        "NAME_CONTRACT_TYPE": "Cash loans",
        "WEEKDAY_APPR_PROCESS_START": "TUESDAY",
        "HOUR_APPR_PROCESS_START": 10,
        "DAYS_EMPLOYED": -1460.0,
        "NAME_INCOME_TYPE": "Working",
        "OCCUPATION_TYPE": "Laborers",
        "ORGANIZATION_TYPE": "Business Entity Type 3",
        "CNT_CHILDREN": 0,
        "CNT_FAM_MEMBERS": 1.0,
        "FLAG_OWN_CAR": "N",
        "FLAG_OWN_REALTY": "Y",
        "NAME_HOUSING_TYPE": "House / apartment",
        "REGION_POPULATION_RELATIVE": 0.02,
        "DAYS_LAST_PHONE_CHANGE": -900.0,
    }


def test_assess_persists_to_audit_database(sample_applicant_payload):
    """POST /assess evaluates applicant and writes immutable audit record with unique ID."""
    response = client.post("/assess", json=sample_applicant_payload)
    assert response.status_code == 200
    data = response.json()

    assert "assessment_id" in data
    assert data["assessment_id"] is not None
    assessment_id = data["assessment_id"]

    # Verify directly in PostgreSQL
    db = SessionLocal()
    try:
        record = db.query(AssessmentAudit).filter(AssessmentAudit.assessment_id == assessment_id).first()
        assert record is not None
        assert record.assessment_id == assessment_id
        assert record.decision == data["decision"]
        assert record.risk_category == data["risk_category"]
        assert abs(record.calibrated_pd - data["pd"]) < 1e-4
        assert len(record.reason_codes) == len(data["reason_codes"])
    finally:
        db.close()


def test_get_history_paginated():
    """GET /history returns paginated audit history list with correct metadata."""
    response = client.get("/history?limit=10&offset=0")
    assert response.status_code == 200
    data = response.json()

    assert "items" in data
    assert "total_count" in data
    assert "limit" in data
    assert "offset" in data
    assert data["limit"] == 10
    assert data["offset"] == 0
    assert isinstance(data["items"], list)

    if data["items"]:
        first = data["items"][0]
        assert "assessment_id" in first
        assert "calibrated_pd" in first
        assert "risk_category" in first
        assert "decision" in first
        assert "model_version" in first


def test_get_history_filtered():
    """GET /history with filter query parameters filters appropriately."""
    response = client.get("/history?decision=APPROVE&limit=5")
    assert response.status_code == 200
    data = response.json()

    for item in data["items"]:
        assert item["decision"] == "APPROVE"


def test_get_assessment_detail_by_id(sample_applicant_payload):
    """GET /history/{assessment_id} returns complete audit record with input snapshot."""
    # First create an assessment
    post_res = client.post("/assess", json=sample_applicant_payload)
    assert post_res.status_code == 200
    assessment_id = post_res.json()["assessment_id"]

    # Then retrieve by ID
    get_res = client.get(f"/history/{assessment_id}")
    assert get_res.status_code == 200
    detail = get_res.json()

    assert detail["assessment_id"] == assessment_id
    assert "applicant_data" in detail
    assert "reason_codes" in detail
    assert detail["model_version"] == "xgboost_calibrated_v1"
    assert "created_at" in detail


def test_get_assessment_detail_not_found():
    """GET /history/{assessment_id} with non-existent ID returns 404."""
    response = client.get("/history/non-existent-uuid-123456789")
    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()


def test_get_history_searches_by_case_id_prefix(sample_applicant_payload):
    """GET /history?q= finds cases whose ID starts with the text, ignoring case."""
    case_id = client.post("/assess", json=sample_applicant_payload).json()["assessment_id"]
    found = client.get(f"/history?q={case_id[:8].upper()}&limit=5").json()
    assert case_id in [item["assessment_id"] for item in found["items"]]
    assert all(item["assessment_id"].startswith(case_id[:8]) for item in found["items"])

    assert client.get("/history?q=ffffffff-ffff").json()["total_count"] == 0
    assert client.get("/history?q=not-hex!").status_code == 422
