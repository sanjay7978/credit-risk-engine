"""Unit tests for Phase 2B reason codes layer (Criteria 11-15)."""

import pytest

from src.reason_codes import (
    FEATURE_REASON_TEMPLATES,
    GENERIC_TEMPLATES,
    create_reason_code,
    generate_reason_codes,
)


def test_criterion_11_positive_shap_produces_increases_risk():
    """Criterion 11: Positive SHAP contribution produces direction increases_risk."""
    code = create_reason_code("AMT_ANNUITY", 0.185)
    assert code["direction"] == "increases_risk"
    assert code["shap_value"] == 0.185


def test_criterion_12_negative_shap_produces_decreases_risk():
    """Criterion 12: Negative SHAP contribution produces direction decreases_risk."""
    code = create_reason_code("employment_years", -0.421)
    assert code["direction"] == "decreases_risk"
    assert code["shap_value"] == -0.421


def test_criterion_13_reason_codes_preserve_actual_shap_value():
    """Criterion 13: Reason codes preserve the exact numerical SHAP value."""
    test_values = [0.001234, -0.987654, 1.45, -0.0001]
    for val in test_values:
        code = create_reason_code("AMT_CREDIT", val)
        assert code["shap_value"] == pytest.approx(val)
        assert isinstance(code["shap_value"], float)


def test_criterion_14_unmapped_features_receive_safe_generic_explanation():
    """Criterion 14: Unmapped features receive safe generic explanations without failure."""
    # Positive unmapped
    code_pos = create_reason_code("UNKNOWN_CUSTOM_FEATURE_XYZ", 0.35)
    assert code_pos["direction"] == "increases_risk"
    assert code_pos["reason"] == GENERIC_TEMPLATES["increases_risk"]
    assert "caused" not in code_pos["reason"].lower()

    # Negative unmapped
    code_neg = create_reason_code("SOME_OTHER_NOVEL_FEATURE", -0.22)
    assert code_neg["direction"] == "decreases_risk"
    assert code_neg["reason"] == GENERIC_TEMPLATES["decreases_risk"]
    assert "caused" not in code_neg["reason"].lower()


def test_criterion_15_top_n_contributors_configurable():
    """Criterion 15: Return top N positive and negative contributors and make N configurable."""
    increases_risk = [
        {"feature": "feature_p1", "shap_value": 0.50},
        {"feature": "feature_p2", "shap_value": 0.30},
        {"feature": "feature_p3", "shap_value": 0.20},
        {"feature": "feature_p4", "shap_value": 0.10},
    ]
    decreases_risk = [
        {"feature": "feature_n1", "shap_value": -0.60},
        {"feature": "feature_n2", "shap_value": -0.40},
        {"feature": "feature_n3", "shap_value": -0.25},
        {"feature": "feature_n4", "shap_value": -0.05},
    ]

    # Test top_n = 2: exactly 2 positive + 2 negative = 4 reason codes
    codes_top2 = generate_reason_codes(increases_risk, decreases_risk, top_n=2)
    assert len(codes_top2) == 4
    pos_codes = [c for c in codes_top2 if c["direction"] == "increases_risk"]
    neg_codes = [c for c in codes_top2 if c["direction"] == "decreases_risk"]
    assert len(pos_codes) == 2
    assert len(neg_codes) == 2
    assert [c["feature"] for c in pos_codes] == ["feature_p1", "feature_p2"]
    assert [c["feature"] for c in neg_codes] == ["feature_n1", "feature_n2"]

    # Test top_n = 1: 1 positive + 1 negative = 2 reason codes
    codes_top1 = generate_reason_codes(increases_risk, decreases_risk, top_n=1)
    assert len(codes_top1) == 2
    assert codes_top1[0]["feature"] == "feature_p1"
    assert codes_top1[1]["feature"] == "feature_n1"

    # Invalid top_n raises ValueError
    with pytest.raises(ValueError, match="top_n must be >= 1"):
        generate_reason_codes(increases_risk, decreases_risk, top_n=0)


def test_reason_codes_language_strictly_non_causal():
    """Reason codes must never claim causality (e.g. 'caused default')."""
    for feature, directions in FEATURE_REASON_TEMPLATES.items():
        for direction, template in directions.items():
            lower = template.lower()
            assert "caused" not in lower
            assert "will default" not in lower
            assert "guarantees" not in lower
            assert ("contributed to" in lower or "reduced" in lower or "associated" in lower)
