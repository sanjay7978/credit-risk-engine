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


def _interpret_psi(total_psi: float) -> tuple[str, str]:
    """Label a PSI value using the documented industry/project heuristics."""
    if total_psi < PSI_STABLE_THRESHOLD:
        return "stable", "Distribution is stable (PSI < 0.10); minimal or no shift detected."
    if total_psi < PSI_MODERATE_THRESHOLD:
        return "moderate_shift", "Moderate distribution shift (0.10 <= PSI < 0.20); monitoring recommended."
    return "significant_shift", "Significant distribution shift (PSI >= 0.20); investigation recommended."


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

    status, interpretation = _interpret_psi(total_psi)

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


# ---------------------------------------------------------------------------------------
# Monitoring recorded traffic against a stored reference profile
#
# Production monitoring compares recent assessments with a reference population without
# shipping that population: the reference is stored as decile cut points and the share of
# reference observations in each bin (models/monitoring_reference.json).
# ---------------------------------------------------------------------------------------

MONITORED_FEATURES = [
    "AMT_INCOME_TOTAL",
    "AMT_CREDIT",
    "AMT_ANNUITY",
    "AMT_GOODS_PRICE",
    "credit_to_income",
    "annuity_to_income",
    "employment_years",
    "DAYS_LAST_PHONE_CHANGE",
]

# PSI on very small samples is mostly noise. Below MIN_PSI_SAMPLE it is not computed; below
# INDICATIVE_PSI_SAMPLE it is labelled indicative.
MIN_PSI_SAMPLE = 50
INDICATIVE_PSI_SAMPLE = 200


def _clean(values: np.ndarray | pd.Series | list[float]) -> np.ndarray:
    arr = np.asarray(pd.to_numeric(pd.Series(values), errors="coerce"), dtype=float)
    return arr[~np.isnan(arr)]


def build_reference_profile(values: np.ndarray | pd.Series | list[float], num_bins: int = 10) -> dict[str, Any]:
    """Summarize a reference distribution as quantile cut points and bin proportions."""
    clean = _clean(values)
    if len(clean) == 0:
        raise ValueError("Cannot build a reference profile from empty data.")
    edges = np.unique(np.percentile(clean, np.linspace(0, 100, num_bins + 1)))[1:-1]
    counts, _ = np.histogram(clean, bins=np.concatenate(([-np.inf], edges, [np.inf])))
    return {
        "edges": [float(e) for e in edges],
        "proportions": [round(float(c) / len(clean), 6) for c in counts],
        "count": int(len(clean)),
        "mean": round(float(np.mean(clean)), 6),
        "median": round(float(np.median(clean)), 6),
    }


def psi_against_profile(
    profile: dict[str, Any],
    current: np.ndarray | pd.Series | list[float],
    epsilon: float = 1e-4,
) -> dict[str, Any]:
    """PSI of current observations against a stored reference profile (same smoothing as calculate_psi)."""
    clean = _clean(current)
    if len(clean) == 0:
        raise ValueError("Cannot calculate PSI on empty current data.")
    edges = np.asarray(profile["edges"], dtype=float)
    bins = np.concatenate(([-np.inf], edges, [np.inf]))
    cur_counts, _ = np.histogram(clean, bins=bins)

    ref_props = np.maximum(np.asarray(profile["proportions"], dtype=float), epsilon)
    cur_props = np.maximum(cur_counts / len(clean), epsilon)
    ref_props /= ref_props.sum()
    cur_props /= cur_props.sum()
    contributions = (cur_props - ref_props) * np.log(cur_props / ref_props)
    total = float(np.sum(contributions))
    status, interpretation = _interpret_psi(total)

    return {
        "psi": round(total, 4),
        "status": status,
        "interpretation": interpretation,
        "current_count": int(len(clean)),
        "current_mean": round(float(np.mean(clean)), 6),
        "current_median": round(float(np.median(clean)), 6),
        "bin_details": [
            {
                "bin_index": i,
                "lower_edge": None if np.isneginf(bins[i]) else float(bins[i]),
                "upper_edge": None if np.isposinf(bins[i + 1]) else float(bins[i + 1]),
                "expected_proportion": round(float(ref_props[i]), 4),
                "actual_proportion": round(float(cur_props[i]), 4),
                "psi_contribution": round(float(contributions[i]), 5),
            }
            for i in range(len(cur_counts))
        ],
    }


def _numeric_where_possible(frame: pd.DataFrame) -> pd.DataFrame:
    """Coerce JSON-loaded columns to numbers unless that would lose values (categoricals)."""
    out = frame.copy()
    for column in out.columns:
        converted = pd.to_numeric(out[column], errors="coerce")
        if converted.notna().sum() == out[column].notna().sum():
            out[column] = converted
    return out


def traffic_drift_report(
    reference: dict[str, Any],
    applicants: list[dict[str, Any]],
    pds: list[float],
    decisions: list[str],
) -> dict[str, Any]:
    """Compare recorded assessments with the reference: input PSI, prediction PSI, decision mix.

    `applicants`, `pds` and `decisions` are parallel lists from the audit ledger.
    """
    from src.features import build_features

    n = len(pds)
    sample = "insufficient" if n < MIN_PSI_SAMPLE else "indicative" if n < INDICATIVE_PSI_SAMPLE else "adequate"

    features: list[dict[str, Any]] = []
    prediction: dict[str, Any] | None = None
    if n >= MIN_PSI_SAMPLE:
        frame = _numeric_where_possible(pd.DataFrame(applicants))
        engineered = build_features(frame)
        for name, profile in reference["features"].items():
            column = engineered[name] if name in engineered.columns else frame.get(name)
            if column is None or column.notna().sum() == 0:
                continue
            result = psi_against_profile(profile, column)
            features.append({
                "feature": name,
                "psi": result["psi"],
                "status": result["status"],
                "current_median": result["current_median"],
                "reference_median": profile["median"],
                "current_count": result["current_count"],
            })
        features.sort(key=lambda f: f["psi"], reverse=True)
        prediction = psi_against_profile(reference["prediction"], pds)
        prediction["reference_mean"] = reference["prediction"]["mean"]
        prediction["reference_median"] = reference["prediction"]["median"]

    order = ("APPROVE", "MANUAL_REVIEW", "REJECT")
    current_mix = {d: round(decisions.count(d) / n, 4) if n else 0.0 for d in order}

    return {
        "sample_size": n,
        "sample_status": sample,
        "min_sample": MIN_PSI_SAMPLE,
        "indicative_below": INDICATIVE_PSI_SAMPLE,
        "mean_pd": round(float(np.mean(pds)), 6) if n else None,
        "features": features,
        "prediction": prediction,
        "decision_mix": {"current": current_mix, "reference": reference["decision_mix"]},
    }
