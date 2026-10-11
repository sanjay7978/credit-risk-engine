"""Robustness, sensitivity, edge-case, and segment evaluation engine (Phase 7).

This module provides tools to stress-test and evaluate the production credit risk engine:
1. Input boundary and constraint rejection testing.
2. Local prediction sensitivity analysis and empirical sensitivity distributions.
3. Decision-boundary vulnerability and flip rate analysis.
4. Edge-case benchmark suite execution across canonical stress profiles.
5. Guarded segment-level calibration and discrimination evaluation (with N >= 100 and E >= 10 sample guards).
6. Pipeline failure containment testing.
"""

from __future__ import annotations

import copy
import math
from typing import Any

# pyrefly: ignore [missing-import]
import numpy as np
import pandas as pd
from sklearn.metrics import brier_score_loss, precision_recall_curve, roc_auc_score, auc

from src.decision import DecisionPolicy, evaluate_decision
from src.features import build_features_for
from src.predict import assess_applicant, load_engine_artifacts
from src.validation import DataValidationError, validate_application_data

MIN_SEGMENT_SAMPLES = 100
MIN_SEGMENT_EVENTS = 10


# ==============================================================================
# 1. Input Robustness & Boundary Validation
# ==============================================================================

def test_input_boundaries_and_rejection(applicant_template: dict[str, Any]) -> dict[str, Any]:
    """Test valid extreme boundary values and confirm invalid inputs are strictly rejected."""
    results = {"valid_boundaries": [], "invalid_rejections": []}

    # A. Valid Extreme Boundaries (must pass validation)
    valid_test_cases = [
        ("minimum_positive_income", {"AMT_INCOME_TOTAL": 1.0}),
        ("minimum_positive_credit", {"AMT_CREDIT": 1.0}),
        ("zero_annuity", {"AMT_ANNUITY": 0.0}),
        ("zero_employment_days", {"DAYS_EMPLOYED": 0.0}),
        ("pensioner_sentinel_days", {"DAYS_EMPLOYED": 365243.0, "NAME_INCOME_TYPE": "Pensioner"}),
        ("zero_phone_change_days", {"DAYS_LAST_PHONE_CHANGE": 0.0}),
        ("zero_children", {"CNT_CHILDREN": 0}),
        ("minimum_family_size", {"CNT_FAM_MEMBERS": 1.0}),
        ("large_family_size", {"CNT_FAM_MEMBERS": 15.0, "CNT_CHILDREN": 12}),
        ("unseen_occupation_category", {"OCCUPATION_TYPE": "Quantum Biohacker"}),
        ("unseen_income_category", {"NAME_INCOME_TYPE": "Digital Nomad"}),
    ]

    for name, overrides in valid_test_cases:
        sample = copy.deepcopy(applicant_template)
        sample.update(overrides)
        df_sample = pd.DataFrame([sample])
        try:
            validate_application_data(df_sample, require_target=False)
            results["valid_boundaries"].append({
                "case": name,
                "status": "PASSED",
                "details": f"Successfully validated boundary overrides: {list(overrides.keys())}",
            })
        except Exception as exc:
            results["valid_boundaries"].append({
                "case": name,
                "status": "FAILED",
                "details": f"Unexpected validation failure: {exc}",
            })

    # B. Invalid Inputs (MUST raise DataValidationError)
    invalid_test_cases = [
        ("negative_income", {"AMT_INCOME_TOTAL": -5000.0}),
        ("zero_income", {"AMT_INCOME_TOTAL": 0.0}),
        ("negative_credit", {"AMT_CREDIT": -10000.0}),
        ("zero_credit", {"AMT_CREDIT": 0.0}),
        ("negative_annuity", {"AMT_ANNUITY": -500.0}),
        ("negative_children", {"CNT_CHILDREN": -1}),
        ("future_phone_change", {"DAYS_LAST_PHONE_CHANGE": 30.0}),
        ("positive_non_sentinel_employment", {"DAYS_EMPLOYED": 150.0}),
        ("invalid_document_flag", {"FLAG_DOCUMENT_3": 5}),
    ]

    for name, overrides in invalid_test_cases:
        sample = copy.deepcopy(applicant_template)
        sample.update(overrides)
        df_sample = pd.DataFrame([sample])
        try:
            validate_application_data(df_sample, require_target=False)
            results["invalid_rejections"].append({
                "case": name,
                "status": "FAILED",
                "details": f"Expected DataValidationError was NOT raised for overrides: {overrides}",
            })
        except DataValidationError as exc:
            results["invalid_rejections"].append({
                "case": name,
                "status": "PASSED",
                "details": f"Correctly rejected with DataValidationError: {exc}",
            })
        except Exception as exc:
            results["invalid_rejections"].append({
                "case": name,
                "status": "FAILED",
                "details": f"Raised unexpected exception type ({type(exc).__name__}) instead of DataValidationError: {exc}",
            })

    return results


# ==============================================================================
# 2. Local Prediction Sensitivity & Empirical Distribution Analysis
# ==============================================================================

