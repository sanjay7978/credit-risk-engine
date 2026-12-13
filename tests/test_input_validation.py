"""Input validation: amount caps, unknown categories, children vs household, string lengths, body size."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.main import MAX_BODY_BYTES, app
from src.validation import MAX_AMT_ANNUITY, MAX_AMT_CREDIT, MAX_AMT_GOODS_PRICE, MAX_AMT_INCOME_TOTAL

client = TestClient(app)
PRESETS = json.loads(Path("backend/presets.json").read_text())
BASE = PRESETS["medium_risk"]


def price(**changes):
    return client.post("/assess/price", json={"applicant": {**BASE, **changes}})


@pytest.mark.parametrize("name", PRESETS)
def test_every_preset_still_scores(name):
    assert price(**{k: v for k, v in PRESETS[name].items()}).status_code == 200


@pytest.mark.parametrize("field,cap", [
    ("AMT_INCOME_TOTAL", MAX_AMT_INCOME_TOTAL),
    ("AMT_CREDIT", MAX_AMT_CREDIT),
    ("AMT_ANNUITY", MAX_AMT_ANNUITY),
    ("AMT_GOODS_PRICE", MAX_AMT_GOODS_PRICE),
])
def test_amount_caps(field, cap):
    assert price(**{field: cap}).status_code == 200
    assert price(**{field: cap + 1}).status_code == 422
    assert price(**{field: 1e308}).status_code == 422


def test_days_employed_bounds_and_sentinel():
    assert price(DAYS_EMPLOYED=-20000).status_code == 200
    assert price(DAYS_EMPLOYED=-20001).status_code == 422
    assert price(DAYS_EMPLOYED=-100000).status_code == 422
    assert price(DAYS_EMPLOYED=365243).status_code == 200
    assert price(DAYS_EMPLOYED=1000).status_code == 422


@pytest.mark.parametrize("field,value", [
    ("NAME_CONTRACT_TYPE", "<script>alert(1)</script>"),
    ("NAME_INCOME_TYPE", "Astronaut"),
    ("OCCUPATION_TYPE", "Wizard"),
    ("ORGANIZATION_TYPE", "Nowhere"),
    ("NAME_HOUSING_TYPE", "Castle"),
    ("NAME_TYPE_SUITE", "Dog"),
    ("WEEKDAY_APPR_PROCESS_START", "Monday"),
])
def test_unknown_category_is_rejected_with_field_and_allowed_values(field, value):
    response = price(**{field: value})
    assert response.status_code == 422
    error = response.json()["detail"][0]
    assert error["loc"][-1] == field
    assert "allowed values include" in error["msg"]


def test_optional_categories_may_be_null():
    assert price(OCCUPATION_TYPE=None, NAME_TYPE_SUITE=None).status_code == 200


def test_unknown_category_on_every_scoring_route():
    bad = {**BASE, "NAME_CONTRACT_TYPE": "nope"}
    for path, body in [
        ("/assess", bad),
        ("/assess/batch", {"applicants": [bad]}),
        ("/assess/simulate", {"applicant": bad, "modifications": {"AMT_CREDIT": 1000}}),
        ("/assess/counterfactual", {"applicant": bad}),
        ("/assess/counteroffers", {"applicant": bad}),
        ("/assess/risk-map", {"applicant": bad}),
    ]:
        assert client.post(path, json=body).status_code == 422, path


def test_simulation_modifications_are_bounded():
    def sim(mods):
        return client.post("/assess/simulate", json={"applicant": BASE, "modifications": mods}).status_code

    assert sim({"AMT_CREDIT": 50000}) == 200
    assert sim({"AMT_CREDIT": MAX_AMT_CREDIT + 1}) == 422
    assert sim({"AMT_INCOME_TOTAL": 1e308}) == 422
    assert sim({"DAYS_EMPLOYED": -100000}) == 422
    assert sim({"DAYS_EMPLOYED": 365243}) == 200
    assert sim({"employment_years": 200}) == 422


def test_children_must_fit_in_the_household():
    assert price(CNT_CHILDREN=0, CNT_FAM_MEMBERS=1).status_code == 200
    assert price(CNT_CHILDREN=2, CNT_FAM_MEMBERS=3).status_code == 200
    assert price(CNT_CHILDREN=5, CNT_FAM_MEMBERS=1).status_code == 422
    assert price(CNT_CHILDREN=3, CNT_FAM_MEMBERS=3).status_code == 422
    assert price(CNT_CHILDREN=3, CNT_FAM_MEMBERS=None).status_code == 200


def test_overlong_strings_are_rejected(monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", "t")
    headers = {"X-Admin-Token": "t"}
    assert price(NAME_INCOME_TYPE="x" * 101).status_code == 422
    for path, body in [
        ("/mlops/promote", {"bundle_id": "b", "reason": "x" * 1001}),
        ("/mlops/rollback", {"reason": "r", "actor": "x" * 101}),
        ("/mlops/outcomes", {"assessment_id": "a" * 101, "maturity_months": 12, "performance_status": "paid"}),
    ]:
        assert client.post(path, json=body, headers=headers).status_code == 422, path
    assert client.post("/ai/guide", json={"messages": [{"role": "user", "content": "x" * 8001}]}).status_code == 422
    assert client.post("/ai/fill-form", json={"text": "x" * 1501}).status_code == 422


def test_oversized_body_is_413_with_cors_headers():
    origin = "http://localhost:5173"
    big = json.dumps({"applicant": BASE, "pad": "x" * (MAX_BODY_BYTES + 1)})
    response = client.post("/assess/price", content=big, headers={"Origin": origin, "Content-Type": "application/json"})
    assert response.status_code == 413
    assert response.headers["access-control-allow-origin"] == origin

    def chunks():  # no Content-Length: streamed
        for _ in range(3):
            yield b"x" * (MAX_BODY_BYTES // 2)

    streamed = client.post("/assess/price", content=chunks(), headers={"Origin": origin, "Content-Type": "application/json"})
    assert streamed.status_code == 413
    assert streamed.headers["access-control-allow-origin"] == origin


def test_largest_legitimate_request_fits():
    body = json.dumps({"applicants": [{**BASE, "SK_ID_CURR": i} for i in range(100)]})
    assert len(body) < MAX_BODY_BYTES // 5
