"""Underwriter review workflow: decisions recorded beside the immutable model assessment."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.database import SessionLocal
from backend.main import app
from backend.models import AssessmentAudit
from backend.reviews import classify_review_outcome

client = TestClient(app)
PRESETS = json.loads(Path("backend/presets.json").read_text())


def record_case(preset: str) -> dict:
    response = client.post("/assess", json=PRESETS[preset])
    assert response.status_code == 200
    return response.json()


def review(assessment_id: str, final_decision: str, **overrides):
    payload = {
        "final_decision": final_decision,
        "reason_category": "INCOME_VERIFIED",
        "note": "Payslips for the last three months match the stated income.",
        "reviewer": "a.underwriter",
        **overrides,
    }
    return client.post(f"/history/{assessment_id}/review", json=payload)


@pytest.mark.parametrize(
    ("model_decision", "final_decision", "expected"),
    [
        ("MANUAL_REVIEW", "APPROVE", "RESOLVED"),
        ("MANUAL_REVIEW", "REJECT", "RESOLVED"),
        ("APPROVE", "APPROVE", "CONFIRMED"),
        ("REJECT", "REJECT", "CONFIRMED"),
        ("REJECT", "APPROVE", "LOW_SIDE_OVERRIDE"),
        ("APPROVE", "REJECT", "HIGH_SIDE_OVERRIDE"),
    ],
)
def test_review_outcome_classification(model_decision, final_decision, expected):
    assert classify_review_outcome(model_decision, final_decision) == expected


def test_classification_rejects_unknown_decisions():
    with pytest.raises(ValueError):
        classify_review_outcome("APPROVE", "MANUAL_REVIEW")


def test_manual_review_case_is_resolved_and_model_record_is_unchanged():
    case = record_case("medium_risk")
    assert case["decision"] == "MANUAL_REVIEW"

    response = review(case["assessment_id"], "APPROVE")
    assert response.status_code == 201
    body = response.json()
    assert body["outcome_type"] == "RESOLVED"
    assert body["model_decision"] == "MANUAL_REVIEW"
    assert body["final_decision"] == "APPROVE"
    assert body["reviewer"] == "a.underwriter"

    detail = client.get(f"/history/{case['assessment_id']}").json()
    assert detail["decision"] == "MANUAL_REVIEW"
    assert detail["calibrated_pd"] == case["pd"]
    assert detail["review"] == body

    db = SessionLocal()
    try:
        audit = db.query(AssessmentAudit).filter_by(assessment_id=case["assessment_id"]).one()
        assert audit.decision == "MANUAL_REVIEW"
    finally:
        db.close()


def test_a_case_accepts_only_one_review():
    case = record_case("medium_risk")
    assert review(case["assessment_id"], "REJECT").status_code == 201
    second = review(case["assessment_id"], "APPROVE")
    assert second.status_code == 409
    assert client.get(f"/history/{case['assessment_id']}").json()["review"]["final_decision"] == "REJECT"


def test_overrides_are_classified_by_direction():
    reject_case = record_case("high_risk")
    approve_case = record_case("low_risk")
    assert (reject_case["decision"], approve_case["decision"]) == ("REJECT", "APPROVE")

    assert review(reject_case["assessment_id"], "APPROVE", reason_category="POLICY_EXCEPTION").json()["outcome_type"] == "LOW_SIDE_OVERRIDE"
    assert review(approve_case["assessment_id"], "REJECT", reason_category="DATA_QUALITY").json()["outcome_type"] == "HIGH_SIDE_OVERRIDE"


@pytest.mark.parametrize(
    "overrides",
    [
        {"final_decision": "MANUAL_REVIEW"},
        {"reason_category": "BECAUSE"},
        {"note": "ok"},
        {"note": "          short     "},
        {"reviewer": " "},
    ],
)
def test_invalid_reviews_are_rejected(overrides):
    case = record_case("medium_risk")
    payload = {"final_decision": "APPROVE", "reason_category": "OTHER", "note": "A sufficiently long note.", "reviewer": "a.underwriter", **overrides}
    assert client.post(f"/history/{case['assessment_id']}/review", json=payload).status_code == 422
    assert client.get(f"/history/{case['assessment_id']}").json()["review"] is None


def test_review_of_unknown_case_is_404():
    assert review("00000000-0000-0000-0000-000000000000", "APPROVE").status_code == 404


def test_pending_queue_lists_unreviewed_manual_reviews_oldest_first():
    first = record_case("medium_risk")["assessment_id"]
    second = record_case("medium_risk")["assessment_id"]
    reviewed = record_case("medium_risk")["assessment_id"]
    record_case("low_risk")
    review(reviewed, "APPROVE")

    queue = client.get("/history", params={"review_status": "pending", "sort": "oldest", "limit": 100}).json()
    ids = [item["assessment_id"] for item in queue["items"]]
    assert {item["decision"] for item in queue["items"]} == {"MANUAL_REVIEW"}
    assert reviewed not in ids
    assert ids.index(first) < ids.index(second)
    assert queue["total_count"] == len(ids)

    done = client.get("/history", params={"review_status": "reviewed", "limit": 100}).json()["items"]
    item = next(i for i in done if i["assessment_id"] == reviewed)
    assert (item["review_final_decision"], item["review_outcome_type"]) == ("APPROVE", "RESOLVED")


def test_history_rejects_unknown_filters():
    assert client.get("/history", params={"review_status": "maybe"}).status_code == 422
    assert client.get("/history", params={"sort": "sideways"}).status_code == 422


def test_summary_counts_queue_resolutions_and_overrides():
    before = client.get("/reviews/summary").json()
    manual = record_case("medium_risk")["assessment_id"]
    record_case("medium_risk")
    reject_case = record_case("high_risk")["assessment_id"]
    record_case("low_risk")
    review(manual, "REJECT", reason_category="AFFORDABILITY")
    review(reject_case, "APPROVE", reason_category="POLICY_EXCEPTION")
    after = client.get("/reviews/summary").json()

    assert after["manual_review_total"] - before["manual_review_total"] == 2
    assert after["pending"] - before["pending"] == 1
    assert after["resolved"]["REJECT"] - before["resolved"]["REJECT"] == 1
    assert after["overrides"]["low_side"] - before["overrides"]["low_side"] == 1
    assert after["automatic_decisions_total"] - before["automatic_decisions_total"] == 2
    assert after["reason_categories"]["AFFORDABILITY"] - before["reason_categories"]["AFFORDABILITY"] == 1
    overrides = after["overrides"]["low_side"] + after["overrides"]["high_side"]
    assert after["override_rate"] == round(overrides / after["automatic_decisions_total"], 4)


def test_recent_reviews_newest_first_with_case_pd():
    case = record_case("medium_risk")
    review(case["assessment_id"], "APPROVE", reviewer="b.reviewer")
    recent = client.get("/reviews", params={"limit": 5}).json()
    assert recent[0]["assessment_id"] == case["assessment_id"]
    assert recent[0]["reviewer"] == "b.reviewer"
    assert recent[0]["calibrated_pd"] == case["pd"]
