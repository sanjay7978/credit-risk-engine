"""Counterfactual explanation and What-If loan decision intelligence engine (Phase 6).

This module implements:
1. What-If scenario simulation: Evaluates applicant parameter changes through the exact
   production pipeline (validation -> build_features -> ColumnTransformer -> XGBoost ->
   Platt calibration -> DecisionPolicy).
2. Deterministic Counterfactual search: Discovers minimal, feasible model-based scenario
   changes on actionable application variables to transition an applicant toward a target
   decision tier (e.g., MANUAL_REVIEW -> APPROVE).

GOVERNANCE & NON-CAUSAL INTERPRETATION NOTICE:
This module generates model-based scenarios under observational statistical associations.
Counterfactuals and what-if simulations are NOT causal recommendations and do NOT imply
that altering borrower attributes will physically guarantee loan approval or eliminate
credit risk.
"""

from __future__ import annotations

import copy
import time
from typing import Any

import numpy as np
import pandas as pd

from src.decision import DecisionPolicy, apply_hard_rules, evaluate_decision
from src.features import build_features_for
from src.predict import _ensure_unpickling_compatibility, load_engine_artifacts
from src.validation import IDENTIFIER_COLUMN, DataValidationError, validate_application_data

NON_CAUSAL_DISCLAIMER = (
    "Model-based scenario only; not a causal recommendation or guarantee of approval."
)

ACTIONABLE_FEATURES = {
    "AMT_CREDIT",
    "AMT_INCOME_TOTAL",
    "AMT_ANNUITY",
    "DAYS_EMPLOYED",
    "AMT_GOODS_PRICE",
}


def _validate_actionable_modifications(modifications: dict[str, Any]) -> None:
    """Ensure scenario modifications stay within realistic domain bounds and actionable set."""
    for key, val in modifications.items():
        if val is None:
            continue
        if key not in ACTIONABLE_FEATURES and key != "employment_years":
            raise DataValidationError(f"Feature '{key}' is not an allowed actionable variable for scenario analysis.")

        if key in {"AMT_CREDIT", "AMT_INCOME_TOTAL"} and float(val) <= 0:
            raise DataValidationError(f"{key} must be greater than zero.")
        if key in {"AMT_ANNUITY", "AMT_GOODS_PRICE", "employment_years"} and float(val) < 0:
            raise DataValidationError(f"{key} must be non-negative.")
        if key == "DAYS_EMPLOYED" and float(val) > 0 and float(val) != 365243:
            raise DataValidationError("DAYS_EMPLOYED must be non-positive or 365243 sentinel.")


def batch_predict_pd_and_decision(
    candidates_df: pd.DataFrame,
    *,
    policy: DecisionPolicy | None = None,
    artifacts_dir: str = "models",
) -> list[dict[str, Any]]:
    """Execute the exact production pipeline across a batch of applicant candidate rows.

    Flow:
    1. Validates application data.
    2. Builds features (recalculating derived ratios like credit_to_income, annuity_to_income,
       goods_to_credit, employment_years).
    3. Transforms features through fitted ColumnTransformer.
    4. Predicts raw probability with XGBoost.
    5. Calibrates probability via Platt scaling.
    6. Evaluates business decision using DecisionPolicy, then the hard policy rules (the OOD rule
       is not applied here: no OOD score is computed on this path).
    """
    _ensure_unpickling_compatibility()
    artifacts = load_engine_artifacts(artifacts_dir)

    df = candidates_df.copy()
    # Ensure unique identifier for each candidate row to satisfy application-level schema uniqueness
    df[IDENTIFIER_COLUMN] = np.arange(100000, 100000 + len(df))
    validate_application_data(df, require_target=False)

    features = build_features_for(artifacts.feature_pipeline_version, df).loc[:, artifacts.feature_columns]
    matrix = artifacts.preprocessor.transform(features)
    raw_probs = artifacts.model.predict_proba(matrix)[:, 1]
    calibrated_pds = artifacts.calibrator.predict_proba(raw_probs)

    results: list[dict[str, Any]] = []
    for row, raw_p, cal_pd in zip(candidates_df.to_dict("records"), raw_probs, calibrated_pds):
        dec = apply_hard_rules(evaluate_decision(float(cal_pd), policy=policy), row, policy=policy)
        results.append({
            "pd": round(float(cal_pd), 4),
            "raw_probability": round(float(raw_p), 4),
            "risk_category": dec["risk_category"],
            "decision": dec["decision"],
            "policy_version": dec["policy_version"],
            "thresholds": dec["thresholds"],
            "policy_rules": dec["policy_rules"],
            **({"model_decision": dec["model_decision"]} if "model_decision" in dec else {}),
        })
    return results


