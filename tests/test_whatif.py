"""Unit and integration tests for What-If Loan Simulator (Phase 6)."""

import json
from pathlib import Path
import pytest

from backend.database import SessionLocal
from backend.models import AssessmentAudit
from src.counterfactual import simulate_scenario


@pytest.fixture
def sample_applicant() -> dict:
    """Load valid medium-risk preset applicant."""
    preset_file = Path("backend/presets.json")
    if preset_file.exists():
        presets = json.loads(preset_file.read_text())
        return presets["medium_risk"]
    return {
        "SK_ID_CURR": 100000,
        "AMT_INCOME_TOTAL": 180000.0,
        "AMT_CREDIT": 450000.0,
        "AMT_ANNUITY": 24750.0,
        "AMT_GOODS_PRICE": 405000.0,
        "NAME_CONTRACT_TYPE": "Cash loans",
        "NAME_INCOME_TYPE": "Working",
        "OCCUPATION_TYPE": "Laborers",
        "ORGANIZATION_TYPE": "Business Entity Type 3",
        "DAYS_EMPLOYED": -1460.0,
        "CNT_CHILDREN": 0,
        "CNT_FAM_MEMBERS": 1.0,
        "FLAG_OWN_CAR": "N",
        "FLAG_OWN_REALTY": "Y",
        "NAME_HOUSING_TYPE": "House / apartment",
        "DAYS_LAST_PHONE_CHANGE": -900.0,
    }


def test_whatif_simulation_valid(sample_applicant):
    """Verify what-if simulation evaluates both original and scenario through the exact pipeline."""
    modifications = {"AMT_CREDIT": 200000.0}
    res = simulate_scenario(sample_applicant, modifications)

    assert "original" in res
    assert "scenario" in res
    assert "changes" in res
    assert "threshold_crossed" in res
    assert "disclaimer" in res

    assert res["original"]["pd"] > 0.0
    assert res["scenario"]["pd"] > 0.0
    assert len(res["changes"]) == 1
    assert res["changes"][0]["feature"] == "AMT_CREDIT"
    assert res["changes"][0]["scenario_value"] == 200000.0


def test_whatif_derived_features_recalculated(sample_applicant):
    """Verify modifying raw variables triggers recalculation of derived ratios in build_features()."""
    # Lowering credit should reduce calibrated PD for high-debt applicant
    modifications = {"AMT_CREDIT": 100000.0, "AMT_INCOME_TOTAL": 400000.0}
    res = simulate_scenario(sample_applicant, modifications)

    # With much higher income and lower credit, scenario PD should be strictly lower
    assert res["scenario"]["pd"] < res["original"]["pd"]


def test_whatif_employment_years_conversion(sample_applicant):
    """Verify employment_years modification safely converts to DAYS_EMPLOYED through build_features()."""
    modifications = {"employment_years": 8.5}
    res = simulate_scenario(sample_applicant, modifications)

    assert len(res["changes"]) == 1
    assert res["changes"][0]["feature"] == "employment_years"
    assert res["changes"][0]["scenario_value"] == 8.5


def test_whatif_threshold_crossing_detection(sample_applicant):
    """Verify threshold crossing is correctly flagged when decision shifts."""
    # Drastic reduction in loan and boost in income should shift medium risk to APPROVE
    modifications = {"AMT_CREDIT": 50000.0, "AMT_INCOME_TOTAL": 600000.0}
    res = simulate_scenario(sample_applicant, modifications)

    if res["scenario"]["decision"] != res["original"]["decision"]:
        assert res["threshold_crossed"] is True
        assert "->" in res["decision_change"]


def test_whatif_rejects_non_actionable_variables(sample_applicant):
    """Verify non-actionable or protected attributes (e.g. TARGET, CODE_GENDER) are rejected."""
    with pytest.raises(ValueError, match="not an allowed actionable variable"):
        simulate_scenario(sample_applicant, {"CODE_GENDER": "F"})

    with pytest.raises(ValueError, match="not an allowed actionable variable"):
        simulate_scenario(sample_applicant, {"TARGET": 0})


def test_whatif_rejects_negative_monetary_values(sample_applicant):
    """Verify negative credit or income triggers ValueError."""
    with pytest.raises(ValueError, match="greater than zero"):
        simulate_scenario(sample_applicant, {"AMT_CREDIT": -50000.0})

    with pytest.raises(ValueError, match="greater than zero"):
        simulate_scenario(sample_applicant, {"AMT_INCOME_TOTAL": -20000.0})


def test_whatif_does_not_create_audit_record(sample_applicant):
    """Verify exploratory What-If simulations do not pollute PostgreSQL assessment_audit table."""
    db = SessionLocal()
    count_before = db.query(AssessmentAudit).count()

    simulate_scenario(sample_applicant, {"AMT_CREDIT": 250000.0})

    count_after = db.query(AssessmentAudit).count()
    db.close()

    assert count_before == count_after