def evaluate_local_prediction_sensitivity(
    applicant_data: dict[str, Any] | pd.Series,
    *,
    perturbations: list[float] | None = None,
    actionable_features: list[str] | None = None,
    artifacts_dir: str = "models",
) -> dict[str, Any]:
    """Evaluate local empirical sensitivity of calibrated PD to controlled feature variations."""
    if perturbations is None:
        perturbations = [-0.05, -0.02, -0.01, -0.005, 0.005, 0.01, 0.02, 0.05]
    if actionable_features is None:
        actionable_features = ["AMT_INCOME_TOTAL", "AMT_CREDIT", "AMT_ANNUITY"]

    orig_dict = applicant_data.to_dict() if isinstance(applicant_data, pd.Series) else copy.deepcopy(applicant_data)
    baseline_res = assess_applicant(orig_dict, artifacts_dir=artifacts_dir)
    baseline_pd = float(baseline_res["pd"])
    baseline_decision = baseline_res["decision"]

    sensitivity_items = []
    pd_deltas = []
    decision_flips = 0

    for feat in actionable_features:
        orig_val = orig_dict.get(feat)
        if orig_val is None or not isinstance(orig_val, (int, float)) or orig_val <= 0:
            continue

        for delta_pct in perturbations:
            new_val = round(orig_val * (1.0 + delta_pct), 2)
            if new_val <= 0:
                continue

            perturbed_dict = copy.deepcopy(orig_dict)
            perturbed_dict[feat] = new_val

            try:
                perturbed_res = assess_applicant(perturbed_dict, artifacts_dir=artifacts_dir)
                pert_pd = float(perturbed_res["pd"])
                pert_decision = perturbed_res["decision"]
                abs_delta = abs(pert_pd - baseline_pd)
                pd_deltas.append(abs_delta)

                norm_feature_delta = abs(delta_pct)
                sensitivity_ratio = round(abs_delta / norm_feature_delta, 4) if norm_feature_delta > 0 else 0.0

                flipped = pert_decision != baseline_decision
                if flipped:
                    decision_flips += 1

                sensitivity_items.append({
                    "feature": feat,
                    "original_value": orig_val,
                    "delta_pct": delta_pct,
                    "perturbed_value": new_val,
                    "baseline_pd": round(baseline_pd, 4),
                    "perturbed_pd": round(pert_pd, 4),
                    "abs_pd_delta": round(abs_delta, 4),
                    "sensitivity_ratio": sensitivity_ratio,
                    "decision_flipped": flipped,
                    "perturbed_decision": pert_decision,
                    "pd_valid": 0.0 <= pert_pd <= 1.0,
                })
            except Exception as exc:
                sensitivity_items.append({
                    "feature": feat,
                    "delta_pct": delta_pct,
                    "error": str(exc),
                    "pd_valid": False,
                })

    max_delta = max(pd_deltas) if pd_deltas else 0.0
    mean_delta = float(np.mean(pd_deltas)) if pd_deltas else 0.0
    median_delta = float(np.median(pd_deltas)) if pd_deltas else 0.0

    return {
        "baseline_pd": round(baseline_pd, 4),
        "baseline_decision": baseline_decision,
        "evaluations_count": len(sensitivity_items),
        "max_pd_delta": round(max_delta, 4),
        "mean_pd_delta": round(mean_delta, 4),
        "median_pd_delta": round(median_delta, 4),
        "decision_flips_count": decision_flips,
        "all_pds_valid": all(item.get("pd_valid", False) for item in sensitivity_items),
        "detailed_perturbations": sensitivity_items,
    }


def evaluate_batch_prediction_sensitivity(
    test_sample_df: pd.DataFrame,
    *,
    perturbation_pct: float = 0.01,
    artifacts_dir: str = "models",
    boundary_window: float = 0.01,
    policy: DecisionPolicy | None = None,
) -> dict[str, Any]:
    """Evaluate empirical sensitivity distribution and boundary flip rates across a sample cohort."""
    artifacts = load_engine_artifacts(artifacts_dir)
    features_df = build_features_for(artifacts.feature_pipeline_version, test_sample_df).loc[:, artifacts.feature_columns]
    X_mat = artifacts.preprocessor.transform(features_df)
    raw_p = artifacts.model.predict_proba(X_mat)[:, 1]
    baseline_pds = artifacts.calibrator.predict_proba(raw_p)

    target_features = ["AMT_INCOME_TOTAL", "AMT_CREDIT", "AMT_ANNUITY"]
    all_abs_deltas: list[float] = []
    applicant_max_deltas: list[float] = []

    # Boundary vulnerability counters
    boundary_candidates_10 = 0
    boundary_flips_10 = 0
    boundary_candidates_20 = 0
    boundary_flips_20 = 0

    pol = policy or DecisionPolicy()
    t_app = pol.approve_threshold
    t_rev = pol.review_threshold

    for i in range(len(test_sample_df)):
        orig_row = test_sample_df.iloc[i].to_dict()
        b_pd = float(baseline_pds[i])
        b_dec = evaluate_decision(b_pd, policy=pol)["decision"]

        # Track boundary applicants
        near_10 = abs(b_pd - t_app) <= boundary_window
        near_20 = abs(b_pd - t_rev) <= boundary_window
        if near_10:
            boundary_candidates_10 += 1
        if near_20:
            boundary_candidates_20 += 1

        row_deltas: list[float] = []

        for feat in target_features:
            val = orig_row.get(feat)
            if val is None or not isinstance(val, (int, float)) or val <= 0:
                continue

            for sign in [1.0, -1.0]:
                pert_val = val * (1.0 + sign * perturbation_pct)
                pert_row = copy.deepcopy(orig_row)
                pert_row[feat] = pert_val

                try:
                    pert_feat = build_features_for(artifacts.feature_pipeline_version, pd.DataFrame([pert_row])).loc[:, artifacts.feature_columns]
                    pert_mat = artifacts.preprocessor.transform(pert_feat)
                    p_raw = artifacts.model.predict_proba(pert_mat)[:, 1][0]
                    p_cal = float(artifacts.calibrator.predict_proba(np.array([p_raw]))[0])

                    delta = abs(p_cal - b_pd)
                    all_abs_deltas.append(delta)
                    row_deltas.append(delta)

                    p_dec = evaluate_decision(p_cal, policy=pol)["decision"]
                    if p_dec != b_dec:
                        if near_10:
                            boundary_flips_10 += 1
                        if near_20:
                            boundary_flips_20 += 1
                except Exception:
                    continue

        if row_deltas:
            applicant_max_deltas.append(max(row_deltas))

    deltas_arr = np.asarray(all_abs_deltas)
    max_deltas_arr = np.asarray(applicant_max_deltas)

    p95_val = float(np.percentile(max_deltas_arr, 95)) if len(max_deltas_arr) > 0 else 0.0
    outlier_count = int(np.sum(max_deltas_arr > p95_val)) if len(max_deltas_arr) > 0 else 0

    return {
        "cohort_size": len(test_sample_df),
        "perturbation_tested_pct": perturbation_pct * 100.0,
        "total_perturbations_evaluated": len(all_abs_deltas),
        "empirical_sensitivity_distribution": {
            "median_delta_pd": round(float(np.median(deltas_arr)), 5) if len(deltas_arr) > 0 else 0.0,
            "mean_delta_pd": round(float(np.mean(deltas_arr)), 5) if len(deltas_arr) > 0 else 0.0,
            "p75_delta_pd": round(float(np.percentile(deltas_arr, 75)), 5) if len(deltas_arr) > 0 else 0.0,
            "p90_delta_pd": round(float(np.percentile(deltas_arr, 90)), 5) if len(deltas_arr) > 0 else 0.0,
            "p95_delta_pd": round(float(np.percentile(deltas_arr, 95)), 5) if len(deltas_arr) > 0 else 0.0,
            "max_delta_pd": round(float(np.max(deltas_arr)), 5) if len(deltas_arr) > 0 else 0.0,
        },
        "per_applicant_max_sensitivity": {
            "median": round(float(np.median(max_deltas_arr)), 5) if len(max_deltas_arr) > 0 else 0.0,
            "p95": round(p95_val, 5),
            "maximum": round(float(np.max(max_deltas_arr)), 5) if len(max_deltas_arr) > 0 else 0.0,
            "outlier_cases_above_p95": outlier_count,
        },
        "decision_boundary_vulnerability": {
            "approve_boundary_10pct": {
                "candidates_in_window": boundary_candidates_10,
                "flips_observed": boundary_flips_10,
                "flip_rate": round(boundary_flips_10 / max(1, boundary_candidates_10 * 6), 4),
            },
            "review_boundary_20pct": {
                "candidates_in_window": boundary_candidates_20,
                "flips_observed": boundary_flips_20,
                "flip_rate": round(boundary_flips_20 / max(1, boundary_candidates_20 * 6), 4),
            },
        },
    }


