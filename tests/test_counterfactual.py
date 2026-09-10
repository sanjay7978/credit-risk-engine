"""Unit and integration tests for Counterfactual Explanation Engine (Phase 6)."""

import json
from pathlib import Path
import pytest

from backend.database import SessionLocal
from backend.models import AssessmentAudit
from src.counterfactual import NON_CAUSAL_DISCLAIMER, find_counterfactual


@pytest.fixture
def presets() -> dict:
    """Load authentic dataset presets."""
    preset_file = Path("backend/presets.json")
    if preset_file.exists():
        return json.loads(preset_file.read_text())
    return {}


def test_counterfactual_feasible_found(presets):
    """Verify counterfactual search discovers a feasible minimal scenario moving applicant to APPROVE."""
    medium = presets["medium_risk"]
    res = find_counterfactual(medium, target_decision="APPROVE")

    assert res["status"] == "scenario_found"
    assert res["counterfactual"] is not None
    assert res["counterfactual"]["decision"] == "APPROVE"
    assert res["counterfactual"]["pd"] < 0.10
    assert len(res["changes"]) > 0
    assert res["distance"] > 0.0
    assert res["disclaimer"] == NON_CAUSAL_DISCLAIMER


def test_counterfactual_already_in_target_tier(presets):
    """Verify counterfactual engine returns already_in_target_tier if applicant qualifies."""
    low = presets["low_risk"]
    res = find_counterfactual(low, target_decision="APPROVE")

    assert res["status"] == "already_in_target_tier"
    assert res["changes"] == []
    assert res["distance"] == 0.0


def test_counterfactual_deterministic(presets):
    """Verify counterfactual search is strictly deterministic across multiple executions."""
    medium = presets["medium_risk"]
    run1 = find_counterfactual(medium, target_decision="APPROVE")
    run2 = find_counterfactual(medium, target_decision="APPROVE")

    assert run1["status"] == run2["status"]
    assert run1["distance"] == run2["distance"]
    assert run1["changes"] == run2["changes"]
    assert run1["counterfactual"]["pd"] == run2["counterfactual"]["pd"]


def test_counterfactual_invalid_target_decision(presets):
    """Verify invalid target decision string raises ValueError."""
    medium = presets["medium_risk"]
    with pytest.raises(ValueError, match="Invalid target_decision"):
        find_counterfactual(medium, target_decision="UNKNOWN_TIER")


def test_counterfactual_mandatory_disclaimer_present(presets):
    """Verify mandatory non-causal disclaimer is returned in every response."""
    medium = presets["medium_risk"]
    res = find_counterfactual(medium, target_decision="APPROVE")
    assert "not a causal recommendation" in res["disclaimer"]
    assert "guarantee of approval" in res["disclaimer"]


def test_counterfactual_does_not_create_audit_record(presets):
    """Verify exploratory counterfactual search does not write to PostgreSQL audit table."""
    db = SessionLocal()
    count_before = db.query(AssessmentAudit).count()

    medium = presets["medium_risk"]
    find_counterfactual(medium, target_decision="APPROVE")

    count_after = db.query(AssessmentAudit).count()
    db.close()

    assert count_before == count_after
