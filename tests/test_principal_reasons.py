"""Principal reasons: grouped, eligibility-filtered statements for adverse decisions."""

import json
from pathlib import Path

from fastapi.testclient import TestClient

from backend.main import app
from src.reason_codes import (
    ELIGIBLE_REASON_GROUPS,
    MAX_PRINCIPAL_REASONS,
    PRINCIPAL_REASONS_VERSION,
    generate_principal_reasons,
    reason_group_for,
)

client = TestClient(app)


def contributions(**values: float) -> list[dict]:
    return [{"feature": feature, "shap_value": value} for feature, value in values.items()]


def test_application_timing_is_never_stated_but_is_reported_as_excluded():
    result = generate_principal_reasons(contributions(
        WEEKDAY_APPR_PROCESS_START_MONDAY=0.9,
        HOUR_APPR_PROCESS_START=0.5,
        employment_years=0.2,
    ))
    assert [r["group"] for r in result["reasons"]] == ["employment"]
    assert [e["group"] for e in result["excluded"]] == ["application_timing"]
    assert result["excluded"][0]["contribution"] == 1.4
    assert "not a credit reason" in result["excluded"][0]["rationale"]


def test_one_hot_categories_and_related_inputs_become_one_reason():
    result = generate_principal_reasons(contributions(
        **{"NAME_INCOME_TYPE_Working": 0.10, "NAME_INCOME_TYPE_Pensioner": 0.05},
        AMT_REQ_CREDIT_BUREAU_QRT=0.04,
        AMT_REQ_CREDIT_BUREAU_YEAR=0.03,
    ))
    groups = {r["group"]: r for r in result["reasons"]}
    assert set(groups) == {"income_type", "enquiries"}
    assert abs(groups["income_type"]["contribution"] - 0.15) < 1e-9
    assert groups["income_type"]["features"] == ["NAME_INCOME_TYPE_Working", "NAME_INCOME_TYPE_Pensioner"]
    assert groups["income_type"]["statement"] == "Type of income"


def test_at_most_four_reasons_strongest_first_and_only_adverse_groups():
    result = generate_principal_reasons(contributions(
        credit_to_income=0.6, annuity_to_income=0.5, AMT_INCOME_TOTAL=0.4,
        AMT_CREDIT=0.3, AMT_ANNUITY=0.2, employment_years=-0.9,
    ))
    assert len(result["reasons"]) == MAX_PRINCIPAL_REASONS
    assert [r["code"] for r in result["reasons"]] == ["PR01", "PR02", "PR03", "PR04"]
    assert "employment" not in {r["group"] for r in result["reasons"]}


def test_group_contributions_net_out_before_ranking():
    # A group counts as adverse only when its features sum to a positive contribution.
    result = generate_principal_reasons(contributions(AMT_GOODS_PRICE=0.3, goods_to_credit=-0.5, AMT_CREDIT=0.1))
    assert [r["group"] for r in result["reasons"]] == ["credit_amount"]


def test_excluded_factors_below_the_weakest_stated_reason_are_not_listed():
    result = generate_principal_reasons(contributions(
        credit_to_income=0.6, annuity_to_income=0.5, AMT_INCOME_TOTAL=0.4, AMT_CREDIT=0.3,
        REGION_POPULATION_RELATIVE=0.35, FLAG_DOCUMENT_3=0.1,
    ))
    assert [e["group"] for e in result["excluded"]] == ["region"]


def test_unknown_features_are_ineligible():
    assert reason_group_for("SOME_NEW_FEATURE") == ("unmapped:SOME_NEW_FEATURE", False)
    result = generate_principal_reasons(contributions(SOME_NEW_FEATURE=0.4))
    assert result["reasons"] == []
    assert result["excluded"][0]["label"] == "SOME_NEW_FEATURE"


def test_reason_codes_are_unique_and_versioned():
    codes = [code for code, _, _ in ELIGIBLE_REASON_GROUPS.values()]
    assert len(codes) == len(set(codes))
    assert generate_principal_reasons([])["version"] == PRINCIPAL_REASONS_VERSION


def test_assessment_returns_and_records_principal_reasons():
    applicant = json.loads(Path("backend/presets.json").read_text())["high_risk"]
    response = client.post("/assess", json=applicant)
    assert response.status_code == 200
    principal = response.json()["principal_reasons"]
    assert principal["version"] == PRINCIPAL_REASONS_VERSION
    assert 1 <= len(principal["reasons"]) <= MAX_PRINCIPAL_REASONS
    stated = {r["group"] for r in principal["reasons"]}
    assert stated <= set(ELIGIBLE_REASON_GROUPS)
    contributions_desc = [r["contribution"] for r in principal["reasons"]]
    assert contributions_desc == sorted(contributions_desc, reverse=True)

    detail = client.get(f"/history/{response.json()['assessment_id']}").json()
    assert detail["principal_reasons"] == principal
