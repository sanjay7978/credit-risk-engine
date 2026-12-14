"""Integration tests for the model validation reports, calibration, thresholds, and governance."""

import json
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from backend.main import app
from src.predict import assess_applicant

client = TestClient(app)


def test_test_set_calibration_report_integrity():
    """Verify test-set calibration report exists and demonstrates Brier score reduction."""
    report_path = Path("reports/validation/test_calibration_results.json")
    assert report_path.exists(), "test_calibration_results.json must exist in reports/validation"

    data = json.loads(report_path.read_text())
    assert data["split_evaluated"] == "test (untouched held-out split)"
    assert data["calibrator_refitted_on_test"] is False
    assert data["raw_xgboost"]["brier_score"] > data["calibrated_xgboost"]["brier_score"]
    assert data["brier_score_improvement_pct"] > 60.0
    # ROC-AUC must be preserved (within numerical precision)
    assert abs(data["raw_xgboost"]["roc_auc"] - data["calibrated_xgboost"]["roc_auc"]) < 1e-6


def test_threshold_analysis_report_and_policy_tiers():
    """Verify threshold analysis exists, is based on validation split, and risk tiers are monotonic."""
    report_path = Path("reports/validation/threshold_analysis.json")
    assert report_path.exists(), "threshold_analysis.json must exist in reports/validation"

    data = json.loads(report_path.read_text())
    assert "validation" in data["dataset_split_used"]
    assert len(data["threshold_sweep"]) > 5

    tiers = data["current_illustrative_policy"]
    low_rate = tiers["LOW_RISK_APPROVE"]["empirical_default_rate"]
    med_rate = tiers["MEDIUM_RISK_MANUAL_REVIEW"]["empirical_default_rate"]
    high_rate = tiers["HIGH_RISK_REJECT"]["empirical_default_rate"]

    # Monotonic escalation: Low risk < Medium risk < High risk
    assert low_rate < med_rate < high_rate
    assert low_rate < 0.08  # Lower than population average (~8.07%)
    assert high_rate > 0.20 # Significantly higher than population average


def test_error_analysis_report_and_distribution_separation():
    """Verify error analysis report exists and calibrated PD separates defaulters from non-defaulters."""
    report_path = Path("reports/validation/error_analysis.json")
    assert report_path.exists(), "error_analysis.json must exist in reports/validation"

    data = json.loads(report_path.read_text())
    assert "quadrant_counts" in data
    assert "TN_Approved_Repaid" in data["quadrant_counts"]
    assert "FN_Approved_Defaulted" in data["quadrant_counts"]
    assert "FP_Flagged_Repaid" in data["quadrant_counts"]
    assert "TP_Flagged_Defaulted" in data["quadrant_counts"]

    pd_dist = data["probability_distribution_by_class"]
    non_def_median = pd_dist["non_defaulters_target_0"]["median"]
    def_median = pd_dist["defaulters_target_1"]["median"]

    assert def_median > non_def_median


def test_model_metadata_contains_versioning():
    """Verify model_metadata.json contains explicit version and calibration metadata."""
    meta_path = Path("models/model_metadata.json")
    assert meta_path.exists()

    meta = json.loads(meta_path.read_text())
    assert meta["model_version"] == "xgboost_calibrated_v1"
    assert meta["calibration_version"] == "platt_scaling_validation_v1"
    assert meta["policy_version"] == "illustrative_policy_v1"
    assert meta["calibration_method"] == "sigmoid_platt_scaling"


def test_assess_applicant_and_api_preserve_versioning_and_policy():
    """Verify assess_applicant() and /assess endpoint continue returning version and policy info."""
    preset_file = Path("backend/presets.json")
    assert preset_file.exists()
    presets = json.loads(preset_file.read_text())
    sample = presets["low_risk"]

    # 1. Direct Python function
    res_py = assess_applicant(sample)
    assert res_py["model_version"] == "xgboost_calibrated_v1"
    assert res_py["policy"]["policy_version"] == "illustrative_policy_v2"
    assert "approve_threshold" in res_py["policy"]["thresholds"]
    assert "review_threshold" in res_py["policy"]["thresholds"]

    # 2. FastAPI endpoint
    response = client.post("/assess", json=sample)
    assert response.status_code == 200
    res_api = response.json()
    assert res_api["model_version"] == "xgboost_calibrated_v1"
    assert res_api["policy"]["policy_version"] == "illustrative_policy_v2"
    assert res_api["risk_category"] in {"LOW", "MEDIUM", "HIGH"}
    assert res_api["decision"] in {"APPROVE", "MANUAL_REVIEW", "REJECT"}