# ==============================================================================
# 3. Edge-Case Benchmark Suite
# ==============================================================================

def get_edge_case_benchmarks() -> dict[str, dict[str, Any]]:
    """Return realistic, canonical edge-case applicant profiles for stress evaluation."""
    return {
        "ultra_prime": {
            "description": "High income, low credit, long tenure, zero inquiries, pristine assets",
            "data": {
                "SK_ID_CURR": 900001,
                "NAME_CONTRACT_TYPE": "Cash loans",
                "AMT_INCOME_TOTAL": 500000.0,
                "AMT_CREDIT": 150000.0,
                "AMT_ANNUITY": 8000.0,
                "AMT_GOODS_PRICE": 150000.0,
                "NAME_INCOME_TYPE": "State servant",
                "OCCUPATION_TYPE": "Managers",
                "ORGANIZATION_TYPE": "Government",
                "DAYS_EMPLOYED": -4383.0,  # 12 years
                "CNT_CHILDREN": 0,
                "CNT_FAM_MEMBERS": 2.0,
                "FLAG_OWN_CAR": "Y",
                "OWN_CAR_AGE": 3.0,
                "FLAG_OWN_REALTY": "Y",
                "NAME_HOUSING_TYPE": "House / apartment",
                "NAME_TYPE_SUITE": "Unaccompanied",
                "WEEKDAY_APPR_PROCESS_START": "MONDAY",
                "HOUR_APPR_PROCESS_START": 10,
                "REGION_POPULATION_RELATIVE": 0.035,
                "FLAG_EMP_PHONE": 1,
                "FLAG_WORK_PHONE": 0,
                "FLAG_PHONE": 1,
                "FLAG_EMAIL": 1,
                "DAYS_LAST_PHONE_CHANGE": -2000.0,
                "FLAG_DOCUMENT_2": 0, "FLAG_DOCUMENT_3": 1, "FLAG_DOCUMENT_4": 0,
                "FLAG_DOCUMENT_5": 0, "FLAG_DOCUMENT_6": 0, "FLAG_DOCUMENT_7": 0,
                "FLAG_DOCUMENT_8": 0, "FLAG_DOCUMENT_9": 0, "FLAG_DOCUMENT_10": 0,
                "FLAG_DOCUMENT_11": 0, "FLAG_DOCUMENT_12": 0, "FLAG_DOCUMENT_13": 0,
                "FLAG_DOCUMENT_14": 0, "FLAG_DOCUMENT_15": 0, "FLAG_DOCUMENT_16": 0,
                "FLAG_DOCUMENT_17": 0, "FLAG_DOCUMENT_18": 0, "FLAG_DOCUMENT_19": 0,
                "FLAG_DOCUMENT_20": 0, "FLAG_DOCUMENT_21": 0,
                "AMT_REQ_CREDIT_BUREAU_HOUR": 0.0, "AMT_REQ_CREDIT_BUREAU_DAY": 0.0,
                "AMT_REQ_CREDIT_BUREAU_WEEK": 0.0, "AMT_REQ_CREDIT_BUREAU_MON": 0.0,
                "AMT_REQ_CREDIT_BUREAU_QRT": 0.0, "AMT_REQ_CREDIT_BUREAU_YEAR": 0.0,
            },
        },
        "deep_subprime": {
            "description": "Low income, high credit demand, 100% debt-to-income annuity, 10 recent bureau inquiries",
            "data": {
                "SK_ID_CURR": 900002,
                "NAME_CONTRACT_TYPE": "Cash loans",
                "AMT_INCOME_TOTAL": 45000.0,
                "AMT_CREDIT": 800000.0,
                "AMT_ANNUITY": 45000.0,
                "AMT_GOODS_PRICE": 700000.0,
                "NAME_INCOME_TYPE": "Working",
                "OCCUPATION_TYPE": "Low-skill Laborers",
                "ORGANIZATION_TYPE": "Self-employed",
                "DAYS_EMPLOYED": -180.0,  # 6 months
                "CNT_CHILDREN": 3,
                "CNT_FAM_MEMBERS": 5.0,
                "FLAG_OWN_CAR": "N",
                "OWN_CAR_AGE": None,
                "FLAG_OWN_REALTY": "N",
                "NAME_HOUSING_TYPE": "Rented apartment",
                "NAME_TYPE_SUITE": "Unaccompanied",
                "WEEKDAY_APPR_PROCESS_START": "FRIDAY",
                "HOUR_APPR_PROCESS_START": 18,
                "REGION_POPULATION_RELATIVE": 0.005,
                "FLAG_EMP_PHONE": 1,
                "FLAG_WORK_PHONE": 1,
                "FLAG_PHONE": 0,
                "FLAG_EMAIL": 0,
                "DAYS_LAST_PHONE_CHANGE": -10.0,
                "FLAG_DOCUMENT_2": 0, "FLAG_DOCUMENT_3": 1, "FLAG_DOCUMENT_4": 0,
                "FLAG_DOCUMENT_5": 0, "FLAG_DOCUMENT_6": 0, "FLAG_DOCUMENT_7": 0,
                "FLAG_DOCUMENT_8": 0, "FLAG_DOCUMENT_9": 0, "FLAG_DOCUMENT_10": 0,
                "FLAG_DOCUMENT_11": 0, "FLAG_DOCUMENT_12": 0, "FLAG_DOCUMENT_13": 0,
                "FLAG_DOCUMENT_14": 0, "FLAG_DOCUMENT_15": 0, "FLAG_DOCUMENT_16": 0,
                "FLAG_DOCUMENT_17": 0, "FLAG_DOCUMENT_18": 0, "FLAG_DOCUMENT_19": 0,
                "FLAG_DOCUMENT_20": 0, "FLAG_DOCUMENT_21": 0,
                "AMT_REQ_CREDIT_BUREAU_HOUR": 2.0, "AMT_REQ_CREDIT_BUREAU_DAY": 2.0,
                "AMT_REQ_CREDIT_BUREAU_WEEK": 2.0, "AMT_REQ_CREDIT_BUREAU_MON": 4.0,
                "AMT_REQ_CREDIT_BUREAU_QRT": 5.0, "AMT_REQ_CREDIT_BUREAU_YEAR": 10.0,
            },
        },
        "pensioner_sentinel": {
            "description": "Pensioner with 365243 sentinel days employed, verifying employment_missing pipeline handling",
            "data": {
                "SK_ID_CURR": 900003,
                "NAME_CONTRACT_TYPE": "Cash loans",
                "AMT_INCOME_TOTAL": 135000.0,
                "AMT_CREDIT": 250000.0,
                "AMT_ANNUITY": 15000.0,
                "AMT_GOODS_PRICE": 225000.0,
                "NAME_INCOME_TYPE": "Pensioner",
                "OCCUPATION_TYPE": None,
                "ORGANIZATION_TYPE": "XNA",
                "DAYS_EMPLOYED": 365243.0,  # Official Home Credit sentinel
                "CNT_CHILDREN": 0,
                "CNT_FAM_MEMBERS": 1.0,
                "FLAG_OWN_CAR": "N",
                "OWN_CAR_AGE": None,
                "FLAG_OWN_REALTY": "Y",
                "NAME_HOUSING_TYPE": "House / apartment",
                "NAME_TYPE_SUITE": "Unaccompanied",
                "WEEKDAY_APPR_PROCESS_START": "WEDNESDAY",
                "HOUR_APPR_PROCESS_START": 11,
                "REGION_POPULATION_RELATIVE": 0.02,
                "FLAG_EMP_PHONE": 0,
                "FLAG_WORK_PHONE": 0,
                "FLAG_PHONE": 1,
                "FLAG_EMAIL": 0,
                "DAYS_LAST_PHONE_CHANGE": -1200.0,
                "FLAG_DOCUMENT_2": 0, "FLAG_DOCUMENT_3": 1, "FLAG_DOCUMENT_4": 0,
                "FLAG_DOCUMENT_5": 0, "FLAG_DOCUMENT_6": 0, "FLAG_DOCUMENT_7": 0,
                "FLAG_DOCUMENT_8": 0, "FLAG_DOCUMENT_9": 0, "FLAG_DOCUMENT_10": 0,
                "FLAG_DOCUMENT_11": 0, "FLAG_DOCUMENT_12": 0, "FLAG_DOCUMENT_13": 0,
                "FLAG_DOCUMENT_14": 0, "FLAG_DOCUMENT_15": 0, "FLAG_DOCUMENT_16": 0,
                "FLAG_DOCUMENT_17": 0, "FLAG_DOCUMENT_18": 0, "FLAG_DOCUMENT_19": 0,
                "FLAG_DOCUMENT_20": 0, "FLAG_DOCUMENT_21": 0,
                "AMT_REQ_CREDIT_BUREAU_HOUR": 0.0, "AMT_REQ_CREDIT_BUREAU_DAY": 0.0,
                "AMT_REQ_CREDIT_BUREAU_WEEK": 0.0, "AMT_REQ_CREDIT_BUREAU_MON": 0.0,
                "AMT_REQ_CREDIT_BUREAU_QRT": 0.0, "AMT_REQ_CREDIT_BUREAU_YEAR": 1.0,
            },
        },
        "high_income_extreme_debt": {
            "description": "High earner with $4M credit request, high absolute income with high leverage",
            "data": {
                "SK_ID_CURR": 900004,
                "NAME_CONTRACT_TYPE": "Cash loans",
                "AMT_INCOME_TOTAL": 600000.0,
                "AMT_CREDIT": 4000000.0,
                "AMT_ANNUITY": 240000.0,
                "AMT_GOODS_PRICE": 3500000.0,
                "NAME_INCOME_TYPE": "Commercial associate",
                "OCCUPATION_TYPE": "Managers",
                "ORGANIZATION_TYPE": "Business Entity Type 3",
                "DAYS_EMPLOYED": -2920.0,  # 8 years
                "CNT_CHILDREN": 2,
                "CNT_FAM_MEMBERS": 4.0,
                "FLAG_OWN_CAR": "Y",
                "OWN_CAR_AGE": 1.0,
                "FLAG_OWN_REALTY": "Y",
                "NAME_HOUSING_TYPE": "House / apartment",
                "NAME_TYPE_SUITE": "Family",
                "WEEKDAY_APPR_PROCESS_START": "TUESDAY",
                "HOUR_APPR_PROCESS_START": 14,
                "REGION_POPULATION_RELATIVE": 0.045,
                "FLAG_EMP_PHONE": 1,
                "FLAG_WORK_PHONE": 0,
                "FLAG_PHONE": 1,
                "FLAG_EMAIL": 1,
                "DAYS_LAST_PHONE_CHANGE": -500.0,
                "FLAG_DOCUMENT_2": 0, "FLAG_DOCUMENT_3": 1, "FLAG_DOCUMENT_4": 0,
                "FLAG_DOCUMENT_5": 0, "FLAG_DOCUMENT_6": 0, "FLAG_DOCUMENT_7": 0,
                "FLAG_DOCUMENT_8": 0, "FLAG_DOCUMENT_9": 0, "FLAG_DOCUMENT_10": 0,
                "FLAG_DOCUMENT_11": 0, "FLAG_DOCUMENT_12": 0, "FLAG_DOCUMENT_13": 0,
                "FLAG_DOCUMENT_14": 0, "FLAG_DOCUMENT_15": 0, "FLAG_DOCUMENT_16": 0,
                "FLAG_DOCUMENT_17": 0, "FLAG_DOCUMENT_18": 0, "FLAG_DOCUMENT_19": 0,
                "FLAG_DOCUMENT_20": 0, "FLAG_DOCUMENT_21": 0,
                "AMT_REQ_CREDIT_BUREAU_HOUR": 0.0, "AMT_REQ_CREDIT_BUREAU_DAY": 0.0,
                "AMT_REQ_CREDIT_BUREAU_WEEK": 0.0, "AMT_REQ_CREDIT_BUREAU_MON": 1.0,
                "AMT_REQ_CREDIT_BUREAU_QRT": 1.0, "AMT_REQ_CREDIT_BUREAU_YEAR": 2.0,
            },
        },
        "zero_asset_working": {
            "description": "Stable 5-year worker with zero car, zero realty, municipal housing",
            "data": {
                "SK_ID_CURR": 900005,
                "NAME_CONTRACT_TYPE": "Cash loans",
                "AMT_INCOME_TOTAL": 140000.0,
                "AMT_CREDIT": 300000.0,
                "AMT_ANNUITY": 18000.0,
                "AMT_GOODS_PRICE": 260000.0,
                "NAME_INCOME_TYPE": "Working",
                "OCCUPATION_TYPE": "Laborers",
                "ORGANIZATION_TYPE": "Transport: type 3",
                "DAYS_EMPLOYED": -1826.0,  # 5 years
                "CNT_CHILDREN": 1,
                "CNT_FAM_MEMBERS": 2.0,
                "FLAG_OWN_CAR": "N",
                "OWN_CAR_AGE": None,
                "FLAG_OWN_REALTY": "N",
                "NAME_HOUSING_TYPE": "Municipal apartment",
                "NAME_TYPE_SUITE": "Unaccompanied",
                "WEEKDAY_APPR_PROCESS_START": "THURSDAY",
                "HOUR_APPR_PROCESS_START": 9,
                "REGION_POPULATION_RELATIVE": 0.015,
                "FLAG_EMP_PHONE": 1,
                "FLAG_WORK_PHONE": 0,
                "FLAG_PHONE": 0,
                "FLAG_EMAIL": 0,
                "DAYS_LAST_PHONE_CHANGE": -800.0,
                "FLAG_DOCUMENT_2": 0, "FLAG_DOCUMENT_3": 1, "FLAG_DOCUMENT_4": 0,
                "FLAG_DOCUMENT_5": 0, "FLAG_DOCUMENT_6": 0, "FLAG_DOCUMENT_7": 0,
                "FLAG_DOCUMENT_8": 0, "FLAG_DOCUMENT_9": 0, "FLAG_DOCUMENT_10": 0,
                "FLAG_DOCUMENT_11": 0, "FLAG_DOCUMENT_12": 0, "FLAG_DOCUMENT_13": 0,
                "FLAG_DOCUMENT_14": 0, "FLAG_DOCUMENT_15": 0, "FLAG_DOCUMENT_16": 0,
                "FLAG_DOCUMENT_17": 0, "FLAG_DOCUMENT_18": 0, "FLAG_DOCUMENT_19": 0,
                "FLAG_DOCUMENT_20": 0, "FLAG_DOCUMENT_21": 0,
                "AMT_REQ_CREDIT_BUREAU_HOUR": 0.0, "AMT_REQ_CREDIT_BUREAU_DAY": 0.0,
                "AMT_REQ_CREDIT_BUREAU_WEEK": 0.0, "AMT_REQ_CREDIT_BUREAU_MON": 0.0,
                "AMT_REQ_CREDIT_BUREAU_QRT": 0.0, "AMT_REQ_CREDIT_BUREAU_YEAR": 1.0,
            },
        },
        "thin_credit_bureau": {
            "description": "First-time borrower with all credit bureau inquiry columns missing/null",
            "data": {
                "SK_ID_CURR": 900006,
                "NAME_CONTRACT_TYPE": "Cash loans",
                "AMT_INCOME_TOTAL": 180000.0,
                "AMT_CREDIT": 350000.0,
                "AMT_ANNUITY": 21000.0,
                "AMT_GOODS_PRICE": 300000.0,
                "NAME_INCOME_TYPE": "Working",
                "OCCUPATION_TYPE": "Core staff",
                "ORGANIZATION_TYPE": "Business Entity Type 3",
                "DAYS_EMPLOYED": -1000.0,
                "CNT_CHILDREN": 0,
                "CNT_FAM_MEMBERS": 1.0,
                "FLAG_OWN_CAR": "N",
                "OWN_CAR_AGE": None,
                "FLAG_OWN_REALTY": "Y",
                "NAME_HOUSING_TYPE": "House / apartment",
                "NAME_TYPE_SUITE": "Unaccompanied",
                "WEEKDAY_APPR_PROCESS_START": "MONDAY",
                "HOUR_APPR_PROCESS_START": 12,
                "REGION_POPULATION_RELATIVE": 0.02,
                "FLAG_EMP_PHONE": 1,
                "FLAG_WORK_PHONE": 0,
                "FLAG_PHONE": 0,
                "FLAG_EMAIL": 0,
                "DAYS_LAST_PHONE_CHANGE": -400.0,
                "FLAG_DOCUMENT_2": 0, "FLAG_DOCUMENT_3": 1, "FLAG_DOCUMENT_4": 0,
                "FLAG_DOCUMENT_5": 0, "FLAG_DOCUMENT_6": 0, "FLAG_DOCUMENT_7": 0,
                "FLAG_DOCUMENT_8": 0, "FLAG_DOCUMENT_9": 0, "FLAG_DOCUMENT_10": 0,
                "FLAG_DOCUMENT_11": 0, "FLAG_DOCUMENT_12": 0, "FLAG_DOCUMENT_13": 0,
                "FLAG_DOCUMENT_14": 0, "FLAG_DOCUMENT_15": 0, "FLAG_DOCUMENT_16": 0,
                "FLAG_DOCUMENT_17": 0, "FLAG_DOCUMENT_18": 0, "FLAG_DOCUMENT_19": 0,
                "FLAG_DOCUMENT_20": 0, "FLAG_DOCUMENT_21": 0,
                "AMT_REQ_CREDIT_BUREAU_HOUR": None, "AMT_REQ_CREDIT_BUREAU_DAY": None,
                "AMT_REQ_CREDIT_BUREAU_WEEK": None, "AMT_REQ_CREDIT_BUREAU_MON": None,
                "AMT_REQ_CREDIT_BUREAU_QRT": None, "AMT_REQ_CREDIT_BUREAU_YEAR": None,
            },
        },
        "approve_review_borderline": {
            "description": "Medium risk profile engineered near 10% policy threshold",
            "data": {
                "SK_ID_CURR": 900007,
                "NAME_CONTRACT_TYPE": "Cash loans",
                "AMT_INCOME_TOTAL": 225000.0,
                "AMT_CREDIT": 450000.0,
                "AMT_ANNUITY": 25000.0,
                "AMT_GOODS_PRICE": 400000.0,
                "NAME_INCOME_TYPE": "Commercial associate",
                "OCCUPATION_TYPE": "Core staff",
                "ORGANIZATION_TYPE": "Bank",
                "DAYS_EMPLOYED": -1500.0,
                "CNT_CHILDREN": 0,
                "CNT_FAM_MEMBERS": 1.0,
                "FLAG_OWN_CAR": "N",
                "OWN_CAR_AGE": None,
                "FLAG_OWN_REALTY": "Y",
                "NAME_HOUSING_TYPE": "House / apartment",
                "NAME_TYPE_SUITE": "Unaccompanied",
                "WEEKDAY_APPR_PROCESS_START": "MONDAY",
                "HOUR_APPR_PROCESS_START": 10,
                "REGION_POPULATION_RELATIVE": 0.02,
                "FLAG_EMP_PHONE": 1,
                "FLAG_WORK_PHONE": 0,
                "FLAG_PHONE": 1,
                "FLAG_EMAIL": 0,
                "DAYS_LAST_PHONE_CHANGE": -600.0,
                "FLAG_DOCUMENT_2": 0, "FLAG_DOCUMENT_3": 1, "FLAG_DOCUMENT_4": 0,
                "FLAG_DOCUMENT_5": 0, "FLAG_DOCUMENT_6": 0, "FLAG_DOCUMENT_7": 0,
                "FLAG_DOCUMENT_8": 0, "FLAG_DOCUMENT_9": 0, "FLAG_DOCUMENT_10": 0,
                "FLAG_DOCUMENT_11": 0, "FLAG_DOCUMENT_12": 0, "FLAG_DOCUMENT_13": 0,
                "FLAG_DOCUMENT_14": 0, "FLAG_DOCUMENT_15": 0, "FLAG_DOCUMENT_16": 0,
                "FLAG_DOCUMENT_17": 0, "FLAG_DOCUMENT_18": 0, "FLAG_DOCUMENT_19": 0,
                "FLAG_DOCUMENT_20": 0, "FLAG_DOCUMENT_21": 0,
                "AMT_REQ_CREDIT_BUREAU_HOUR": 0.0, "AMT_REQ_CREDIT_BUREAU_DAY": 0.0,
                "AMT_REQ_CREDIT_BUREAU_WEEK": 0.0, "AMT_REQ_CREDIT_BUREAU_MON": 0.0,
                "AMT_REQ_CREDIT_BUREAU_QRT": 1.0, "AMT_REQ_CREDIT_BUREAU_YEAR": 1.0,
            },
        },
        "review_reject_borderline": {
            "description": "High credit to income profile engineered near 20% review/reject threshold",
            "data": {
                "SK_ID_CURR": 900008,
                "NAME_CONTRACT_TYPE": "Cash loans",
                "AMT_INCOME_TOTAL": 120000.0,
                "AMT_CREDIT": 550000.0,
                "AMT_ANNUITY": 28000.0,
                "AMT_GOODS_PRICE": 480000.0,
                "NAME_INCOME_TYPE": "Working",
                "OCCUPATION_TYPE": "Laborers",
                "ORGANIZATION_TYPE": "Self-employed",
                "DAYS_EMPLOYED": -600.0,
                "CNT_CHILDREN": 1,
                "CNT_FAM_MEMBERS": 2.0,
                "FLAG_OWN_CAR": "N",
                "OWN_CAR_AGE": None,
                "FLAG_OWN_REALTY": "N",
                "NAME_HOUSING_TYPE": "Rented apartment",
                "NAME_TYPE_SUITE": "Unaccompanied",
                "WEEKDAY_APPR_PROCESS_START": "FRIDAY",
                "HOUR_APPR_PROCESS_START": 14,
                "REGION_POPULATION_RELATIVE": 0.015,
                "FLAG_EMP_PHONE": 1,
                "FLAG_WORK_PHONE": 0,
                "FLAG_PHONE": 0,
                "FLAG_EMAIL": 0,
                "DAYS_LAST_PHONE_CHANGE": -150.0,
                "FLAG_DOCUMENT_2": 0, "FLAG_DOCUMENT_3": 1, "FLAG_DOCUMENT_4": 0,
                "FLAG_DOCUMENT_5": 0, "FLAG_DOCUMENT_6": 0, "FLAG_DOCUMENT_7": 0,
                "FLAG_DOCUMENT_8": 0, "FLAG_DOCUMENT_9": 0, "FLAG_DOCUMENT_10": 0,
                "FLAG_DOCUMENT_11": 0, "FLAG_DOCUMENT_12": 0, "FLAG_DOCUMENT_13": 0,
                "FLAG_DOCUMENT_14": 0, "FLAG_DOCUMENT_15": 0, "FLAG_DOCUMENT_16": 0,
                "FLAG_DOCUMENT_17": 0, "FLAG_DOCUMENT_18": 0, "FLAG_DOCUMENT_19": 0,
                "FLAG_DOCUMENT_20": 0, "FLAG_DOCUMENT_21": 0,
                "AMT_REQ_CREDIT_BUREAU_HOUR": 0.0, "AMT_REQ_CREDIT_BUREAU_DAY": 0.0,
                "AMT_REQ_CREDIT_BUREAU_WEEK": 0.0, "AMT_REQ_CREDIT_BUREAU_MON": 1.0,
                "AMT_REQ_CREDIT_BUREAU_QRT": 2.0, "AMT_REQ_CREDIT_BUREAU_YEAR": 3.0,
            },
        },
    }


