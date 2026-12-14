from fastapi.testclient import TestClient

from backend.main import app
from src.decision import DEFAULT_POLICY

client = TestClient(app)


def test_policy_has_the_documented_shape_and_default_values():
    response = client.get("/policy")
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"policy_version", "thresholds", "hard_rules", "disclaimer"}
    assert body["policy_version"] == DEFAULT_POLICY.policy_version
    assert body["thresholds"] == {"approve_threshold": DEFAULT_POLICY.approve_threshold, "review_threshold": DEFAULT_POLICY.review_threshold}
    assert body["hard_rules"] == {
        "min_annual_income": DEFAULT_POLICY.min_annual_income,
        "max_credit_to_income": DEFAULT_POLICY.max_credit_to_income,
        "max_annuity_to_income": DEFAULT_POLICY.max_annuity_to_income,
        "max_credit_amount": DEFAULT_POLICY.max_credit_amount,
    }
    assert all(isinstance(v, float) for v in {**body["thresholds"], **body["hard_rules"]}.values())
    assert isinstance(body["disclaimer"], str) and body["disclaimer"]


def test_policy_matches_the_policy_stamped_on_assessments():
    import json
    from pathlib import Path

    presets = json.loads(Path("backend/presets.json").read_text())
    assessed = client.post("/assess", json=presets["low_risk"]).json()["policy"]
    policy = client.get("/policy").json()
    assert assessed["policy_version"] == policy["policy_version"] and assessed["thresholds"] == policy["thresholds"]
