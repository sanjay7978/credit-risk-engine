"""The advisory out-of-distribution check is applied to recorded assessments."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import backend.main
import backend.routers.assess
from backend.main import app
from src.predict import assess_applicant

client = TestClient(app)


@pytest.fixture
def applicant() -> dict:
    return json.loads(Path("backend/presets.json").read_text())["low_risk"]


@pytest.fixture
def extreme_applicant(applicant) -> dict:
    return {**applicant, "AMT_INCOME_TOTAL": 50_000_000.0, "AMT_CREDIT": 4_000_000.0}


def test_assess_returns_and_records_ood_check(applicant):
    response = client.post("/assess", json=applicant)
    assert response.status_code == 200
    ood = response.json()["ood_assessment"]
    assert ood["severity"] == "NORMAL"
    assert ood["is_ood"] is False
    assert ood["flagged_features"] == []

    detail = client.get(f"/history/{response.json()['assessment_id']}").json()
    assert detail["ood_assessment"] == ood


def test_extreme_applicant_is_flagged_without_changing_pd(extreme_applicant):
    response = client.post("/assess", json=extreme_applicant)
    assert response.status_code == 200
    body = response.json()
    ood = body["ood_assessment"]
    assert ood["is_ood"] is True
    assert ood["severity"] == "HIGH"
    assert {"AMT_INCOME_TOTAL", "AMT_CREDIT"} <= {flag["feature"] for flag in ood["flagged_features"]}
    # Advisory only: PD and decision match an assessment without the check.
    unchecked = assess_applicant(extreme_applicant)
    assert body["pd"] == unchecked["pd"]
    assert body["decision"] == unchecked["decision"]


def test_history_lists_ood_severity(extreme_applicant):
    assessment_id = client.post("/assess", json=extreme_applicant).json()["assessment_id"]
    items = client.get("/history", params={"limit": 100}).json()["items"]
    item = next(i for i in items if i["assessment_id"] == assessment_id)
    assert item["ood_severity"] == "HIGH"


def test_batch_records_ood_check(applicant, extreme_applicant):
    response = client.post("/assess/batch", json={"applicants": [applicant, extreme_applicant]})
    assert response.status_code == 200
    severities = [a["ood_assessment"]["severity"] for a in response.json()["assessments"]]
    assert severities == ["NORMAL", "HIGH"]


def test_ood_check_can_be_switched_off(applicant, monkeypatch):
    monkeypatch.setattr(backend.routers.assess, "OOD_ENABLED", False)
    response = client.post("/assess", json=applicant)
    assert response.status_code == 200
    assert response.json()["ood_assessment"] is None
    detail = client.get(f"/history/{response.json()['assessment_id']}").json()
    assert detail["ood_assessment"] is None