def evaluate_edge_case_benchmarks(
    benchmarks: dict[str, dict[str, Any]] | None = None,
    artifacts_dir: str = "models",
    ood_detector: Any | None = None,
) -> dict[str, Any]:
    """Execute edge-case benchmarks through the full pipeline, reporting actual outcomes without forcing predictions."""
    if benchmarks is None:
        benchmarks = get_edge_case_benchmarks()

    evaluation_results = {}
    for case_name, case_info in benchmarks.items():
        data = case_info["data"]
        desc = case_info["description"]

        try:
            res = assess_applicant(data, artifacts_dir=artifacts_dir)
            pd_val = float(res["pd"])
            dec_val = res["decision"]
            risk_cat = res["risk_category"]
            reasons = res.get("reason_codes", [])

            ood_res = None
            if ood_detector is not None:
                try:
                    ood_res = ood_detector.assess_applicant(data)
                except Exception as ood_exc:
                    ood_res = {"error": str(ood_exc)}

            evaluation_results[case_name] = {
                "description": desc,
                "execution_status": "SUCCESS",
                "calibrated_pd": round(pd_val, 4),
                "decision": dec_val,
                "risk_category": risk_cat,
                "reason_codes_count": len(reasons),
                "top_increase_reason": reasons[0]["reason"] if reasons and reasons[0]["direction"] == "increases_risk" else None,
                "pd_in_valid_range": 0.0 <= pd_val <= 1.0,
                "ood_assessment": ood_res,
            }
        except Exception as exc:
            evaluation_results[case_name] = {
                "description": desc,
                "execution_status": "FAILED",
                "error": str(exc),
                "pd_in_valid_range": False,
            }

    return evaluation_results


