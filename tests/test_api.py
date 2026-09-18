"""Integration tests for the FastAPI backend (Phase 3)."""

import json
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)


@pytest.fixture
def real_applicant_payload() -> dict:
    """Load a valid applicant payload from backend presets."""
    preset_file = Path("backend/presets.json")
    if preset_file.exists():
        presets = json.loads(preset_file.read_text())
        return presets["medium_risk"]
    import pandas as pd
    benchmark_path = Path("data/evaluation/test_benchmark.csv.gz")
    if benchmark_path.exists():
        df = pd.read_csv(benchmark_path, nrows=1)
    else:
        df = pd.read_csv("data/raw/application_train.csv", nrows=1)
    return df.iloc[0].to_dict()


def test_api_health_endpoint():
    """1. GET /health returns 200 with status ok."""
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_api_presets_endpoint():
    """GET /presets returns authentic dataset presets."""
    response = client.get("/presets")
    assert response.status_code == 200
    data = response.json()
    assert "low_risk" in data
    assert "medium_risk" in data
    assert "high_risk" in data


def test_api_assess_valid_applicant(real_applicant_payload):
    """2-6. POST /assess with a valid applicant returns 200 with full assessment schema."""
    response = client.post("/assess", json=real_applicant_payload)
    assert response.status_code == 200
    body = response.json()

    # 3. response contains pd
    assert "pd" in body
    assert isinstance(body["pd"], float)
    assert 0.0 <= body["pd"] <= 1.0

    # 4. response contains risk_category
    assert "risk_category" in body
    assert body["risk_category"] in {"LOW", "MEDIUM", "HIGH"}

    # 5. response contains decision
    assert "decision" in body
    assert body["decision"] in {"APPROVE", "MANUAL_REVIEW", "REJECT"}

    # 6. response contains reason_codes
    assert "reason_codes" in body
    assert isinstance(body["reason_codes"], list)
    assert len(body["reason_codes"]) > 0
    for code in body["reason_codes"]:
        assert "feature" in code
        assert "direction" in code
        assert "shap_value" in code
        assert "reason" in code
        assert code["direction"] in {"increases_risk", "decreases_risk"}

    # Model and Policy versioning
    assert "model_version" in body
    assert body["model_version"] == "xgboost_calibrated_v1"
    assert "policy" in body
    assert body["policy"]["policy_version"] == "illustrative_policy_v1"


def test_api_assess_invalid_input_returns_validation_error():
    """7. Invalid input returns a useful 422 validation error."""
    # Negative income violates gt=0 constraint
    invalid_payload = {
        "AMT_INCOME_TOTAL": -50000.0,
        "AMT_CREDIT": 100000.0,
        "NAME_CONTRACT_TYPE": "Cash loans",
        "NAME_INCOME_TYPE": "Working",
        "DAYS_EMPLOYED": -500.0,
    }
    response = client.post("/assess", json=invalid_payload)
    assert response.status_code == 422
    error_body = response.json()
    assert "detail" in error_body


def test_api_assess_missing_required_fields():
    """Missing mandatory fields returns HTTP 422."""
    response = client.post("/assess", json={"SK_ID_CURR": 100001})
    assert response.status_code == 422
    error_body = response.json()
    assert "detail" in error_body


def test_api_preserves_engine_decision_policy(real_applicant_payload):
    """8. API does not bypass or alter prediction engine decision alignment."""
    response = client.post("/assess", json=real_applicant_payload)
    assert response.status_code == 200
    data = response.json()
    pd_val = data["pd"]

    if pd_val < 0.10:
        assert data["decision"] == "APPROVE"
        assert data["risk_category"] == "LOW"
    elif pd_val < 0.20:
        assert data["decision"] == "MANUAL_REVIEW"
        assert data["risk_category"] == "MEDIUM"
    else:
        assert data["decision"] == "REJECT"
        assert data["risk_category"] == "HIGH"


def test_api_assess_manually_entered_applicant():
    """Verify API on a manually entered applicant profile not drawn from raw CSV."""
    custom_applicant = {
        "SK_ID_CURR": 999999,
        "NAME_CONTRACT_TYPE": "Cash loans",
        "AMT_INCOME_TOTAL": 350000.0,
        "AMT_CREDIT": 500000.0,
        "AMT_ANNUITY": 25000.0,
        "AMT_GOODS_PRICE": 450000.0,
        "NAME_INCOME_TYPE": "Commercial associate",
        "OCCUPATION_TYPE": "Managers",
        "ORGANIZATION_TYPE": "Business Entity Type 3",
        "DAYS_EMPLOYED": -2500.0,
        "CNT_CHILDREN": 1,
        "CNT_FAM_MEMBERS": 3.0,
        "FLAG_OWN_CAR": "Y",
        "OWN_CAR_AGE": 3.0,
        "FLAG_OWN_REALTY": "Y",
        "NAME_HOUSING_TYPE": "House / apartment",
        "NAME_TYPE_SUITE": "Unaccompanied",
        "WEEKDAY_APPR_PROCESS_START": "TUESDAY",
        "HOUR_APPR_PROCESS_START": 14,
        "REGION_POPULATION_RELATIVE": 0.025,
        "FLAG_EMP_PHONE": 1,
        "FLAG_WORK_PHONE": 1,
        "FLAG_PHONE": 0,
        "FLAG_EMAIL": 1,
        "DAYS_LAST_PHONE_CHANGE": -500.0,
        "FLAG_DOCUMENT_3": 1,
    }
    response = client.post("/assess", json=custom_applicant)
    assert response.status_code == 200
    res = response.json()
    assert res["decision"] == "APPROVE"
    assert res["risk_category"] == "LOW"
    assert 0.0 <= res["pd"] <= 1.0
    assert len(res["reason_codes"]) > 0

