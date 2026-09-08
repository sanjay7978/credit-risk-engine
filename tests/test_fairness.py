"""Unit tests for demographic fairness and disparate impact calculations (Phase 5)."""

import numpy as np
import pandas as pd
import pytest

from src.fairness import (
    categorize_age_days,
    compute_disparate_impact,
    compute_subgroup_metrics,
    summarize_fairness_findings,
)


def test_categorize_age_days_scalar():
    """Verify scalar conversion of DAYS_BIRTH to age cohorts."""
    # Age 20 -> < 25
    assert categorize_age_days(-20 * 365.25) == "< 25"
    # Age 30 -> 25-34
    assert categorize_age_days(-30 * 365.25) == "25-34"
    # Age 45 -> 35-49
    assert categorize_age_days(-45 * 365.25) == "35-49"
    # Age 55 -> 50-64
    assert categorize_age_days(-55 * 365.25) == "50-64"
    # Age 70 -> 65+
    assert categorize_age_days(-70 * 365.25) == "65+"


def test_categorize_age_days_series():
    """Verify vector conversion on pandas Series."""
    days = pd.Series([-8000, -12000, -16000, -22000, -26000])
    cats = categorize_age_days(days)
    assert len(cats) == 5
    assert cats.iloc[0] == "< 25"    # 8000 / 365.25 = 21.9 yrs
    assert cats.iloc[1] == "25-34"   # 12000 / 365.25 = 32.8 yrs
    assert cats.iloc[2] == "35-49"   # 16000 / 365.25 = 43.8 yrs
    assert cats.iloc[3] == "50-64"   # 22000 / 365.25 = 60.2 yrs
    assert cats.iloc[4] == "65+"     # 26000 / 365.25 = 71.2 yrs


def test_compute_subgroup_metrics():
    """Verify compute_subgroup_metrics outputs accurate rate calculations."""
    y_true = np.array([0, 0, 1, 0, 1, 0])
    pds = np.array([0.05, 0.08, 0.25, 0.15, 0.09, 0.30])
    subgroups = np.array(["GroupA", "GroupA", "GroupA", "GroupB", "GroupB", "GroupB"])

    metrics = compute_subgroup_metrics(
        y_true=y_true,
        y_pred_pds=pds,
        subgroups=subgroups,
        approve_threshold=0.10,
        review_threshold=0.20,
    )

    assert "GroupA" in metrics
    assert "GroupB" in metrics

    # GroupA: pds=[0.05, 0.08, 0.25], y=[0, 0, 1]
    # Approved: 2 (0.05, 0.08) -> approve_rate = 2/3 = 0.6667
    # Rejected: 1 (0.25) -> reject_rate = 1/3 = 0.3333
    assert metrics["GroupA"]["count"] == 3
    assert metrics["GroupA"]["approve_count"] == 2
    assert abs(metrics["GroupA"]["approve_rate"] - 0.6667) < 0.001
    assert abs(metrics["GroupA"]["reject_rate"] - 0.3333) < 0.001


def test_compute_disparate_impact_and_80pct_rule():
    """Verify disparate impact ratios and 80% rule pass/fail flags."""
    subgroup_metrics = {
        "RefGroup": {
            "count": 100,
            "approve_rate": 0.80,
            "reject_rate": 0.10,
            "mean_calibrated_pd": 0.07,
        },
        "HighPassingGroup": {
            "count": 50,
            "approve_rate": 0.72,  # 0.72 / 0.80 = 0.90 -> >= 0.80 PASS
            "reject_rate": 0.12,
            "mean_calibrated_pd": 0.08,
        },
        "AdverseImpactGroup": {
            "count": 50,
            "approve_rate": 0.50,  # 0.50 / 0.80 = 0.625 -> < 0.80 FAIL
            "reject_rate": 0.25,
            "mean_calibrated_pd": 0.14,
        },
    }

    di = compute_disparate_impact(subgroup_metrics, reference_group="RefGroup")

    assert di["HighPassingGroup"]["four_fifths_rule_pass"] is True
    assert di["HighPassingGroup"]["disparate_impact_ratio"] == 0.90

    assert di["AdverseImpactGroup"]["four_fifths_rule_pass"] is False
    assert di["AdverseImpactGroup"]["disparate_impact_ratio"] == 0.625


def test_summarize_fairness_findings():
    """Verify summarize_fairness_findings flags adversely impacted groups."""
    subgroup_metrics = {
        "Ref": {"count": 10, "approve_rate": 0.8, "reject_rate": 0.1, "mean_calibrated_pd": 0.05},
        "Grp1": {"count": 10, "approve_rate": 0.4, "reject_rate": 0.3, "mean_calibrated_pd": 0.12},
    }
    di = compute_disparate_impact(subgroup_metrics, reference_group="Ref")
    summary = summarize_fairness_findings(subgroup_metrics, di, reference_group="Ref")

    assert "Grp1" in summary["adversely_impacted_groups_under_80pct_rule"]
    assert "Ref" not in summary["adversely_impacted_groups_under_80pct_rule"]
    assert "fair_lending_disclaimer" in summary