# ==============================================================================
# 4. Guarded Segment-Level Robustness & Disparity Analysis
# ==============================================================================

def evaluate_segment_robustness(
    data_df: pd.DataFrame,
    y_true: np.ndarray | pd.Series,
    calibrated_pds: np.ndarray | pd.Series,
    segment_col: str,
    *,
    min_samples: int = MIN_SEGMENT_SAMPLES,
    min_events: int = MIN_SEGMENT_EVENTS,
    overall_auc: float | None = None,
) -> dict[str, Any]:
    """Evaluate subgroup calibration and discrimination with explicit sample-size and event-count guards."""
    df = pd.DataFrame({
        "y": np.asarray(y_true, dtype=int),
        "pd": np.asarray(calibrated_pds, dtype=float),
        "segment": np.asarray(data_df[segment_col], dtype=str),
    })

    total_pop = len(df)
    subgroups = {}
    weak_segments = []

    for seg_val, group in df.groupby("segment"):
        seg_val = str(seg_val)
        count = len(group)
        defaults = int(group["y"].sum())
        non_defaults = count - defaults

        # Guard check
        if count < min_samples:
            subgroups[seg_val] = {
                "status": "INSUFFICIENT_SAMPLE_SIZE",
                "sample_size": count,
                "default_events": defaults,
                "metrics": None,
                "reason": f"N/A: Sample size ({count}) is below minimum requirement ({min_samples})",
            }
            continue

        if defaults < min_events or non_defaults == 0:
            subgroups[seg_val] = {
                "status": "INSUFFICIENT_EVENTS",
                "sample_size": count,
                "default_events": defaults,
                "metrics": None,
                "reason": f"N/A: Default event count ({defaults}) is below minimum requirement ({min_events})",
            }
            continue

        # Sufficient sample & events: calculate rigorous metrics
        observed_dr = float(defaults / count)
        mean_pd = float(group["pd"].mean())
        calibration_gap = abs(mean_pd - observed_dr)
        brier = float(brier_score_loss(group["y"], group["pd"]))

        try:
            subgroup_auc = float(roc_auc_score(group["y"], group["pd"]))
        except Exception:
            subgroup_auc = None

        try:
            precision, recall, _ = precision_recall_curve(group["y"], group["pd"])
            subgroup_pr_auc = float(auc(recall, precision))
        except Exception:
            subgroup_pr_auc = None

        # Detect weak segment
        is_weak = False
        weak_reasons = []
        if overall_auc is not None and subgroup_auc is not None and (overall_auc - subgroup_auc) > 0.05:
            is_weak = True
            weak_reasons.append(f"ROC-AUC ({subgroup_auc:.3f}) degraded by > 0.05 from overall ({overall_auc:.3f})")
        if calibration_gap > 0.03:
            is_weak = True
            weak_reasons.append(f"Calibration gap ({calibration_gap:.3f}) exceeds 0.030 threshold")

        if is_weak:
            weak_segments.append({"segment": seg_val, "reasons": weak_reasons})

        subgroups[seg_val] = {
            "status": "EVALUATED",
            "sample_size": count,
            "population_share": round(count / total_pop, 4),
            "default_events": defaults,
            "observed_default_rate": round(observed_dr, 4),
            "mean_calibrated_pd": round(mean_pd, 4),
            "calibration_gap": round(calibration_gap, 4),
            "brier_score": round(brier, 5),
            "roc_auc": round(subgroup_auc, 4) if subgroup_auc is not None else None,
            "pr_auc": round(subgroup_pr_auc, 4) if subgroup_pr_auc is not None else None,
            "is_flagged_weak": is_weak,
            "weak_reasons": weak_reasons,
        }

    return {
        "segment_dimension": segment_col,
        "total_population": total_pop,
        "subgroups_evaluated_count": sum(1 for s in subgroups.values() if s["status"] == "EVALUATED"),
        "subgroups_insufficient_data_count": sum(1 for s in subgroups.values() if s["status"] != "EVALUATED"),
        "weak_segments": weak_segments,
        "subgroups": subgroups,
    }


