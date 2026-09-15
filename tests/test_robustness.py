"""Automated tests for Phase 7 Robustness, Reliability, Sensitivity, and OOD Safeguards."""

from __future__ import annotations

import copy
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.decision import DecisionPolicy
from src.ood import OODDetector, load_ood_detector
from src.predict import assess_applicant
from src.robustness import (
    evaluate_batch_prediction_sensitivity,
    evaluate_edge_case_benchmarks,
    evaluate_local_prediction_sensitivity,
    evaluate_segment_robustness,
    get_edge_case_benchmarks,
    run_pipeline_failure_tests,
    test_input_boundaries_and_rejection as evaluate_input_boundaries,
)
from src.validation import DataValidationError


def test_input_boundaries_valid_and_invalid_rejected(sample_applicant_row):
    """Verify extreme valid boundary values pass, and invalid values strictly fail-closed."""
    template = sample_applicant_row.iloc[0].to_dict()
    res = evaluate_input_boundaries(template)

    # Valid cases must pass
    valid_failed = [c for c in res["valid_boundaries"] if c["status"] != "PASSED"]
    assert len(valid_failed) == 0, f"Valid boundary cases unexpectedly failed: {valid_failed}"

    # Invalid cases must be rejected
    invalid_unrejected = [c for c in res["invalid_rejections"] if c["status"] != "PASSED"]
    assert len(invalid_unrejected) == 0, f"Invalid cases were not rejected: {invalid_unrejected}"


def test_pipeline_failure_containment():
    """Verify failure injections raise typed errors and fail closed without silent approvals."""
    res = run_pipeline_failure_tests(artifacts_dir="models")
    assert res["all_passed"] is True
    assert res["tests_run"] == 3


def test_local_prediction_sensitivity_analysis(sample_applicant_row):
    """Test Local Prediction Sensitivity Analysis calculates continuous shifts and ratios."""
    template = sample_applicant_row.iloc[0].to_dict()
    res = evaluate_local_prediction_sensitivity(
        template,
        perturbations=[-0.01, 0.01],
        actionable_features=["AMT_INCOME_TOTAL"],
        artifacts_dir="models",
    )
    assert 0.0 <= res["baseline_pd"] <= 1.0
    assert res["evaluations_count"] == 2
    assert res["all_pds_valid"] is True
    assert len(res["detailed_perturbations"]) == 2
    for item in res["detailed_perturbations"]:
        assert item["feature"] == "AMT_INCOME_TOTAL"
        assert 0.0 <= item["perturbed_pd"] <= 1.0
        assert item["abs_pd_delta"] >= 0.0
        assert item["sensitivity_ratio"] >= 0.0


def test_batch_prediction_sensitivity_distribution(application_frame):
    """Test empirical sensitivity distribution generation and boundary flip metrics."""
    res = evaluate_batch_prediction_sensitivity(
        application_frame.iloc[:10],
        perturbation_pct=0.01,
        artifacts_dir="models",
    )
    assert res["cohort_size"] == 10
    dist = res["empirical_sensitivity_distribution"]
    assert "median_delta_pd" in dist
    assert "p95_delta_pd" in dist
    assert "max_delta_pd" in dist
    assert dist["median_delta_pd"] <= dist["max_delta_pd"]

    flips = res["decision_boundary_vulnerability"]
    assert "approve_boundary_10pct" in flips
    assert "review_boundary_20pct" in flips


def test_edge_case_benchmarks_pipeline_validity():
    """Verify all 8 canonical edge-case profiles evaluate with bounded PD and valid TreeSHAP."""
    benchmarks = get_edge_case_benchmarks()
    assert len(benchmarks) == 8

    results = evaluate_edge_case_benchmarks(benchmarks=benchmarks, artifacts_dir="models")
    assert len(results) == 8
    for case_name, res in results.items():
        assert res["execution_status"] == "SUCCESS", f"Edge case {case_name} failed: {res.get('error')}"
        assert res["pd_in_valid_range"] is True
        assert 0.0 <= res["calibrated_pd"] <= 1.0
        assert res["decision"] in ("APPROVE", "MANUAL_REVIEW", "REJECT")
        assert res["risk_category"] in ("LOW", "MEDIUM", "HIGH")
        assert res["reason_codes_count"] > 0


