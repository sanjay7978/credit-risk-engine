"""Guided-tour demo cases (source='tour') are readable by ID but excluded from every ledger aggregate."""

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient

from backend.database import SessionLocal
from backend.main import app
from backend.models import ReviewDecision

client = TestClient(app)
PRESETS = json.loads(Path("backend/presets.json").read_text())


def _assess(source=None, preset="high_risk"):
    response = client.post("/assess", params={"source": source} if source else None, json=PRESETS[preset])
    assert response.status_code == 200
    return response.json()["assessment_id"]


def _total(**params):
    return client.get("/history", params={"limit": 1, **params}).json()["total_count"]


def test_default_source_is_live_and_invalid_source_is_rejected():
    case = _assess()
    assert client.get(f"/history/{case}").json()["source"] == "live"
    assert client.post("/assess", params={"source": "other"}, json=PRESETS["low_risk"]).status_code == 422


def test_tour_case_is_hidden_from_history_but_readable_by_id():
    live_before, with_demo_before = _total(), _total(include_demo="true")
    case = _assess("tour")
    assert _total() == live_before
    assert _total(include_demo="true") == with_demo_before + 1
    listed = client.get("/history", params={"include_demo": "true", "q": case[:8]}).json()["items"]
    assert [i["source"] for i in listed if i["assessment_id"] == case] == ["tour"]
    assert client.get("/history", params={"q": case[:8]}).json()["items"] == []
    detail = client.get(f"/history/{case}")
    assert detail.status_code == 200 and detail.json()["source"] == "tour"


def test_tour_case_is_excluded_from_review_queue_and_summaries():
    summary_before = client.get("/reviews/summary").json()
    pending_before = _total(review_status="pending")
    monitoring_before = client.get("/monitoring/summary", params={"window": 5000}).json()
    for _ in range(3):
        _assess("tour", "medium_risk")  # MANUAL_REVIEW cases that would otherwise queue up
    assert client.get("/reviews/summary").json() == summary_before
    assert _total(review_status="pending") == pending_before
    monitoring = client.get("/monitoring/summary", params={"window": 5000}).json()
    assert monitoring["window"]["last_recorded_at"] == monitoring_before["window"]["last_recorded_at"]
    assert monitoring["decision_mix"] == monitoring_before["decision_mix"]


def test_reviews_of_tour_cases_stay_out_of_recent_reviews_and_summary():
    case = _assess("tour", "medium_risk")
    summary_before = client.get("/reviews/summary").json()
    response = client.post(f"/history/{case}/review", json={"reviewer": "demo", "final_decision": "APPROVE", "reason_category": "OTHER", "note": "Guided tour demo review."})
    assert response.status_code == 201
    assert client.get("/reviews/summary").json() == summary_before
    assert case not in [r["assessment_id"] for r in client.get("/reviews", params={"limit": 100}).json()]


def test_tour_cases_are_excluded_from_shadow_summary():
    def scored():
        live = client.get("/mlops/shadow/summary").json().get("live")
        return live["scored"] if live else 0

    before = scored()
    _assess("tour", "low_risk")
    assert scored() == before
