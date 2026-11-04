"""Risk map: the decision across loan amounts and terms, the closest approval, and no recording."""

import json
from pathlib import Path

import pandas as pd
from fastapi.testclient import TestClient

from backend.database import SessionLocal
from backend.main import app
from backend.models import AssessmentAudit
from src.counterfactual import batch_predict_pd_and_decision
from src.pricing import DEFAULT_PRICING_POLICY
from src.risk_map import AMOUNT_SHARES, TERMS, build_risk_map

client = TestClient(app)
PRESETS = json.loads(Path("backend/presets.json").read_text())


def applicant(name: str) -> dict:
    preset = PRESETS[name]
    return dict(preset.get("data", preset))


def all_cells(result):
    return [cell for row in result["cells"] for cell in row]


def test_grid_has_every_amount_and_term():
    result = build_risk_map(applicant("medium_risk"))
    assert result["months"] == list(TERMS)
    assert len(result["amounts"]) == len(AMOUNT_SHARES) == 23
    assert len(result["cells"]) == len(TERMS) == 12
    assert all(len(row) == 23 for row in result["cells"])
    for r, row in enumerate(result["cells"]):
        for c, cell in enumerate(row):
            assert cell["months"] == TERMS[r]
            assert cell["amount"] == result["amounts"][c]
    assert sum(result["counts"].values()) == 23 * 12


def test_cells_follow_the_policy_thresholds():
    result = build_risk_map(applicant("high_risk"))
    t = result["policy"]["thresholds"]
    for cell in all_cells(result):
        expected = "APPROVE" if cell["pd"] < t["approve_threshold"] else "MANUAL_REVIEW" if cell["pd"] < t["review_threshold"] else "REJECT"
        assert cell["decision"] == expected


def test_request_cell_matches_the_submitted_application():
    for name in PRESETS:
        data = applicant(name)
        result = build_risk_map(data)
        actual = batch_predict_pd_and_decision(pd.DataFrame([data]))[0]
        req = result["request"]
        cell = result["cells"][req["row"]][req["col"]]
        assert req["pd"] == cell["pd"] == actual["pd"]
        assert req["decision"] == cell["decision"] == actual["decision"]
        assert cell["amount"] == data["AMT_CREDIT"]


def test_long_looking_terms_are_marked_outside_training_range():
    result = build_risk_map(applicant("medium_risk"))
    req = result["request"]
    for r, row in enumerate(result["cells"]):
        for c, cell in enumerate(row):
            if (r, c) == (req["row"], req["col"]):
                continue
            ratio = cell["amount"] / cell["payment"]
            assert cell["within_training_range"] == (ratio <= DEFAULT_PRICING_POLICY.max_amount_to_payment)
    # Short terms are always in range; the 72-month row never is at the reference rate.
    assert all(c["within_training_range"] for c in result["cells"][0])
    assert not any(c["within_training_range"] for c in result["cells"][-1])


def test_closest_approval_is_approvable_in_range_and_nearest():
    result = build_risk_map(applicant("high_risk"))
    assert result["status"] == "approval_found"
    best = result["closest_approval"]
    assert best["decision"] == "APPROVE" and best["within_training_range"]
    req = result["request"]
    dist = lambda r, c: ((r - req["row"]) ** 2 + (c - req["col"]) ** 2) ** 0.5  # noqa: E731
    best_dist = dist(best["row"], best["col"])
    for r, row in enumerate(result["cells"]):
        for c, cell in enumerate(row):
            if cell["decision"] == "APPROVE" and cell["within_training_range"]:
                assert dist(r, c) >= best_dist - 1e-9


def test_approved_application_has_no_closest_approval():
    result = build_risk_map(applicant("low_risk"))
    assert result["status"] == "already_approved"
    assert result["closest_approval"] is None


def test_endpoint_returns_the_map_and_records_nothing():
    db = SessionLocal()
    try:
        before = db.query(AssessmentAudit).count()
        response = client.post("/assess/risk-map", json={"applicant": PRESETS["high_risk"]})
        after = db.query(AssessmentAudit).count()
    finally:
        db.close()
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "approval_found"
    assert len(body["cells"]) == 12
    assert before == after


def test_endpoint_rejects_bad_input():
    bad = {**applicant("high_risk"), "AMT_CREDIT": -5}
    assert client.post("/assess/risk-map", json={"applicant": bad}).status_code == 422


def test_missing_annuity_is_not_invented_on_the_request_cell():
    data = {**applicant("high_risk"), "AMT_ANNUITY": None}
    result = build_risk_map(data)
    actual = batch_predict_pd_and_decision(pd.DataFrame([data]))[0]
    req = result["request"]
    cell = result["cells"][req["row"]][req["col"]]
    assert req["payment"] is None and cell["payment"] is None
    assert cell["is_request"] and cell["pd"] == actual["pd"]
    # Every other cell has a computed payment.
    others = [c for row in result["cells"] for c in row if not c["is_request"]]
    assert len(others) == 23 * 12 - 1 and all(c["payment"] > 0 for c in others)
    response = client.post("/assess/risk-map", json={"applicant": data})
    assert response.status_code == 200, response.text
    assert response.json()["request"]["payment"] is None