def test_guarded_segment_robustness_enforces_sample_and_event_guards():
    """Verify segment evaluation strictly guards subgroups below N >= 100 or E >= 10."""
    df = pd.DataFrame({
        "segment_col": ["Group_Large"] * 200 + ["Group_Small"] * 50 + ["Group_Zero_Events"] * 150,
    })
    y_true = np.array([1] * 20 + [0] * 180 + [1] * 5 + [0] * 45 + [0] * 150)
    pds = np.array([0.15] * 200 + [0.12] * 50 + [0.05] * 150)

    res = evaluate_segment_robustness(
        df,
        y_true,
        pds,
        segment_col="segment_col",
        min_samples=100,
        min_events=10,
    )

    subgroups = res["subgroups"]
    assert subgroups["Group_Large"]["status"] == "EVALUATED"
    assert subgroups["Group_Large"]["sample_size"] == 200
    assert subgroups["Group_Large"]["default_events"] == 20
    assert 0.0 <= subgroups["Group_Large"]["brier_score"] <= 1.0

    assert subgroups["Group_Small"]["status"] == "INSUFFICIENT_SAMPLE_SIZE"
    assert "Sample size (50) is below minimum requirement (100)" in subgroups["Group_Small"]["reason"]

    assert subgroups["Group_Zero_Events"]["status"] == "INSUFFICIENT_EVENTS"
    assert "Default event count (0) is below minimum requirement (10)" in subgroups["Group_Zero_Events"]["reason"]


def test_ood_detector_fit_assess_save_load(application_frame, tmp_path):
    """Verify Dual-Layer OOD detector fits, scores, serializes, and deserializes properly."""
    detector = OODDetector(contamination=0.05, random_seed=42)
    assert not detector.is_fitted_

    detector.fit(application_frame)
    assert detector.is_fitted_
    assert len(detector.quantile_bounds_) > 0

    # Assess single applicant
    sample = application_frame.iloc[0].to_dict()
    res = detector.assess_applicant(sample)
    assert "is_ood" in res
    assert "ood_score" in res
    assert "severity" in res
    assert "flagged_features" in res
    assert "recommended_action" in res
    assert "disclaimer" in res
    assert 0.0 <= res["ood_score"] <= 1.0
    assert res["severity"] in ("NORMAL", "MODERATE", "HIGH")

    # Save and reload
    save_path = tmp_path / "test_ood_detector.joblib"
    detector.save(save_path)
    assert save_path.exists()

    loaded = load_ood_detector(save_path)
    assert loaded.is_fitted_
    res_loaded = loaded.assess_applicant(sample)
    assert res_loaded["is_ood"] == res["is_ood"]
    assert res_loaded["ood_score"] == res["ood_score"]


def test_ood_detector_flags_extreme_synthetic_outlier(application_frame):
    """Verify extreme financial outliers trigger OOD detection."""
    detector = OODDetector(contamination=0.05, random_seed=42)
    detector.fit(application_frame)

    outlier_sample = application_frame.iloc[0].to_dict()
    outlier_sample["AMT_INCOME_TOTAL"] = 100_000_000.0  # 100 Million
    outlier_sample["AMT_CREDIT"] = 50_000_000.0

    res = detector.assess_applicant(outlier_sample)
    assert res["is_ood"] is True
    assert res["severity"] in ("MODERATE", "HIGH")
    assert len(res["flagged_features"]) > 0


def test_assess_applicant_with_optional_ood(sample_applicant_row):
    """Verify assess_applicant integrates OOD assessment when enable_ood=True."""
    # When disabled (default Phase 2B behavior)
    res_default = assess_applicant(sample_applicant_row, enable_ood=False)
    assert "ood_assessment" not in res_default
    assert "pd" in res_default
    assert "decision" in res_default

    # When enabled (Phase 7 safeguard)
    res_ood = assess_applicant(
        sample_applicant_row,
        enable_ood=True,
        ood_detector_path="models/ood_detector.joblib",
    )
    assert "ood_assessment" in res_ood
    ood = res_ood["ood_assessment"]
    assert "is_ood" in ood
    assert "ood_score" in ood
    assert "severity" in ood
    assert "recommended_action" in ood
    assert "disclaimer" in ood
