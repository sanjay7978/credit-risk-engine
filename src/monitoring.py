"""Data, prediction, and performance drift monitoring utilities.

Drift Monitoring Taxonomy:
-------------------------
1. Data Drift (Covariate Shift) - P(X):
   Changes in the distribution of input borrower features between a baseline period
   and current incoming applications. Measurable on unlabeled incoming data.

2. Prediction Drift (Concept/Output Shift) - P(Y_hat | X):
   Changes in the distribution of predicted probabilities or credit scores generated
   by the model. Measurable on unlabeled incoming data.

3. Performance Drift - P(Y | Y_hat):
   Changes in the statistical relationship between model predictions and actual
   default outcomes (e.g., deterioration in ROC-AUC, PR-AUC, or Brier score).
   IMPORTANT: Performance drift CANNOT be measured at inference time. It strictly
   requires observing actual future loan outcomes (e.g. 12-24 month loan performance).

NOTE ON PSI THRESHOLDS:
Thresholds of 0.10 and 0.20 are widely documented industry rules of thumb and project
heuristics. They are NOT official regulatory requirements or legal standards.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd

# Documented industry heuristics for Population Stability Index (PSI)
PSI_STABLE_THRESHOLD = 0.10
PSI_MODERATE_THRESHOLD = 0.20


def calculate_psi(
    reference: np.ndarray | pd.Series | list[float],
    current: np.ndarray | pd.Series | list[float],
    num_bins: int = 10,
    epsilon: float = 1e-4,
) -> dict[str, Any]:
    """Calculate the Population Stability Index (PSI) between two continuous distributions.

    PSI = Sum((Actual_i - Expected_i) * ln(Actual_i / Expected_i))

    Parameters
    ----------
    reference: Baseline/reference observations (e.g., training or validation data).
    current: New/current observations (e.g., production or incoming batch data).
    num_bins: Target number of quantile bins (default: 10 deciles).
    epsilon: Small constant to avoid zero counts in log ratio.

    Returns
    -------
    dict containing:
      - psi: total PSI float value
      - status: 'stable', 'moderate_shift', or 'significant_shift' (industry heuristics)
      - bin_details: list of bin breakdowns (edges, expected %, actual %, contribution)
    """
    ref_arr = np.asarray(reference, dtype=float)
    cur_arr = np.asarray(current, dtype=float)

    # Drop NaNs
    ref_clean = ref_arr[~np.isnan(ref_arr)]
    cur_clean = cur_arr[~np.isnan(cur_arr)]

    if len(ref_clean) == 0 or len(cur_clean) == 0:
        raise ValueError("Cannot calculate PSI on empty arrays or arrays containing only NaNs.")

    # Check for constant/zero-variance distribution
    if np.all(ref_clean == ref_clean[0]) and np.all(cur_clean == cur_clean[0]):
        if ref_clean[0] == cur_clean[0]:
            return {
                "psi": 0.0,
                "status": "stable",
                "interpretation": "Identical constant distributions.",
                "bin_details": [],
            }
        else:
            return {
                "psi": 2.0,  # High nominal PSI for distinct constant points
                "status": "significant_shift",
                "interpretation": "Different constant distributions.",
                "bin_details": [],
            }

    # Determine bin edges using quantile cuts on the reference set
    percentiles = np.linspace(0, 100, num_bins + 1)
    bin_edges = np.percentile(ref_clean, percentiles)
    bin_edges = np.unique(bin_edges)

    # If quantile edges collapsed due to duplicate values, fall back to uniform bins
    if len(bin_edges) < 3:
        min_val = min(ref_clean.min(), cur_clean.min())
        max_val = max(ref_clean.max(), cur_clean.max())
        if min_val == max_val:
            bin_edges = np.array([min_val - 1.0, max_val + 1.0])
        else:
            bin_edges = np.linspace(min_val, max_val, num_bins + 1)

    # Ensure edge coverage extends beyond current extremes
    bin_edges[0] = -np.inf
    bin_edges[-1] = np.inf

    # Calculate frequencies in each bin
    ref_counts, _ = np.histogram(ref_clean, bins=bin_edges)
    cur_counts, _ = np.histogram(cur_clean, bins=bin_edges)

    # Convert to proportions with smoothing epsilon
    ref_props = ref_counts / len(ref_clean)
    cur_props = cur_counts / len(cur_clean)

    # Replace zero proportions with epsilon and renormalize
    ref_props = np.maximum(ref_props, epsilon)
    cur_props = np.maximum(cur_props, epsilon)
    ref_props /= ref_props.sum()
    cur_props /= cur_props.sum()

    # Calculate PSI per bin: (Actual - Expected) * ln(Actual / Expected)
    bin_contributions = (cur_props - ref_props) * np.log(cur_props / ref_props)
    total_psi = float(np.sum(bin_contributions))

    # Interpret using documented industry/project heuristics
    if total_psi < PSI_STABLE_THRESHOLD:
        status = "stable"
        interpretation = "Distribution is stable (PSI < 0.10); minimal or no shift detected."
    elif total_psi < PSI_MODERATE_THRESHOLD:
        status = "moderate_shift"
        interpretation = "Moderate distribution shift (0.10 <= PSI < 0.20); monitoring recommended."
    else:
        status = "significant_shift"
        interpretation = "Significant distribution shift (PSI >= 0.20); investigation recommended."

    bin_details = []
    for i in range(len(ref_counts)):
        bin_details.append({
            "bin_index": i,
            "lower_edge": None if np.isneginf(bin_edges[i]) else float(bin_edges[i]),
            "upper_edge": None if np.isposinf(bin_edges[i + 1]) else float(bin_edges[i + 1]),
            "expected_proportion": round(float(ref_props[i]), 4),
            "actual_proportion": round(float(cur_props[i]), 4),
            "psi_contribution": round(float(bin_contributions[i]), 5),
        })

    return {
        "psi": round(total_psi, 4),
        "status": status,
        "interpretation": interpretation,
        "bin_count": len(bin_details),
        "bin_details": bin_details,
    }


def monitor_prediction_drift(
    reference_probabilities: np.ndarray | pd.Series,
    current_probabilities: np.ndarray | pd.Series,
    num_bins: int = 10,
) -> dict[str, Any]:
    """Assess prediction drift by comparing calibrated probability distributions."""
    ref_p = np.asarray(reference_probabilities, dtype=float)
    cur_p = np.asarray(current_probabilities, dtype=float)

    psi_res = calculate_psi(ref_p, cur_p, num_bins=num_bins)

    ref_mean = float(np.nanmean(ref_p))
    cur_mean = float(np.nanmean(cur_p))
    ref_median = float(np.nanmedian(ref_p))
    cur_median = float(np.nanmedian(cur_p))

    return {
        "drift_type": "prediction_drift",
        "metric": "PSI_and_location_shift",
        "psi": psi_res["psi"],
        "status": psi_res["status"],
        "interpretation": psi_res["interpretation"],
        "reference_summary": {
            "mean_pd": round(ref_mean, 4),
            "median_pd": round(ref_median, 4),
            "count": len(ref_p),
        },
        "current_summary": {
            "mean_pd": round(cur_mean, 4),
            "median_pd": round(cur_median, 4),
            "count": len(cur_p),
        },
        "location_shift": {
            "mean_delta": round(cur_mean - ref_mean, 4),
            "median_delta": round(cur_median - ref_median, 4),
        },
    }


def monitor_feature_drift(
    reference_df: pd.DataFrame,
    current_df: pd.DataFrame,
    features: list[str] | None = None,
    num_bins: int = 10,
) -> dict[str, Any]:
    """Scan key input features for covariate shift using Population Stability Index."""
    if features is None:
        # Default to common financial and credit numerical features
        features = [
            col for col in [
                "AMT_INCOME_TOTAL",
                "AMT_CREDIT",
                "AMT_ANNUITY",
                "AMT_GOODS_PRICE",
                "credit_to_income",
                "annuity_to_income",
                "employment_years",
                "DAYS_LAST_PHONE_CHANGE",
            ]
            if col in reference_df.columns and col in current_df.columns
        ]

    feature_results = {}
    flagged_features = []

    for feat in features:
        if feat in reference_df.columns and feat in current_df.columns:
            ref_vals = reference_df[feat].dropna()
            cur_vals = current_df[feat].dropna()
            if len(ref_vals) > 0 and len(cur_vals) > 0:
                psi_out = calculate_psi(ref_vals, cur_vals, num_bins=num_bins)
                feature_results[feat] = {
                    "psi": psi_out["psi"],
                    "status": psi_out["status"],
                    "interpretation": psi_out["interpretation"],
                }
                if psi_out["status"] != "stable":
                    flagged_features.append(feat)

    return {
        "drift_type": "data_drift",
        "features_evaluated": len(feature_results),
        "flagged_features": flagged_features,
        "results": feature_results,
    }
