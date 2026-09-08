"""Demographic fairness, disparate impact, and subgroup analysis module (Phase 5).

This module provides tools for evaluating model risk differentials and disparate impact
across demographic cohorts (e.g. age brackets derived from DAYS_BIRTH).

GOVERNANCE & FAIR LENDING DISCLAIMER:
This analysis is designed for diagnostic model governance, internal risk review, and bias
monitoring. Demographic attributes evaluated here (e.g., age) are intentionally EXCLUDED
from the production feature pipeline to prevent direct disparate treatment. Subgroup parity
metrics and the 80% (four-fifths) rule calculations do not constitute a formal legal or
regulatory certification under the Equal Credit Opportunity Act (ECOA/Regulation B) or
CFPB supervisory examinations.
"""

from __future__ import annotations

from typing import Any
import numpy as np
import pandas as pd


AGE_BRACKETS = ["< 25", "25-34", "35-49", "50-64", "65+"]


def categorize_age_days(days_birth: pd.Series | np.ndarray | list | float | int) -> pd.Series | str:
    """Map DAYS_BIRTH (negative integer/float) to standardized age cohort brackets.

    Brackets:
    - '< 25': Age < 25
    - '25-34': 25 <= Age < 35
    - '35-49': 35 <= Age < 50
    - '50-64': 50 <= Age < 65
    - '65+': Age >= 65
    """
    if isinstance(days_birth, (int, float, np.integer, np.floating)):
        age_years = -float(days_birth) / 365.25
        if age_years < 25:
            return "< 25"
        elif age_years < 35:
            return "25-34"
        elif age_years < 50:
            return "35-49"
        elif age_years < 65:
            return "50-64"
        else:
            return "65+"

    series = pd.Series(days_birth)
    age_years = -series / 365.25

    bins = [-np.inf, 25, 35, 50, 65, np.inf]
    labels = ["< 25", "25-34", "35-49", "50-64", "65+"]
    return pd.cut(age_years, bins=bins, labels=labels, right=False).astype(str)


def compute_subgroup_metrics(
    y_true: np.ndarray | pd.Series | list,
    y_pred_pds: np.ndarray | pd.Series | list,
    subgroups: np.ndarray | pd.Series | list,
    approve_threshold: float = 0.10,
    review_threshold: float = 0.20,
) -> dict[str, dict[str, Any]]:
    """Compute subgroup-level performance, approval rates, and error metrics.

    Parameters:
    - y_true: Ground truth binary target (1 for default, 0 for non-default).
    - y_pred_pds: Calibrated default probability predictions.
    - subgroups: Categorical subgroup identifier for each observation.
    - approve_threshold: Policy threshold below which applicant is APPROVED.
    - review_threshold: Policy threshold above which applicant is REJECTED.

    Returns:
    - Dictionary mapping subgroup name to comprehensive metrics dictionary.
    """
    df = pd.DataFrame({
        "y_true": np.asarray(y_true),
        "pd": np.asarray(y_pred_pds),
        "subgroup": np.asarray(subgroups, dtype=str),
    })

    total_pop = len(df)
    results: dict[str, dict[str, Any]] = {}

    for group_name, group_df in df.groupby("subgroup"):
        group_name = str(group_name)
        count = len(group_df)
        if count == 0:
            continue

        share = float(count / total_pop) if total_pop > 0 else 0.0
        mean_pd = float(group_df["pd"].mean())
        default_rate = float(group_df["y_true"].mean())

        # Decisions under policy thresholds
        approved = group_df["pd"] <= approve_threshold
        reviewed = (group_df["pd"] > approve_threshold) & (group_df["pd"] <= review_threshold)
        rejected = group_df["pd"] > review_threshold

        approve_count = int(approved.sum())
        review_count = int(reviewed.sum())
        reject_count = int(rejected.sum())

        approve_rate = float(approve_count / count)
        review_rate = float(review_count / count)
        reject_rate = float(reject_count / count)

        # Non-defaulters (y_true == 0)
        non_defaulters = group_df[group_df["y_true"] == 0]
        nd_count = len(non_defaulters)
        if nd_count > 0:
            fpr_rejected = float((non_defaulters["pd"] > review_threshold).sum() / nd_count)
            fpr_flagged = float((non_defaulters["pd"] > approve_threshold).sum() / nd_count)
        else:
            fpr_rejected = 0.0
            fpr_flagged = 0.0

        # Defaulters (y_true == 1)
        defaulters = group_df[group_df["y_true"] == 1]
        d_count = len(defaulters)
        if d_count > 0:
            fnr_approved = float((defaulters["pd"] <= approve_threshold).sum() / d_count)
        else:
            fnr_approved = 0.0

        results[group_name] = {
            "count": count,
            "share_of_population": round(share, 4),
            "mean_calibrated_pd": round(mean_pd, 4),
            "actual_default_rate": round(default_rate, 4),
            "approve_count": approve_count,
            "approve_rate": round(approve_rate, 4),
            "review_count": review_count,
            "review_rate": round(review_rate, 4),
            "reject_count": reject_count,
            "reject_rate": round(reject_rate, 4),
            "fpr_rejected": round(fpr_rejected, 4),
            "fpr_flagged": round(fpr_flagged, 4),
            "fnr_approved": round(fnr_approved, 4),
        }

    return results