def simulate_scenario(
    applicant_data: dict[str, Any] | pd.Series,
    modifications: dict[str, Any],
    *,
    policy: DecisionPolicy | None = None,
    artifacts_dir: str = "models",
) -> dict[str, Any]:
    """Execute a What-If loan simulation by modifying actionable applicant variables.

    Parameters:
    - applicant_data: Original applicant dictionary.
    - modifications: Proposed changes (e.g. {"AMT_CREDIT": 350000.0}).
    - policy: Optional DecisionPolicy instance.

    Returns:
    - Structured comparison dictionary containing original and scenario evaluations,
      itemized parameter changes, and threshold-crossing status.
    """
    _validate_actionable_modifications(modifications)

    orig_dict = applicant_data.to_dict() if isinstance(applicant_data, pd.Series) else copy.deepcopy(applicant_data)
    scen_dict = copy.deepcopy(orig_dict)

    # Apply modifications
    changes: list[dict[str, Any]] = []
    for key, new_val in modifications.items():
        if new_val is None:
            continue

        if key == "employment_years":
            # Convert employment years to raw DAYS_EMPLOYED before build_features()
            old_days = orig_dict.get("DAYS_EMPLOYED", 0.0)
            old_years = -float(old_days) / 365.25 if old_days not in {365243, None} else 0.0
            new_years = float(new_val)
            scen_dict["DAYS_EMPLOYED"] = -new_years * 365.25
            if abs(old_years - new_years) > 1e-3:
                changes.append({
                    "feature": "employment_years",
                    "original_value": round(old_years, 2),
                    "scenario_value": round(new_years, 2),
                    "description": f"Employment history adjusted from {old_years:.1f} yrs to {new_years:.1f} yrs",
                })
        else:
            old_val = orig_dict.get(key)
            scen_dict[key] = float(new_val) if isinstance(old_val, (int, float)) else new_val
            if old_val != scen_dict[key]:
                changes.append({
                    "feature": key,
                    "original_value": old_val,
                    "scenario_value": scen_dict[key],
                    "description": f"{key} changed from {old_val} to {scen_dict[key]}",
                })

    # Evaluate both through the exact production pipeline
    eval_df = pd.DataFrame([orig_dict, scen_dict])
    batch_results = batch_predict_pd_and_decision(eval_df, policy=policy, artifacts_dir=artifacts_dir)
    orig_res = batch_results[0]
    scen_res = batch_results[1]

    threshold_crossed = orig_res["decision"] != scen_res["decision"]
    decision_change = (
        f"{orig_res['decision']} -> {scen_res['decision']}"
        if threshold_crossed
        else "NONE"
    )

    return {
        "original": {
            "pd": orig_res["pd"],
            "raw_probability": orig_res["raw_probability"],
            "risk_category": orig_res["risk_category"],
            "decision": orig_res["decision"],
            "policy_rules": orig_res["policy_rules"],
        },
        "scenario": {
            "pd": scen_res["pd"],
            "raw_probability": scen_res["raw_probability"],
            "risk_category": scen_res["risk_category"],
            "decision": scen_res["decision"],
            "policy_rules": scen_res["policy_rules"],
        },
        "changes": changes,
        "threshold_crossed": threshold_crossed,
        "decision_change": decision_change,
        "policy": {
            "policy_version": scen_res["policy_version"],
            "thresholds": scen_res["thresholds"],
        },
        "disclaimer": NON_CAUSAL_DISCLAIMER,
    }


