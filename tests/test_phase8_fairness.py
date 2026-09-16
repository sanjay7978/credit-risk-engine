"""Automated unit and integration tests for Phase 8 Fairness & Bias Analysis Framework."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.fairness import (
    DEFAULT_THRESHOLDS,
    MIN_FAIRNESS_EVENTS,
    MIN_FAIRNESS_SAMPLES,
    FairnessAuditEngine,
    FairnessGovernanceThresholds,
    categorize_age_days,
    categorize_education_type,
    categorize_gender,
    categorize_housing_type,
    categorize_income_type,
    categorize_marital_status,
    categorize_region_rating,
    compute_binned_ece,
    compute_disparate_impact,
    compute_stratified_bootstrap_cis,
    compute_subgroup_metrics,
    create_intersectional_cohorts,
    evaluate_cohort_fairness,
    extract_observational_covariates,
    summarize_fairness_findings,
    triage_subgroup_governance,
)


# ==============================================================================
# 1. Sample and Event Guardrail Tests
# ==============================================================================

def test_sample_and_event_guards_insufficient_sample():
    """Verify cohorts with fewer than MIN_FAIRNESS_SAMPLES (N < 100) are gated."""
    n = 50  # Below 100
    y_true = np.random.binomial(1, 0.10, size=n)
    pds = np.random.uniform(0.05, 0.15, size=n)
    df = pd.DataFrame({"cohort": ["SmallGroup"] * n})

    results = evaluate_cohort_fairness(
        data_df=df,
        y_true=y_true,
        calibrated_pds=pds,
        cohort_col="cohort",
        reference_cohort="SmallGroup",
        min_samples=100,
        min_events=10,
    )

    cohort_info = results["cohorts"]["SmallGroup"]
    assert cohort_info["status"] == "INSUFFICIENT_SAMPLE"
    assert cohort_info["sample_size"] == 50
    assert cohort_info["triage_status"] == "INSUFFICIENT_DATA"
    assert "below minimum threshold" in cohort_info["reason"]


def test_sample_and_event_guards_insufficient_events():
    """Verify cohorts with fewer than MIN_FAIRNESS_EVENTS (E < 20) are gated."""
    n = 200
    y_true = np.zeros(n, dtype=int)
    y_true[0:5] = 1  # Only 5 default events (below 20)
    pds = np.random.uniform(0.02, 0.08, size=n)
    df = pd.DataFrame({"cohort": ["LowEventGroup"] * n})

    results = evaluate_cohort_fairness(
        data_df=df,
        y_true=y_true,
        calibrated_pds=pds,
        cohort_col="cohort",
        reference_cohort="LowEventGroup",
        min_samples=100,
        min_events=20,
    )

    cohort_info = results["cohorts"]["LowEventGroup"]
    assert cohort_info["status"] == "INSUFFICIENT_EVENTS"
    assert cohort_info["default_events"] == 5
    assert cohort_info["triage_status"] == "INSUFFICIENT_DATA"


# ==============================================================================
# 2. Bootstrap Confidence Intervals & Statistical Rigor Tests
# ==============================================================================

def test_bootstrap_confidence_intervals_bounds():
    """Verify stratified bootstrap CIs are bounded, non-negative, and properly ordered."""
    np.random.seed(42)
    n = 500
    y_true = np.random.binomial(1, 0.08, size=n)
    pds = np.random.beta(2, 20, size=n)  # Values in (0, 1)

    cis = compute_stratified_bootstrap_cis(
        y_true=y_true,
        calibrated_pds=pds,
        approve_threshold=0.10,
        review_threshold=0.20,
        n_bootstraps=200,
        seed=42,
    )

    for metric_name, interval in cis.items():
        assert len(interval) == 2, f"{metric_name} must have 2 bounds"
        low, high = interval
        assert 0.0 <= low <= high <= 1.0, f"{metric_name} bounds {interval} are invalid"


# ==============================================================================
# 3. Calibration Metrics Tests
# ==============================================================================

def test_calibration_ratio_calculation():
    """Verify exact calculation of Calibration Ratio (Mean PD / Observed DR)."""
    # Cohort 1: Well-calibrated (Mean PD = 0.08, DR = 0.08 -> Ratio = 1.0)
    # Cohort 2: Overpredicted (Mean PD = 0.16, DR = 0.08 -> Ratio = 2.0)
    # Cohort 3: Underpredicted (Mean PD = 0.04, DR = 0.08 -> Ratio = 0.5)
    n_each = 150
    cohorts = ["WellCalibrated"] * n_each + ["Overpredicted"] * n_each + ["Underpredicted"] * n_each

    y1 = np.zeros(n_each, dtype=int); y1[:12] = 1   # 12/150 = 0.08
    y2 = np.zeros(n_each, dtype=int); y2[:12] = 1   # 12/150 = 0.08
    y3 = np.zeros(n_each, dtype=int); y3[:12] = 1   # 12/150 = 0.08
    y_all = np.concatenate([y1, y2, y3])

    pd1 = np.full(n_each, 0.08)
    pd2 = np.full(n_each, 0.16)
    pd3 = np.full(n_each, 0.04)
    pd_all = np.concatenate([pd1, pd2, pd3])

    df = pd.DataFrame({"cohort": cohorts})

    results = evaluate_cohort_fairness(
        data_df=df,
        y_true=y_all,
        calibrated_pds=pd_all,
        cohort_col="cohort",
        reference_cohort="WellCalibrated",
        min_samples=100,
        min_events=10,
        n_bootstraps=50,
    )

    c_well = results["cohorts"]["WellCalibrated"]
    c_over = results["cohorts"]["Overpredicted"]
    c_under = results["cohorts"]["Underpredicted"]

    assert abs(c_well["calibration_ratio"] - 1.0) < 0.01
    assert abs(c_over["calibration_ratio"] - 2.0) < 0.01
    assert abs(c_under["calibration_ratio"] - 0.5) < 0.01


def test_expected_calibration_error_quantiles():
    """Verify binned ECE computation across quantiles."""
    # Perfectly calibrated case: ECE should be near 0
    y_true = np.array([0, 0, 0, 0, 1, 1, 1, 1])
    y_prob = np.array([0.05, 0.05, 0.10, 0.10, 0.90, 0.90, 0.95, 0.95])
    ece = compute_binned_ece(y_true, y_prob, n_bins=2)
    assert 0.0 <= ece <= 0.15


# ==============================================================================
# 4. Error Rate Parity Tests (FPR & FNR)
# ==============================================================================

def test_error_rate_parity_fpr_fnr():
    """Verify FPR_flagged, FPR_rejected, and FNR_approved calculations."""
    # 4 non-defaulters (Y=0): pds = [0.05, 0.15, 0.25, 0.08]
    # - flagged (> 0.10): 0.15, 0.25 -> 2/4 = 0.50
    # - rejected (> 0.20): 0.25 -> 1/4 = 0.25
    # 2 defaulters (Y=1): pds = [0.08, 0.22]
    # - approved (<= 0.10): 0.08 -> 1/2 = 0.50
    y_true = np.array([0, 0, 0, 0, 1, 1])
    pds = np.array([0.05, 0.15, 0.25, 0.08, 0.08, 0.22])
    subgroups = np.array(["GrpA"] * 6)

    m = compute_subgroup_metrics(
        y_true=y_true,
        y_pred_pds=pds,
        subgroups=subgroups,
        approve_threshold=0.10,
        review_threshold=0.20,
    )

    info = m["GrpA"]
    assert info["fpr_flagged"] == 0.50
    assert info["fpr_rejected"] == 0.25
    assert info["fnr_approved"] == 0.50


# ==============================================================================
# 5. Adverse Impact Screening & 80% Rule Heuristic Tests
# ==============================================================================

def test_adverse_impact_ratio_heuristic():
    """Verify EEOC 80% rule screening heuristic flags cohorts with AIR < 0.80."""
    subgroup_metrics = {
        "Benchmark": {"count": 200, "approve_rate": 0.80, "reject_rate": 0.10, "mean_calibrated_pd": 0.06},
        "Compliant": {"count": 200, "approve_rate": 0.72, "reject_rate": 0.12, "mean_calibrated_pd": 0.07},  # 0.72/0.80 = 0.90 >= 0.80 -> PASS
        "ReviewFlagged": {"count": 200, "approve_rate": 0.56, "reject_rate": 0.22, "mean_calibrated_pd": 0.12}, # 0.56/0.80 = 0.70 < 0.80 -> FAIL
    }

    di = compute_disparate_impact(subgroup_metrics, reference_group="Benchmark")

    assert di["Compliant"]["four_fifths_rule_pass"] is True
    assert di["Compliant"]["disparate_impact_ratio"] == 0.90

    assert di["ReviewFlagged"]["four_fifths_rule_pass"] is False
    assert di["ReviewFlagged"]["disparate_impact_ratio"] == 0.70


# ==============================================================================
# 6. Governance Triage Rubric Tests
# ==============================================================================

def test_governance_triage_rubric_pass():
    """Verify compliant cohort correctly categorized as PASS."""
    status, reasons = triage_subgroup_governance(
        status="SUFFICIENT",
        air=0.92,
        air_ci=[0.88, 0.96],
        calibration_gap=0.005,
        calibration_ratio=1.02,
        fpr_disparity_ratio=1.05,
        auc_delta=-0.01,
        subgroup_auc=0.69,
    )
    assert status == "PASS"
    assert "Meets all project-defined monitoring thresholds" in reasons[0]


def test_governance_triage_rubric_warning():
    """Verify cohort with marginal AIR (0.70 <= AIR < 0.80) categorized as WARNING."""
    status, reasons = triage_subgroup_governance(
        status="SUFFICIENT",
        air=0.75,
        air_ci=[0.70, 0.82],
        calibration_gap=0.01,
        calibration_ratio=1.05,
        fpr_disparity_ratio=1.10,
        auc_delta=-0.02,
        subgroup_auc=0.68,
    )
    assert status == "WARNING"
    assert any("Marginal adverse impact" in r for r in reasons)


def test_governance_triage_rubric_investigate():
    """Verify severe disparity (AIR < 0.70 with statistically significant CI) triggers INVESTIGATE."""
    status, reasons = triage_subgroup_governance(
        status="SUFFICIENT",
        air=0.62,
        air_ci=[0.58, 0.66],  # Upper bound strictly below 0.80
        calibration_gap=0.05,  # Pronounced gap
        calibration_ratio=1.35, # Overprediction
        fpr_disparity_ratio=1.65, # Severe FPR disparity
        auc_delta=-0.08,
        subgroup_auc=0.60,
    )
    assert status == "INVESTIGATE"
    assert len(reasons) >= 3


# ==============================================================================
# 7. Demographic Extraction & Edge Case Handling Tests
# ==============================================================================

def test_demographic_categorization_edge_cases():
    """Verify robust handling of edge cases (e.g. 'XNA' in gender, 'Unknown' in marital status)."""
    # Gender
    genders = pd.Series(["F", "M", "XNA", None, "f", "m"])
    cat_g = categorize_gender(genders)
    assert cat_g.iloc[0] == "F"
    assert cat_g.iloc[1] == "M"
    assert cat_g.iloc[2] == "XNA/Other"
    assert cat_g.iloc[4] == "F"
    assert cat_g.iloc[5] == "M"

    # Marital status
    marital = pd.Series(["Married", "Single / not married", "Unknown", "Alien Spouse"])
    cat_m = categorize_marital_status(marital)
    assert cat_m.iloc[0] == "Married"
    assert cat_m.iloc[1] == "Single / not married"
    assert cat_m.iloc[2] == "Unknown"
    assert cat_m.iloc[3] == "Unknown"

    # Region rating
    regions = pd.Series([1, 2, 3, 4, None])
    cat_r = categorize_region_rating(regions)
    assert cat_r.iloc[0] == "Region Rating 1"
    assert cat_r.iloc[1] == "Region Rating 2"
    assert cat_r.iloc[2] == "Region Rating 3"


def test_multivariate_slices_completeness():
    """Verify creation of intersectional cohorts (Age x Gender)."""
    df = pd.DataFrame({
        "DAYS_BIRTH": [-8000, -12000, -26000],
        "CODE_GENDER": ["F", "M", "F"],
    })
    inter = create_intersectional_cohorts(df)
    assert inter.iloc[0] == "< 25 - F"
    assert inter.iloc[1] == "25-34 - M"
    assert inter.iloc[2] == "65+ - F"


# ==============================================================================
# 8. Potential Contributing Factors (Observational Covariates) Tests
# ==============================================================================

def test_potential_contributing_factors_covariates():
    """Verify extraction of non-demographic covariate medians and means."""
    cov_df = pd.DataFrame({
        "employment_years": [1.0, 2.0, 3.0, 4.0, 5.0],
        "credit_to_income": [2.5, 3.0, 3.5, 4.0, 4.5],
        "AMT_INCOME_TOTAL": [100000.0, 150000.0, 200000.0, 250000.0, 300000.0],
    })
    mask = pd.Series([True, True, True, False, False])

    factors = extract_observational_covariates(cov_df, mask)

    assert "employment_years" in factors
    assert factors["employment_years"]["median"] == 2.0
    assert factors["employment_years"]["mean"] == 2.0
    assert factors["credit_to_income"]["median"] == 3.0


# ==============================================================================
# 9. Backward Compatibility Tests (Phase 5 Helpers)
# ==============================================================================

def test_backward_compatibility_phase5_helpers():
    """Verify Phase 5 helper functions in src/fairness.py continue functioning identically."""
    days = pd.Series([-9000, -14000])
    cats = categorize_age_days(days)
    assert cats.iloc[0] == "< 25"
    assert cats.iloc[1] == "35-49"

    y = np.array([0, 1])
    pd_vals = np.array([0.05, 0.25])
    subgroups = np.array(["G1", "G1"])
    metrics = compute_subgroup_metrics(y, pd_vals, subgroups)
    assert "G1" in metrics
    assert metrics["G1"]["approve_count"] == 1
    assert metrics["G1"]["reject_count"] == 1


# ==============================================================================
# 10. End-to-End Audit on Synthetic Batch
# ==============================================================================

def test_end_to_end_fairness_audit_synthetic_batch():
    """Integration test of FairnessAuditEngine on realistic synthetic credit applicants."""
    np.random.seed(42)
    n = 1200

    raw_df = pd.DataFrame({
        "DAYS_BIRTH": np.random.choice([-8000, -12000, -16000, -22000, -26000], size=n),
        "CODE_GENDER": np.random.choice(["F", "M"], size=n, p=[0.65, 0.35]),
        "NAME_FAMILY_STATUS": np.random.choice(["Married", "Single / not married", "Civil marriage"], size=n),
        "NAME_INCOME_TYPE": np.random.choice(["Working", "Commercial associate", "Pensioner"], size=n),
        "NAME_EDUCATION_TYPE": np.random.choice(["Higher education", "Secondary / secondary special"], size=n),
        "NAME_HOUSING_TYPE": np.random.choice(["House / apartment", "Rented apartment"], size=n),
        "REGION_RATING_CLIENT": np.random.choice([1, 2, 3], size=n),
    })

    cov_df = pd.DataFrame({
        "employment_years": np.random.uniform(0.5, 15.0, size=n),
        "credit_to_income": np.random.uniform(1.5, 6.0, size=n),
        "annuity_to_income": np.random.uniform(0.1, 0.4, size=n),
        "AMT_INCOME_TOTAL": np.random.uniform(80000.0, 400000.0, size=n),
        "AMT_CREDIT": np.random.uniform(200000.0, 1000000.0, size=n),
    })

    pds = np.random.beta(2, 18, size=n)
    y_true = (np.random.uniform(0, 1, size=n) < pds).astype(int)

    engine = FairnessAuditEngine(
        approve_threshold=0.10,
        review_threshold=0.20,
        min_samples=50,
        min_events=10,
        n_bootstraps=50,
    )

    audit_result = engine.run_audit(
        raw_df=raw_df,
        y_true=y_true,
        calibrated_pds=pds,
        covariates_df=cov_df,
        split_name="synthetic_test",
    )

    assert "audit_metadata" in audit_result
    assert "overall_benchmarks" in audit_result
    assert "dimensions" in audit_result
    assert "age_cohorts" in audit_result["dimensions"]
    assert "gender" in audit_result["dimensions"]
    assert "triage_summary" in audit_result

    # Generate Markdown report
    md_report = engine.generate_markdown_report(audit_result)
    assert "# Phase 8: Production Fairness & Bias Governance Audit Report" in md_report
    assert "Executive Summary & Governance Scope" in md_report
    assert "Demographic & Segmentation Scorecards" in md_report
    assert "Investigation of Potential Disparity Drivers" in md_report
