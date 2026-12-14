"""Shadow scoring runs after the response, on its own session, and never breaks it."""

import json
import logging
from pathlib import Path

from fastapi.testclient import TestClient

import backend.main
import backend.routers.assess
from backend.database import SessionLocal
from backend.main import app
from backend.models import ShadowScore

client = TestClient(app)
PRESETS = json.loads(Path("backend/presets.json").read_text())


def _shadow_rows(*ids):
    with SessionLocal() as db:
        return {i: db.query(ShadowScore).filter_by(assessment_id=i).count() for i in ids}


def test_assess_writes_the_shadow_row_via_a_background_task():
    case = client.post("/assess", json=PRESETS["medium_risk"]).json()["assessment_id"]
    assert _shadow_rows(case) == {case: 1}


def test_batch_writes_a_shadow_row_per_assessment():
    body = client.post("/assess/batch", json={"applicants": [PRESETS["low_risk"], PRESETS["high_risk"]]}).json()
    ids = [a["assessment_id"] for a in body["assessments"]]
    assert _shadow_rows(*ids) == {i: 1 for i in ids}


def test_scoring_is_deferred_out_of_the_request_handler(monkeypatch):
    seen = []
    monkeypatch.setattr(backend.routers.assess, "record_shadow", lambda db, assessment_id, applicant: seen.append(assessment_id))
    calls_during_handler = []
    real_add_task = backend.routers.assess.BackgroundTasks.add_task

    def spy(self, func, *args, **kwargs):
        calls_during_handler.append(list(seen))
        return real_add_task(self, func, *args, **kwargs)

    monkeypatch.setattr(backend.routers.assess.BackgroundTasks, "add_task", spy)
    case = client.post("/assess", json=PRESETS["low_risk"]).json()["assessment_id"]
    assert calls_during_handler == [[]], "nothing was scored before the task was queued"
    assert seen == [case], "and it ran afterwards"


def test_a_failing_background_task_is_logged_and_never_raises(monkeypatch, caplog):
    def explode(*_args):
        raise RuntimeError("session could not be opened")

    monkeypatch.setattr(backend.routers.assess, "record_shadow", explode)
    with caplog.at_level(logging.WARNING, logger="credit_risk.api"):
        response = client.post("/assess", json=PRESETS["low_risk"])
    assert response.status_code == 200
    assert any("Background shadow scoring failed" in r.getMessage() for r in caplog.records)