def find_counterfactual(
    applicant_data: dict[str, Any] | pd.Series,
    *,
    target_decision: str = "APPROVE",
    allowed_features: list[str] | None = None,
    policy: DecisionPolicy | None = None,
    artifacts_dir: str = "models",
) -> dict[str, Any]:
    """Search for minimal, actionable, model-based scenario changes to reach a target decision tier.

    Parameters:
    - applicant_data: Original applicant dictionary.
    - target_decision: Desired tier ('APPROVE' or 'MANUAL_REVIEW').
    - allowed_features: Optional subset of actionable variables to perturb.
    - policy: Optional DecisionPolicy instance.

    Returns:
    - Dictionary with search status, original metrics, counterfactual metrics,
      minimal parameter changes, normalized distance, and non-causal disclaimer.
    """
    target_decision = target_decision.upper()
    if target_decision not in {"APPROVE", "MANUAL_REVIEW"}:
        raise DataValidationError(f"Invalid target_decision '{target_decision}'. Allowed targets: 'APPROVE', 'MANUAL_REVIEW'.")

    orig_dict = applicant_data.to_dict() if isinstance(applicant_data, pd.Series) else copy.deepcopy(applicant_data)

    # 1. Evaluate baseline prediction
    baseline_res = batch_predict_pd_and_decision(pd.DataFrame([orig_dict]), policy=policy, artifacts_dir=artifacts_dir)[0]
    current_pd = baseline_res["pd"]
    current_decision = baseline_res["decision"]
    thresholds = baseline_res["thresholds"]
    approve_thresh = thresholds["approve_threshold"]
    review_thresh = thresholds["review_threshold"]

    # Check if already in target tier
    if target_decision == "APPROVE" and current_decision == "APPROVE":
        return {
            "status": "already_in_target_tier",
            "current": baseline_res,
            "counterfactual": baseline_res,
            "changes": [],
            "distance": 0.0,
            "policy": {
                "policy_version": baseline_res["policy_version"],
                "thresholds": thresholds,
            },
            "disclaimer": NON_CAUSAL_DISCLAIMER,
        }

    if target_decision == "MANUAL_REVIEW" and current_decision in {"APPROVE", "MANUAL_REVIEW"}:
        return {
            "status": "already_in_target_tier",
            "current": baseline_res,
            "counterfactual": baseline_res,
            "changes": [],
            "distance": 0.0,
            "policy": {
                "policy_version": baseline_res["policy_version"],
                "thresholds": thresholds,
            },
            "disclaimer": NON_CAUSAL_DISCLAIMER,
        }

    target_upper_pd = approve_thresh if target_decision == "APPROVE" else review_thresh

    # 2. Extract baseline actionable attributes
    orig_credit = float(orig_dict.get("AMT_CREDIT", 500000.0))
    orig_income = float(orig_dict.get("AMT_INCOME_TOTAL", 150000.0))
    orig_annuity = float(orig_dict.get("AMT_ANNUITY") or (orig_credit * 0.05))
    orig_days_emp = float(orig_dict.get("DAYS_EMPLOYED", -730.0))
    orig_goods_price = float(orig_dict.get("AMT_GOODS_PRICE") or orig_credit)

    # 3. Generate candidate grid
    # Grid steps for individual features
    credit_factors = [0.95, 0.90, 0.85, 0.80, 0.75, 0.70, 0.65, 0.60, 0.55, 0.50, 0.40, 0.30]
    income_factors = [1.10, 1.20, 1.30, 1.40, 1.50, 1.60, 1.75, 2.00]
    annuity_factors = [0.95, 0.90, 0.85, 0.80, 0.75, 0.70, 0.60, 0.50]
    additional_emp_years = [1.0, 2.0, 3.0, 5.0]

    candidate_records: list[dict[str, Any]] = []
    candidate_meta: list[dict[str, Any]] = []

    # Single-variable perturbations
    # A. Credit Reduction (with proportional annuity scaling, standard loan resizing)
    for cf in credit_factors:
        cand = copy.deepcopy(orig_dict)
        new_credit = round(orig_credit * cf, 2)
        new_annuity = round(orig_annuity * cf, 2)
        cand["AMT_CREDIT"] = new_credit
        cand["AMT_ANNUITY"] = new_annuity
        cand["AMT_GOODS_PRICE"] = min(orig_goods_price, new_credit)
        candidate_records.append(cand)
        candidate_meta.append({
            "changes": [
                {
                    "feature": "AMT_CREDIT",
                    "original_value": orig_credit,
                    "new_value": new_credit,
                    "pct_change": round((cf - 1.0) * 100, 1),
                    "description": f"Loan amount adjusted to ${new_credit:,.0f} ({round((cf - 1.0) * 100, 1)}%)",
                },
                {
                    "feature": "AMT_ANNUITY",
                    "original_value": orig_annuity,
                    "new_value": new_annuity,
                    "pct_change": round((cf - 1.0) * 100, 1),
                    "description": f"Payment annuity scaled to ${new_annuity:,.0f} ({round((cf - 1.0) * 100, 1)}%)",
                },
            ],
            "distance": abs(1.0 - cf) * 1.0,  # relative credit reduction
        })

    # B. Credit Reduction alone (holding annuity constant)
    for cf in credit_factors:
        cand = copy.deepcopy(orig_dict)
        new_credit = round(orig_credit * cf, 2)
        cand["AMT_CREDIT"] = new_credit
        cand["AMT_GOODS_PRICE"] = min(orig_goods_price, new_credit)
        candidate_records.append(cand)
        candidate_meta.append({
            "changes": [
                {
                    "feature": "AMT_CREDIT",
                    "original_value": orig_credit,
                    "new_value": new_credit,
                    "pct_change": round((cf - 1.0) * 100, 1),
                    "description": f"Loan amount adjusted to ${new_credit:,.0f} ({round((cf - 1.0) * 100, 1)}%)",
                }
            ],
            "distance": abs(1.0 - cf) * 1.0,
        })

    # C. Income Increase (e.g. household / co-borrower / verified additional income)
    for inf in income_factors:
        cand = copy.deepcopy(orig_dict)
        new_income = round(orig_income * inf, 2)
        cand["AMT_INCOME_TOTAL"] = new_income
        candidate_records.append(cand)
        candidate_meta.append({
            "changes": [
                {
                    "feature": "AMT_INCOME_TOTAL",
                    "original_value": orig_income,
                    "new_value": new_income,
                    "pct_change": round((inf - 1.0) * 100, 1),
                    "description": f"Annual income adjusted to ${new_income:,.0f} (+{round((inf - 1.0) * 100, 1)}%)",
                }
            ],
            "distance": abs(inf - 1.0) * 1.2,  # slightly higher weight for income expansion
        })

    # D. Annuity Reduction alone (loan term restructuring / tenure extension)
    for af in annuity_factors:
        cand = copy.deepcopy(orig_dict)
        new_annuity = round(orig_annuity * af, 2)
        cand["AMT_ANNUITY"] = new_annuity
        candidate_records.append(cand)
        candidate_meta.append({
            "changes": [
                {
                    "feature": "AMT_ANNUITY",
                    "original_value": orig_annuity,
                    "new_value": new_annuity,
                    "pct_change": round((af - 1.0) * 100, 1),
                    "description": f"Annuity payment lowered to ${new_annuity:,.0f} ({round((af - 1.0) * 100, 1)}%)",
                }
            ],
            "distance": abs(1.0 - af) * 0.9,
        })

    # E. Employment Duration (converted to DAYS_EMPLOYED)
    if orig_days_emp <= 0 and orig_days_emp != 365243:
        orig_years = -orig_days_emp / 365.25
        for ey in additional_emp_years:
            cand = copy.deepcopy(orig_dict)
            new_years = orig_years + ey
            cand["DAYS_EMPLOYED"] = -new_years * 365.25
            candidate_records.append(cand)
            candidate_meta.append({
                "changes": [
                    {
                        "feature": "employment_years",
                        "original_value": round(orig_years, 2),
                        "new_value": round(new_years, 2),
                        "pct_change": round((ey / max(orig_years, 1.0)) * 100, 1),
                        "description": f"Employment tenure adjusted to {new_years:.1f} years (+{ey:.1f} yrs)",
                    }
                ],
                "distance": (ey / 4.0) * 1.0,  # 4 years tenure change ~ 1.0 distance
            })

    # Joint 2-variable perturbations (Sparsity = 2)
    # Joint lower credit + higher income
    for cf in [0.85, 0.75, 0.65]:
        for inf in [1.15, 1.30]:
            cand = copy.deepcopy(orig_dict)
            new_credit = round(orig_credit * cf, 2)
            new_annuity = round(orig_annuity * cf, 2)
            new_income = round(orig_income * inf, 2)
            cand["AMT_CREDIT"] = new_credit
            cand["AMT_ANNUITY"] = new_annuity
            cand["AMT_INCOME_TOTAL"] = new_income
            cand["AMT_GOODS_PRICE"] = min(orig_goods_price, new_credit)
            candidate_records.append(cand)
            candidate_meta.append({
                "changes": [
                    {
                        "feature": "AMT_CREDIT",
                        "original_value": orig_credit,
                        "new_value": new_credit,
                        "pct_change": round((cf - 1.0) * 100, 1),
                        "description": f"Loan amount adjusted to ${new_credit:,.0f} ({round((cf - 1.0) * 100, 1)}%)",
                    },
                    {
                        "feature": "AMT_INCOME_TOTAL",
                        "original_value": orig_income,
                        "new_value": new_income,
                        "pct_change": round((inf - 1.0) * 100, 1),
                        "description": f"Annual income adjusted to ${new_income:,.0f} (+{round((inf - 1.0) * 100, 1)}%)",
                    },
                ],
                "distance": (abs(1.0 - cf) * 1.0) + (abs(inf - 1.0) * 1.2) + 0.15,  # sparsity penalty
            })

    # 4. Batch evaluate all candidates
    candidates_df = pd.DataFrame(candidate_records)
    candidate_results = batch_predict_pd_and_decision(candidates_df, policy=policy, artifacts_dir=artifacts_dir)

    # 5. Filter qualifying candidates that achieve target tier
    qualifying: list[tuple[float, dict[str, Any], dict[str, Any]]] = []
    for meta, res in zip(candidate_meta, candidate_results):
        if res["pd"] < target_upper_pd:
            dist = meta["distance"]
            qualifying.append((dist, res, meta))

    if not qualifying:
        return {
            "status": "no_feasible_scenario",
            "current": baseline_res,
            "counterfactual": None,
            "changes": [],
            "distance": None,
            "policy": {
                "policy_version": baseline_res["policy_version"],
                "thresholds": thresholds,
            },
            "disclaimer": NON_CAUSAL_DISCLAIMER,
        }

    # 6. Rank deterministically by distance, then proximity to target threshold
    qualifying.sort(key=lambda item: (round(item[0], 4), item[1]["pd"], len(item[2]["changes"])))
    best_dist, best_res, best_meta = qualifying[0]

    return {
        "status": "scenario_found",
        "current": {
            "pd": baseline_res["pd"],
            "raw_probability": baseline_res["raw_probability"],
            "risk_category": baseline_res["risk_category"],
            "decision": baseline_res["decision"],
        },
        "counterfactual": {
            "pd": best_res["pd"],
            "raw_probability": best_res["raw_probability"],
            "risk_category": best_res["risk_category"],
            "decision": best_res["decision"],
        },
        "changes": best_meta["changes"],
        "distance": round(best_dist, 4),
        "policy": {
            "policy_version": baseline_res["policy_version"],
            "thresholds": thresholds,
        },
        "disclaimer": NON_CAUSAL_DISCLAIMER,
    }
