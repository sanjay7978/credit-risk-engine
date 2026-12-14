"""One bad applicant does not fail a batch: it is reported, and only the successes are committed."""

import json
from pathlib import Path

from fastapi.testclient import TestClient

import backend.routers.assess
from backend.main import app
from src.validation import DataValidationError

client = TestClient(app)
PRESETS = json.loads(Path("backend/presets.json").read_text())


def _flaky(bad_calls, error):
    real = backend.routers.assess.assess_applicant
    calls = {"n": 0}

    def wrapper(*args, **kwargs):
        index = calls["n"]
        calls["n"] += 1
        if index in bad_calls:
            raise error
        return real(*args, **kwargs)

    return wrapper


def _total():
    return client.get("/history", params={"limit": 1}).json()["total_count"]


def test_a_failing_row_is_reported_and_the_rest_are_committed(monkeypatch):
    monkeypatch.setattr(backend.routers.assess, "assess_applicant", _flaky({1}, RuntimeError("secret internal detail 4711")))
    before = _total()
    response = client.post("/assess/batch", json={"applicants": [PRESETS["low_risk"], PRESETS["medium_risk"], PRESETS["high_risk"]]})
    assert response.status_code == 200
    body = response.json()
    assert (body["total_requested"], body["total_successful"], body["total_failed"]) == (3, 2, 1)
    assert [f["index"] for f in body["failures"]] == [1]
    assert "4711" not in body["failures"][0]["message"] and "request ID" in body["failures"][0]["message"]
    assert len(body["assessments"]) == 2 and sum(body["summary"]["decision_distribution"].values()) == 2
    assert _total() == before + 2
    for assessment in body["assessments"]:
        assert client.get(f"/history/{assessment['assessment_id']}").status_code == 200


def test_validation_failures_carry_their_own_message(monkeypatch):
    monkeypatch.setattr(backend.routers.assess, "assess_applicant", _flaky({0}, DataValidationError("income is implausible")))
    body = client.post("/assess/batch", json={"applicants": [PRESETS["low_risk"], PRESETS["low_risk"]]}).json()
    assert body["total_failed"] == 1 and body["failures"] == [{"index": 0, "message": "income is implausible"}]


def test_a_batch_where_everything_fails_commits_nothing(monkeypatch):
    monkeypatch.setattr(backend.routers.assess, "assess_applicant", _flaky({0, 1}, RuntimeError("boom")))
    before = _total()
    response = client.post("/assess/batch", json={"applicants": [PRESETS["low_risk"], PRESETS["high_risk"]]})
    body = response.json()
    assert response.status_code == 200 and body["total_failed"] == 2 and body["total_successful"] == 0
    assert body["summary"]["mean_calibrated_pd"] == 0.0 and _total() == before


def test_a_clean_batch_reports_no_failures():
    body = client.post("/assess/batch", json={"applicants": [PRESETS["low_risk"]]}).json()
    assert body["total_failed"] == 0 and body["failures"] == []