# ==============================================================================
# 5. Pipeline Failure Containment
# ==============================================================================

def run_pipeline_failure_tests(artifacts_dir: str = "models") -> dict[str, Any]:
    """Verify that failure injections raise typed errors and fail closed without silent approvals."""
    results = []

    # Test 1: Missing required identification column
    try:
        assess_applicant({"AMT_INCOME_TOTAL": 100000, "AMT_CREDIT": 200000}, artifacts_dir=artifacts_dir)
        results.append({"test": "missing_required_schema", "status": "FAILED", "details": "Did not raise exception"})
    except (DataValidationError, ValueError, KeyError) as exc:
        results.append({"test": "missing_required_schema", "status": "PASSED", "details": f"Failed closed with: {type(exc).__name__}"})

    # Test 2: Inverted policy thresholds
    try:
        bad_policy = DecisionPolicy(approve_threshold=0.25, review_threshold=0.10)
        results.append({"test": "inverted_policy_thresholds", "status": "FAILED", "details": "Did not reject inverted policy"})
    except ValueError as exc:
        results.append({"test": "inverted_policy_thresholds", "status": "PASSED", "details": f"Rejected with ValueError: {exc}"})

    # Test 3: Invalid threshold values (< 0 or > 1)
    try:
        bad_policy = DecisionPolicy(approve_threshold=-0.1, review_threshold=0.5)
        results.append({"test": "negative_policy_threshold", "status": "FAILED", "details": "Did not reject negative threshold"})
    except ValueError as exc:
        results.append({"test": "negative_policy_threshold", "status": "PASSED", "details": f"Rejected with ValueError: {exc}"})

    return {
        "tests_run": len(results),
        "all_passed": all(r["status"] == "PASSED" for r in results),
        "details": results,
    }