def compute_disparate_impact(
    subgroup_metrics: dict[str, dict[str, Any]],
    reference_group: str = "35-49",
) -> dict[str, dict[str, Any]]:
    """Compute Disparate Impact (Selection Rate Ratio) relative to reference demographic group.

    Under the EEOC 4/5ths (80%) rule heuristic, a selection rate for any group which is less
    than four-fifths (80%) of the rate for the group with the highest rate is regarded as evidence
    of adverse impact.

    Parameters:
    - subgroup_metrics: Output from compute_subgroup_metrics().
    - reference_group: Group identifier to treat as denominator benchmark.

    Returns:
    - Dictionary with disparate impact metrics per group.
    """
    if reference_group not in subgroup_metrics:
        # Fallback to group with highest sample count or highest approval rate
        if subgroup_metrics:
            reference_group = max(subgroup_metrics.keys(), key=lambda k: subgroup_metrics[k]["count"])
        else:
            return {}

    ref_approve_rate = subgroup_metrics[reference_group]["approve_rate"]
    ref_reject_rate = subgroup_metrics[reference_group]["reject_rate"]
    ref_mean_pd = subgroup_metrics[reference_group]["mean_calibrated_pd"]

    di_results: dict[str, dict[str, Any]] = {}

    for group, metrics in subgroup_metrics.items():
        grp_approve_rate = metrics["approve_rate"]
        grp_reject_rate = metrics["reject_rate"]
        grp_mean_pd = metrics["mean_calibrated_pd"]

        # Selection rate ratio (Approval Ratio)
        if ref_approve_rate > 0:
            selection_ratio = round(grp_approve_rate / ref_approve_rate, 4)
        else:
            selection_ratio = 1.0 if grp_approve_rate == 0 else np.nan

        # 80% rule pass flag
        four_fifths_pass = bool(selection_ratio >= 0.80)

        # Rejection ratio
        if ref_reject_rate > 0:
            rejection_ratio = round(grp_reject_rate / ref_reject_rate, 4)
        else:
            rejection_ratio = 1.0 if grp_reject_rate == 0 else np.nan

        # Mean PD ratio
        if ref_mean_pd > 0:
            pd_ratio = round(grp_mean_pd / ref_mean_pd, 4)
        else:
            pd_ratio = 1.0

        di_results[group] = {
            "reference_group": reference_group,
            "group_approve_rate": grp_approve_rate,
            "reference_approve_rate": ref_approve_rate,
            "disparate_impact_ratio": selection_ratio,
            "four_fifths_rule_pass": four_fifths_pass,
            "relative_rejection_ratio": rejection_ratio,
            "relative_pd_ratio": pd_ratio,
        }

    return di_results


def summarize_fairness_findings(
    subgroup_metrics: dict[str, dict[str, Any]],
    disparate_impact: dict[str, dict[str, Any]],
    reference_group: str = "35-49",
) -> dict[str, Any]:
    """Compile structured diagnostic fairness summary."""
    adversely_impacted_groups = [
        grp for grp, di in disparate_impact.items()
        if not di.get("four_fifths_rule_pass", True)
    ]

    return {
        "reference_group": reference_group,
        "subgroup_metrics": subgroup_metrics,
        "disparate_impact": disparate_impact,
        "adversely_impacted_groups_under_80pct_rule": adversely_impacted_groups,
        "fair_lending_disclaimer": (
            "Diagnostic demographic analysis for model risk management. "
            "Does not constitute legal Fair Lending certification or ECOA compliance."
        ),
    }
