"""The PD range is recorded with each assessment, shown on the case, filterable, and never blocks scoring."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import backend.main
import backend.routers.assess
from backend.main import app
from src import uncertainty
from src.predict import assess_applicant

client = TestClient(app)
PRESETS = json.loads(Path("backend/presets.json").read_text())


def near_threshold():
    a = PRESETS["medium_risk"]
    return {**a, "AMT_CREDIT": round(a["AMT_CREDIT"] * 1.22, 2)}


def test_assess_returns_and_records_the_range_without_changing_the_decision():
    response = client.post("/assess", json=PRESETS["medium_risk"])
    assert response.status_code == 200
    body = response.json()
    u = body["uncertainty"]
    assert u["status"] == "ok" and u["range"]["low"] <= body["pd"] <= u["range"]["high"]
    plain = assess_applicant(PRESETS["medium_risk"])
    assert (body["pd"], body["decision"], body["risk_category"]) == (plain["pd"], plain["decision"], plain["risk_category"])

    detail = client.get(f"/history/{body['assessment_id']}").json()
    assert detail["uncertainty"] == u


def test_the_history_list_marks_and_filters_ambiguous_cases():
    steady = client.post("/assess", json=PRESETS["low_risk"]).json()["assessment_id"]
    shaky = client.post("/assess", json=near_threshold()).json()
    assert shaky["uncertainty"]["band_ambiguous"] is True

    everything = client.get("/history", params={"limit": 100}).json()["items"]
    by_id = {item["assessment_id"]: item for item in everything}
    assert by_id[shaky["assessment_id"]]["ambiguous"] is True and by_id[steady]["ambiguous"] is False

    only = client.get("/history", params={"ambiguous": "true", "limit": 100}).json()
    assert shaky["assessment_id"] in {i["assessment_id"] for i in only["items"]}
    assert steady not in {i["assessment_id"] for i in only["items"]}
    assert all(i["ambiguous"] for i in only["items"]) and only["total_count"] == len(only["items"])


def test_ambiguous_cases_can_be_combined_with_the_review_queue_filters():
    shaky = client.post("/assess", json={**near_threshold(), "AMT_CREDIT": round(PRESETS["medium_risk"]["AMT_CREDIT"] * 1.38, 2)}).json()
    queue = client.get("/history", params={"ambiguous": "true", "decision": "MANUAL_REVIEW", "review_status": "pending", "limit": 100}).json()
    assert shaky["decision"] == "MANUAL_REVIEW" and shaky["uncertainty"]["band_ambiguous"] is True
    assert shaky["assessment_id"] in {i["assessment_id"] for i in queue["items"]}


def test_batch_assessments_carry_the_range_too():
    response = client.post("/assess/batch", json={"applicants": [PRESETS["low_risk"], PRESETS["high_risk"]]})
    assert response.status_code == 200
    assert all(a["uncertainty"]["status"] == "ok" for a in response.json()["assessments"])


def test_the_monitoring_summary_reports_decision_stability():
    client.post("/assess", json=near_threshold())
    report = client.get("/monitoring/summary", params={"window": 200}).json()["uncertainty"]
    assert report["assessed"] >= 1 and report["ambiguous"] >= 1
    assert 0 < report["ambiguous_rate"] <= 1 and report["median_width"] is not None
    assert set(report["by_decision"]) == {"APPROVE", "MANUAL_REVIEW", "REJECT"}
    assert report["by_decision"]["REJECT"]["assessed"] >= 0


def test_turning_it_off_leaves_assessments_as_they_were(monkeypatch):
    monkeypatch.setattr(backend.routers.assess, "UNCERTAINTY_ENABLED", False)
    body = client.post("/assess", json=PRESETS["low_risk"]).json()
    assert body["uncertainty"] is None
    detail = client.get(f"/history/{body['assessment_id']}").json()
    assert detail["uncertainty"] is None
    item = next(i for i in client.get("/history", params={"limit": 20}).json()["items"] if i["assessment_id"] == body["assessment_id"])
    assert item["ambiguous"] is False


def test_an_unavailable_range_never_fails_the_assessment(monkeypatch):
    def no_profile(*args, **kwargs):
        raise uncertainty.ProfileUnavailable("no uncertainty profile at models/uncertainty/venn_abers_v1.json")

    monkeypatch.setattr(uncertainty, "load_profile", no_profile)
    response = client.post("/assess", json=PRESETS["high_risk"])
    assert response.status_code == 200
    u = response.json()["uncertainty"]
    assert u["status"] == "unavailable" and "no uncertainty profile" in u["reason"] and u["band_ambiguous"] is False
    assert response.json()["decision"] == "REJECT"
    stored = client.get(f"/history/{response.json()['assessment_id']}").json()["uncertainty"]
    assert stored["status"] == "unavailable"
    report = client.get("/monitoring/summary", params={"window": 200}).json()["uncertainty"]
    assert report["unavailable"] >= 1


def test_older_records_without_a_range_still_read_cleanly():
    import uuid

    from backend.database import SessionLocal
    from backend.main import _build_audit_record
    from src.predict import assess_applicant

    # The ledger is append-only, so an older record (written before ranges existed) is inserted
    # without one rather than edited afterwards.
    case = str(uuid.uuid4())
    result = assess_applicant(PRESETS["low_risk"])  # no uncertainty block, as before the feature
    assert "uncertainty" not in result
    with SessionLocal() as db:
        db.add(_build_audit_record(case, PRESETS["low_risk"], result))
        db.commit()
    detail = client.get(f"/history/{case}")
    assert detail.status_code == 200 and detail.json()["uncertainty"] is None
