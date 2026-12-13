"""Hard policy rules: an impossible or clearly unaffordable application is never auto-approved."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from backend.database import SessionLocal
from backend.main import app
from backend.models import AssessmentAudit
from src.decision import DEFAULT_POLICY, apply_hard_rules, evaluate_decision, evaluate_hard_rules
from src.reason_codes import generate_principal_reasons

client = TestClient(app)
PRESETS = json.loads(Path("backend/presets.json").read_text())
LOW = PRESETS["low_risk"]


def _decide(pd_value, applicant, ood=None):
    return apply_hard_rules(evaluate_decision(pd_value), applicant, ood=ood)


def _ids(rules):
    return {r["rule_id"] for r in rules}


@pytest.mark.parametrize(
    "changes, rule_id",
    [
        ({"AMT_INCOME_TOTAL": 14_999.0}, "MIN_INCOME"),
        ({"AMT_CREDIT": 3_000_001.0}, "MAX_CREDIT"),
        ({"AMT_CREDIT": 270_000 * 25 + 1.0}, "MAX_CREDIT_TO_INCOME"),
        ({"AMT_ANNUITY": 270_000 * 1.0 + 1.0}, "MAX_ANNUITY_TO_INCOME"),
    ],
)
def test_each_rule_fires_just_past_its_limit(changes, rule_id):
    result = _decide(0.03, {**LOW, **changes})
    assert rule_id in _ids(result["policy_rules"])
    assert result["decision"] == "MANUAL_REVIEW" and result["risk_category"] == "MEDIUM"
    assert result["model_decision"] == {"decision": "APPROVE", "risk_category": "LOW"}
    assert result["pd"] == 0.03
    rule = next(r for r in result["policy_rules"] if r["rule_id"] == rule_id)
    assert set(rule) == {"rule_id", "description", "value", "limit"}


def test_ordinary_applicants_are_unaffected():
    for preset in PRESETS.values():
        base = evaluate_decision(0.03)
        result = apply_hard_rules(base, preset)
        assert result["policy_rules"] == [] and result["decision"] == base["decision"]
        assert "model_decision" not in result


def test_at_the_limit_does_not_fire():
    assert evaluate_hard_rules({**LOW, "AMT_INCOME_TOTAL": 15_000.0, "AMT_CREDIT": 375_000.0, "AMT_ANNUITY": 15_000.0}) == []


def test_reject_stays_reject_and_manual_review_stays():
    bad = {**LOW, "AMT_INCOME_TOTAL": 1.0}
    rejected = _decide(0.5, bad)
    assert rejected["decision"] == "REJECT" and rejected["risk_category"] == "HIGH"
    assert rejected["policy_rules"] and "model_decision" not in rejected
    reviewed = _decide(0.15, bad)
    assert reviewed["decision"] == "MANUAL_REVIEW" and "model_decision" not in reviewed


def test_ood_high_routes_to_manual_review():
    assert _decide(0.03, LOW, ood={"severity": "MODERATE"})["decision"] == "APPROVE"
    result = _decide(0.03, LOW, ood={"severity": "HIGH", "ood_score": 0.9})
    assert result["decision"] == "MANUAL_REVIEW" and _ids(result["policy_rules"]) == {"OOD_HIGH"}


def test_evaluate_decision_alone_is_unchanged():
    assert evaluate_decision(0.03)["decision"] == "APPROVE"
    assert "policy_rules" not in evaluate_decision(0.03)
    assert DEFAULT_POLICY.policy_version == "illustrative_policy_v2"


def _simulate(**mods):
    res = client.post("/assess/simulate", json={"applicant": LOW, "modifications": mods})
    assert res.status_code == 200, res.text
    return res.json()


def test_review_probes_never_approve_through_simulate():
    assert _simulate()["scenario"]["policy_rules"] == []
    for mods, rule in [({"AMT_ANNUITY": 270_000 * 37.0}, "MAX_ANNUITY_TO_INCOME"), ({"AMT_INCOME_TOTAL": 1.0}, "MIN_INCOME")]:
        body = _simulate(**mods)
        assert body["scenario"]["decision"] != "APPROVE"
        assert rule in _ids(body["scenario"]["policy_rules"])
        assert body["original"]["policy_rules"] == []


def test_risk_map_and_counteroffers_never_approve_rule_breakers():
    applicant = {**LOW, "AMT_INCOME_TOTAL": 20_000.0}  # credit 540k is 27x income
    assert "MAX_CREDIT_TO_INCOME" in _ids(evaluate_hard_rules(applicant))
    rmap = client.post("/assess/risk-map", json={"applicant": applicant}).json()
    for row in rmap["cells"]:
        for cell in row:
            if cell["amount"] / 20_000.0 > 25:
                assert cell["decision"] != "APPROVE"
    assert rmap["request"]["decision"] != "APPROVE"
    offers = client.post("/assess/counteroffers", json={"applicant": applicant}).json()
    for offer in offers["offers"]:
        assert offer["amount"] / 20_000.0 <= 25 and offer["decision"] == "APPROVE"


def test_counterfactual_does_not_approve_by_breaking_a_rule():
    applicant = {**PRESETS["high_risk"], "AMT_INCOME_TOTAL": 16_000.0}
    res = client.post("/assess/counterfactual", json={"applicant": applicant, "target_decision": "APPROVE"})
    assert res.status_code == 200
    cf = res.json().get("counterfactual")
    if cf:
        assert cf["decision"] != "APPROVE" or cf.get("policy_rules") == []


def test_assess_persists_policy_rules_and_history_returns_them():
    res = client.post("/assess", json={**LOW, "AMT_INCOME_TOTAL": 10_000.0, "AMT_CREDIT": 100_000.0, "AMT_ANNUITY": 5_000.0})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["decision"] != "APPROVE" and "MIN_INCOME" in _ids(body["policy_rules"])
    assert body["policy"]["policy_version"] == "illustrative_policy_v2"
    with SessionLocal() as db:
        row = db.scalars(select(AssessmentAudit).where(AssessmentAudit.assessment_id == body["assessment_id"])).one()
        assert _ids(row.policy_rules) == _ids(body["policy_rules"])
    detail = client.get(f"/history/{body['assessment_id']}").json()
    assert _ids(detail["policy_rules"]) == _ids(body["policy_rules"])

    ordinary = client.post("/assess", json=LOW).json()
    assert ordinary["policy_rules"] == []
    assert client.get(f"/history/{ordinary['assessment_id']}").json()["policy_rules"] == []


def test_migration_added_nullable_policy_rules_column():
    column = AssessmentAudit.__table__.c.policy_rules
    assert column.nullable
    with SessionLocal() as db:
        from sqlalchemy import inspect
        assert "policy_rules" in {c["name"] for c in inspect(db.get_bind()).get_columns("assessment_audit")}


def test_phone_change_is_excluded_from_stated_reasons():
    result = generate_principal_reasons([
        {"feature": "DAYS_LAST_PHONE_CHANGE", "shap_value": 0.9},
        {"feature": "employment_years", "shap_value": 0.2},
    ])
    assert [r["group"] for r in result["reasons"]] == ["employment"]
    assert "DAYS_LAST_PHONE_CHANGE" not in [f for r in result["reasons"] for f in r["features"]]
    assert result["excluded"][0]["rationale"] == "Application timing / contact metadata is not a credit reason."
