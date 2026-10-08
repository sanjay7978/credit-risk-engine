"""Risk-based pricing and counteroffers: economics, guard rails, and the recorded offer."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from src.counteroffer import find_counteroffers
from src.pricing import (
    DEFAULT_PRICING_POLICY,
    PricingPolicy,
    _terms_row,
    implied_months,
    loan_economics,
    monthly_payment,
)

client = TestClient(app)
PRESETS = json.loads(Path("backend/presets.json").read_text())
LOAN_TERMS = {"AMT_CREDIT", "AMT_ANNUITY", "AMT_GOODS_PRICE"}


def applicant(name: str) -> dict:
    preset = PRESETS[name]
    return dict(preset.get("data", preset))


# ---- Loan economics ----

def test_monthly_payment_matches_standard_amortisation():
    assert monthly_payment(100_000, 0.12, 12) == pytest.approx(8884.88, abs=0.01)
    assert monthly_payment(120_000, 0.0, 12) == pytest.approx(10_000)


def test_profit_rises_with_rate_and_falls_with_pd():
    low = loan_economics(100_000, 24, 0.15, 0.05, DEFAULT_PRICING_POLICY)["expected_profit"]
    higher_rate = loan_economics(100_000, 24, 0.25, 0.05, DEFAULT_PRICING_POLICY)["expected_profit"]
    riskier = loan_economics(100_000, 24, 0.15, 0.15, DEFAULT_PRICING_POLICY)["expected_profit"]
    assert higher_rate > low > riskier


def test_break_even_rate_rises_with_pd():
    def break_even(pd_value):
        for step in range(0, 121):
            apr = step / 200
            if loan_economics(100_000, 24, apr, pd_value, DEFAULT_PRICING_POLICY)["expected_profit"] >= 0:
                return apr
        return None

    rates = [break_even(p) for p in (0.02, 0.05, 0.10, 0.15)]
    assert all(r is not None for r in rates)
    assert rates == sorted(rates) and rates[0] < rates[-1]


def test_requested_term_is_inferred_from_the_payment():
    payment = monthly_payment(100_000, 0.18, 36)
    assert implied_months(100_000, payment, 0.18, DEFAULT_PRICING_POLICY.tenures) == 36
    # A payment that never repays the loan maps to the longest offered term.
    assert implied_months(100_000, 1.0, 0.18, DEFAULT_PRICING_POLICY.tenures) == 60


def test_pricing_policy_validates_and_marks_overrides():
    custom = DEFAULT_PRICING_POLICY.with_overrides({"lgd": 0.45, "max_apr": None})
    assert custom.lgd == 0.45 and custom.pricing_version.endswith("+custom")
    assert DEFAULT_PRICING_POLICY.with_overrides({}).pricing_version == DEFAULT_PRICING_POLICY.pricing_version
    with pytest.raises(ValueError):
        DEFAULT_PRICING_POLICY.with_overrides({"interest": 0.2})
    with pytest.raises(ValueError):
        PricingPolicy(lgd=1.5)


# ---- Counteroffers ----

def test_offer_rows_change_only_the_loan_terms():
    original = applicant("high_risk")
    row = _terms_row(original, 300_000, 9_000)
    changed = {key for key in original if row.get(key) != original.get(key)}
    assert changed <= LOAN_TERMS
    assert row["AMT_GOODS_PRICE"] <= row["AMT_CREDIT"]


def test_declined_application_gets_approvable_priced_offers():
    result = find_counteroffers(applicant("high_risk"))
    assert result["request"]["decision"] == "REJECT"
    assert result["status"] == "offers_found" and result["offers"]
    approve_threshold = result["policy"]["thresholds"]["approve_threshold"]
    amounts = [offer["amount"] for offer in result["offers"]]
    assert amounts == sorted(amounts, reverse=True), "closest to the request first"
    for offer in result["offers"]:
        assert offer["decision"] == "APPROVE" and offer["pd"] < approve_threshold
        assert offer["apr"] <= DEFAULT_PRICING_POLICY.max_apr
        assert offer["within_training_range"]
        assert offer["amount_to_payment"] <= DEFAULT_PRICING_POLICY.max_amount_to_payment
        assert offer["expected_profit"] > 0
        assert offer["amount"] <= result["request"]["amount"]
        assert offer["months"] in DEFAULT_PRICING_POLICY.tenures


def test_approved_application_gets_pricing_instead_of_offers():
    result = find_counteroffers(applicant("low_risk"))
    assert result["status"] == "already_approved" and result["offers"] == []
    suggested = result["requested_pricing"]["suggested"]
    assert suggested is not None and suggested["decision"] == "APPROVE"


# ---- API ----

def test_pricing_endpoints():
    policy = client.get("/pricing/policy")
    assert policy.status_code == 200 and policy.json()["pricing_version"] == "illustrative_pricing_v1"

    priced = client.post("/assess/price", json={"applicant": PRESETS["low_risk"]})
    assert priced.status_code == 200
    body = priced.json()
    assert body["break_even"]["apr"] <= body["suggested"]["apr"]

    custom = client.post("/assess/price", json={"applicant": PRESETS["low_risk"], "assumptions": {"target_margin": 0.10}})
    assert custom.json()["suggested"]["apr"] > body["suggested"]["apr"]
    assert custom.json()["pricing"]["pricing_version"].endswith("+custom")

    bad = client.post("/assess/price", json={"applicant": PRESETS["low_risk"], "months": 1})
    assert bad.status_code == 422


def test_counteroffer_search_endpoint():
    response = client.post("/assess/counteroffers", json={"applicant": PRESETS["high_risk"]})
    assert response.status_code == 200
    assert response.json()["status"] == "offers_found"


def test_issuing_a_counteroffer_is_recorded_once_and_reproduced_by_the_server():
    case = client.post("/assess", json=PRESETS["high_risk"]).json()
    assert case["decision"] == "REJECT"
    offer = client.post("/assess/counteroffers", json={"applicant": PRESETS["high_risk"]}).json()["offers"][0]

    issued = client.post(
        f"/history/{case['assessment_id']}/counteroffer",
        json={"amount": offer["amount"], "months": offer["months"], "issued_by": "a.underwriter", "note": "Smaller loan over 48 months."},
    )
    assert issued.status_code == 201
    record = issued.json()
    assert record["offered_decision"] == "APPROVE"
    assert record["apr"] == offer["apr"] and record["monthly_payment"] == offer["payment"]
    assert record["model_decision"] == "REJECT" and record["pricing_version"] == "illustrative_pricing_v1"

    detail = client.get(f"/history/{case['assessment_id']}").json()
    assert detail["counteroffer"]["offer_id"] == record["offer_id"]
    assert detail["decision"] == "REJECT", "the model assessment is unchanged"

    again = client.post(
        f"/history/{case['assessment_id']}/counteroffer",
        json={"amount": offer["amount"], "months": offer["months"], "issued_by": "a.underwriter"},
    )
    assert again.status_code == 409


def test_counteroffers_are_refused_when_they_do_not_qualify():
    approved = client.post("/assess", json=PRESETS["low_risk"]).json()
    declined = client.post("/assess", json=PRESETS["high_risk"]).json()
    requested = PRESETS["high_risk"]["AMT_CREDIT"] if "AMT_CREDIT" in PRESETS["high_risk"] else applicant("high_risk")["AMT_CREDIT"]

    def issue(case_id, **terms):
        return client.post(f"/history/{case_id}/counteroffer", json={"issued_by": "a.underwriter", **terms})

    assert issue(approved["assessment_id"], amount=100_000, months=24).status_code == 422
    assert issue(declined["assessment_id"], amount=requested * 2, months=24).status_code == 422
    assert issue(declined["assessment_id"], amount=requested, months=30).status_code == 422
    # The full amount over a short term is still a decline, so it cannot be issued.
    assert issue(declined["assessment_id"], amount=requested, months=12).status_code == 422
    assert issue("00000000-0000-0000-0000-000000000000", amount=1000, months=24).status_code == 404
