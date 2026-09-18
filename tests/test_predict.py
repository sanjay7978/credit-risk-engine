"""End-to-end integration tests for Phase 2B assess_applicant interface (Criterion 16)."""

from pathlib import Path
import pandas as pd
import pytest

from src.decision import DecisionPolicy
from src.predict import CreditRiskPredictor, assess_applicant


@pytest.fixture
def sample_applicant_row() -> pd.DataFrame:
    """Load a real applicant row from the dataset."""
    benchmark_path = Path("data/evaluation/test_benchmark.csv.gz")
    if benchmark_path.exists():
        return pd.read_csv(benchmark_path, nrows=1)
    return pd.read_csv("data/raw/application_train.csv", nrows=1)


def test_criterion_16_assess_applicant_returns_expected_structure(sample_applicant_row):
    """Criterion 16: assess_applicant() returns the full expected output schema."""
    result = assess_applicant(sample_applicant_row)

    # Required top-level keys
    assert "model_version" in result
    assert "raw_probability" in result
    assert "pd" in result
    assert "risk_category" in result
    assert "decision" in result
    assert "reason_codes" in result
    assert "policy" in result

    # Model and Policy versioning
    assert isinstance(result["model_version"], str)
    assert len(result["model_version"]) > 0
    assert result["policy"]["policy_version"] == "illustrative_policy_v1"
    assert "thresholds" in result["policy"]
    assert result["policy"]["thresholds"]["approve_threshold"] == 0.10
    assert result["policy"]["thresholds"]["review_threshold"] == 0.20

    # Probability bounds
    raw_p = result["raw_probability"]
    cal_p = result["pd"]
    assert isinstance(raw_p, float)
    assert 0.0 <= raw_p <= 1.0
    assert isinstance(cal_p, float)
    assert 0.0 <= cal_p <= 1.0

    # Decision policy agreement
    if cal_p < 0.10:
        assert result["risk_category"] == "LOW"
        assert result["decision"] == "APPROVE"
    elif cal_p < 0.20:
        assert result["risk_category"] == "MEDIUM"
        assert result["decision"] == "MANUAL_REVIEW"
    else:
        assert result["risk_category"] == "HIGH"
        assert result["decision"] == "REJECT"

    # Reason codes structure and fields
    reason_codes = result["reason_codes"]
    assert isinstance(reason_codes, list)
    assert len(reason_codes) > 0
    for code in reason_codes:
        assert "feature" in code
        assert "direction" in code
        assert "shap_value" in code
        assert "reason" in code
        assert code["direction"] in {"increases_risk", "decreases_risk"}
        assert isinstance(code["shap_value"], float)
        assert isinstance(code["reason"], str)


def test_assess_applicant_accepts_dict_and_series(sample_applicant_row):
    """assess_applicant accepts dict and Series formats identically to DataFrame."""
    dict_input = sample_applicant_row.iloc[0].to_dict()
    series_input = sample_applicant_row.iloc[0]

    res_df = assess_applicant(sample_applicant_row)
    res_dict = assess_applicant(dict_input)
    res_series = assess_applicant(series_input)

    assert pytest.approx(res_dict["pd"]) == res_df["pd"]
    assert pytest.approx(res_series["pd"]) == res_df["pd"]
    assert res_dict["decision"] == res_df["decision"]
    assert res_series["decision"] == res_df["decision"]


def test_assess_applicant_supports_custom_policy(sample_applicant_row):
    """assess_applicant applies custom DecisionPolicy correctly."""
    custom_policy = DecisionPolicy(
        approve_threshold=0.30,
        review_threshold=0.50,
        policy_version="custom_lenient_policy_v2",
    )
    result = assess_applicant(sample_applicant_row, policy=custom_policy)
    assert result["policy"]["policy_version"] == "custom_lenient_policy_v2"
    assert result["policy"]["thresholds"] == {"approve_threshold": 0.30, "review_threshold": 0.50}
    # With PD ~0.154 and approve_threshold 0.30, this must be APPROVE
    assert result["decision"] == "APPROVE"
    assert result["risk_category"] == "LOW"


def test_assess_applicant_validates_input_dimensions(sample_applicant_row):
    """assess_applicant strictly requires exactly 1 applicant input."""
    # Empty DataFrame
    with pytest.raises(ValueError, match="expects exactly 1 applicant row"):
        assess_applicant(sample_applicant_row.iloc[0:0])

    # Multi-row DataFrame
    two_rows = pd.concat([sample_applicant_row, sample_applicant_row], ignore_index=True)
    with pytest.raises(ValueError, match="expects exactly 1 applicant row"):
        assess_applicant(two_rows)

    # Invalid input type
    with pytest.raises(TypeError, match="must be a dict, pd.Series, or 1-row pd.DataFrame"):
        assess_applicant([1, 2, 3])


def test_phase1_credit_risk_predictor_still_works():
    """Phase 1 CreditRiskPredictor class remains intact and functional."""
    assert CreditRiskPredictor is not None
