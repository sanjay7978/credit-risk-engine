"""Integration tests for the what-if FastAPI endpoints (/assess/simulate and /assess/counterfactual)."""

import json
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)


@pytest.fixture
def presets() -> dict:
    """Load authentic dataset presets."""
    preset_file = Path("backend/presets.json")
    if preset_file.exists():
        return json.loads(preset_file.read_text())
    return {}


def test_api_simulate_valid(presets):
    """POST /assess/simulate returns 200 with complete comparative schema."""
    medium = presets["medium_risk"]
    payload = {
        "applicant": medium,
        "modifications": {
            "AMT_CREDIT": 300000.0,
            "employment_years": 5.0,
        },
    }
    response = client.post("/assess/simulate", json=payload)
    assert response.status_code == 200
    data = response.json()

    assert "original" in data
    assert "scenario" in data
    assert "changes" in data
    assert "threshold_crossed" in data
    assert "decision_change" in data
    assert "policy" in data
    assert "disclaimer" in data
    assert len(data["changes"]) == 2
    assert "not a causal recommendation" in data["disclaimer"]


def test_api_simulate_invalid_modifications(presets):
    """POST /assess/simulate with invalid modification values returns 422."""
    medium = presets["medium_risk"]
    payload = {
        "applicant": medium,
        "modifications": {
            "AMT_CREDIT": -10000.0,
        },
    }
    response = client.post("/assess/simulate", json=payload)
    assert response.status_code == 422
    assert "detail" in response.json()


def test_api_counterfactual_valid(presets):
    """POST /assess/counterfactual returns 200 with minimal-change scenario."""
    medium = presets["medium_risk"]
    payload = {
        "applicant": medium,
        "target_decision": "APPROVE",
    }
    response = client.post("/assess/counterfactual", json=payload)
    assert response.status_code == 200
    data = response.json()

    assert "status" in data
    assert data["status"] in {"scenario_found", "already_in_target_tier", "no_feasible_scenario"}
    assert "current" in data
    assert "policy" in data
    assert "disclaimer" in data
    assert "not a causal recommendation" in data["disclaimer"]

    if data["status"] == "scenario_found":
        assert data["counterfactual"] is not None
        assert data["counterfactual"]["decision"] == "APPROVE"
        assert len(data["changes"]) > 0


def test_api_counterfactual_already_in_tier(presets):
    """POST /assess/counterfactual returns already_in_target_tier for qualifying applicant."""
    low = presets["low_risk"]
    payload = {
        "applicant": low,
        "target_decision": "APPROVE",
    }
    response = client.post("/assess/counterfactual", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "already_in_target_tier"


def test_api_counterfactual_invalid_target(presets):
    """POST /assess/counterfactual with invalid target decision returns 422."""
    medium = presets["medium_risk"]
    payload = {
        "applicant": medium,
        "target_decision": "INVALID_TARGET",
    }
    response = client.post("/assess/counterfactual", json=payload)
    assert response.status_code == 422


def test_api_simulate_legacy_key_rejected(presets):
    """POST /assess/simulate rejects payload using 'base_applicant' instead of 'applicant'."""
    medium = presets["medium_risk"]
    payload = {
        "base_applicant": medium,
        "modifications": {"AMT_CREDIT": 300000.0},
    }
    response = client.post("/assess/simulate", json=payload)
    assert response.status_code == 422
    err = response.json()
    assert any("applicant" in loc for err_item in err.get("detail", []) for loc in err_item.get("loc", []))


def test_api_whatif_endpoints_preserve_audit_isolation(presets):
    """Verifies that What-If simulation and counterfactual search do not write to audit history."""
    medium = presets["medium_risk"]

    # Check baseline history count
    hist_before = client.get("/history?limit=100")
    assert hist_before.status_code == 200
    count_before = hist_before.json()["total_count"]

    # Run simulation
    sim_res = client.post("/assess/simulate", json={"applicant": medium, "modifications": {"AMT_CREDIT": 300000.0}})
    assert sim_res.status_code == 200

    # Run counterfactual
    cf_res = client.post("/assess/counterfactual", json={"applicant": medium, "target_decision": "APPROVE"})
    assert cf_res.status_code == 200

    # Check history count after
    hist_after = client.get("/history?limit=100")
    assert hist_after.status_code == 200
    count_after = hist_after.json()["total_count"]

    assert count_after == count_before, "What-if exploratory calls must not write to the audit ledger."

