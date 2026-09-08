"""Integration tests for POST /assess/batch endpoint (Phase 5)."""

import json
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)


@pytest.fixture
def presets() -> dict:
    """Load sample preset applicants."""
    preset_file = Path("backend/presets.json")
    if preset_file.exists():
        return json.loads(preset_file.read_text())
    return {}


def test_batch_assess_multiple_applicants(presets):
    """POST /assess/batch evaluates multiple applicants and returns summary metrics."""
    applicants = [
        presets["low_risk"],
        presets["medium_risk"],
        presets["high_risk"],
    ]

    response = client.post("/assess/batch", json={"applicants": applicants})
    assert response.status_code == 200
    data = response.json()

    assert data["total_requested"] == 3
    assert data["total_successful"] == 3
    assert data["total_failed"] == 0
    assert len(data["assessments"]) == 3

    # Check that each assessment has a unique assessment_id
    ids = [item["assessment_id"] for item in data["assessments"]]
    assert len(set(ids)) == 3
    for aid in ids:
        assert aid is not None

    # Check summary metrics
    summary = data["summary"]
    assert "decision_distribution" in summary
    assert "risk_distribution" in summary
    assert "mean_calibrated_pd" in summary
    assert isinstance(summary["mean_calibrated_pd"], float)


def test_batch_assess_empty_list_rejected():
    """POST /assess/batch with empty applicant list returns 422 validation error."""
    response = client.post("/assess/batch", json={"applicants": []})
    assert response.status_code == 422


def test_batch_assess_invalid_applicant_in_batch():
    """POST /assess/batch with invalid applicant schema raises 422."""
    response = client.post(
        "/assess/batch",
        json={"applicants": [{"AMT_INCOME_TOTAL": -1000.0}]},
    )
    assert response.status_code == 422
