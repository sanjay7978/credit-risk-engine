"""Unit tests for Phase 2B decision policy engine (Criteria 1-10)."""

import math
import pytest

from src.decision import (
    DEFAULT_POLICY_VERSION,
    DecisionPolicy,
    evaluate_decision,
    validate_pd,
)


def test_criterion_1_valid_pd_accepted():
    """Criterion 1: Valid calibrated PD values are accepted without error."""
    for valid_pd in [0.0, 0.05, 0.15, 0.50, 0.99, 1.0]:
        validated = validate_pd(valid_pd)
        assert validated == pytest.approx(valid_pd)
        result = evaluate_decision(valid_pd)
        assert result["pd"] == pytest.approx(valid_pd)


def test_criterion_2_pd_between_zero_and_one():
    """Criterion 2: Valid PD must lie strictly within [0.0, 1.0]."""
    assert validate_pd(0.0) == 0.0
    assert validate_pd(1.0) == 1.0
    assert validate_pd(0.5) == 0.5


def test_criterion_3_invalid_pd_below_zero_raises():
    """Criterion 3: Invalid PD < 0 raises an appropriate error."""
    for invalid_pd in [-0.0001, -0.1, -5.0]:
        with pytest.raises(ValueError, match="between 0.0 and 1.0"):
            validate_pd(invalid_pd)
        with pytest.raises(ValueError, match="between 0.0 and 1.0"):
            evaluate_decision(invalid_pd)


def test_criterion_4_invalid_pd_above_one_raises():
    """Criterion 4: Invalid PD > 1 raises an appropriate error."""
    for invalid_pd in [1.0001, 1.5, 10.0]:
        with pytest.raises(ValueError, match="between 0.0 and 1.0"):
            validate_pd(invalid_pd)
        with pytest.raises(ValueError, match="between 0.0 and 1.0"):
            evaluate_decision(invalid_pd)


def test_criterion_5_nan_none_pd_handled_appropriately():
    """Criterion 5: NaN, None, and non-numeric PD values raise clear ValueErrors."""
    with pytest.raises(ValueError, match="cannot be None"):
        validate_pd(None)
    with pytest.raises(ValueError, match="cannot be NaN"):
        validate_pd(float("nan"))
    with pytest.raises(ValueError, match="cannot be infinite"):
        validate_pd(float("inf"))
    with pytest.raises(ValueError, match="must be a numeric value"):
        validate_pd("invalid_string")


def test_criterion_6_pd_below_0_10_produces_low_approve():
    """Criterion 6: PD below 0.10 produces risk category LOW and decision APPROVE."""
    for pd_val in [0.0, 0.01, 0.05, 0.0999]:
        result = evaluate_decision(pd_val)
        assert result["risk_category"] == "LOW"
        assert result["decision"] == "APPROVE"


def test_criterion_7_pd_between_0_10_and_0_20_produces_medium_manual_review():
    """Criterion 7: PD from 0.10 up to but excluding 0.20 produces MEDIUM and MANUAL_REVIEW."""
    for pd_val in [0.10, 0.12, 0.15, 0.1999]:
        result = evaluate_decision(pd_val)
        assert result["risk_category"] == "MEDIUM"
        assert result["decision"] == "MANUAL_REVIEW"


def test_criterion_8_pd_at_or_above_0_20_produces_high_reject():
    """Criterion 8: PD >= 0.20 produces risk category HIGH and decision REJECT."""
    for pd_val in [0.20, 0.25, 0.50, 0.95, 1.0]:
        result = evaluate_decision(pd_val)
        assert result["risk_category"] == "HIGH"
        assert result["decision"] == "REJECT"


def test_criterion_9_policy_thresholds_can_be_changed():
    """Criterion 9: Policy thresholds can be customized and alter decisions accordingly."""
    custom_policy = DecisionPolicy(
        approve_threshold=0.05,
        review_threshold=0.15,
        policy_version="custom_conservative_v1",
    )
    # At PD 0.07, default policy would APPROVE (0.07 < 0.10),
    # but custom conservative policy should require MANUAL_REVIEW (0.05 <= 0.07 < 0.15)
    result = evaluate_decision(0.07, policy=custom_policy)
    assert result["risk_category"] == "MEDIUM"
    assert result["decision"] == "MANUAL_REVIEW"
    assert result["thresholds"] == {"approve_threshold": 0.05, "review_threshold": 0.15}

    # Invalid threshold configuration (e.g. approve > review) must be caught
    with pytest.raises(ValueError, match="Invalid thresholds"):
        DecisionPolicy(approve_threshold=0.30, review_threshold=0.20)


def test_criterion_10_policy_version_is_returned():
    """Criterion 10: The policy version is explicitly returned in decision output."""
    default_result = evaluate_decision(0.12)
    assert default_result["policy_version"] == DEFAULT_POLICY_VERSION

    custom_policy = DecisionPolicy(
        approve_threshold=0.08,
        review_threshold=0.18,
        policy_version="production_pilot_v2",
    )
    custom_result = evaluate_decision(0.12, policy=custom_policy)
    assert custom_result["policy_version"] == "production_pilot_v2"
