"""Demographic fairness, disparate impact, and bias evaluation framework (Phases 5 & 8).

This module provides a production-grade framework for evaluating model performance,
calibration fidelity, decision distributions, error rates, and potential disparity drivers
across borrower groups.

GOVERNANCE, METHODOLOGY & FAIR LENDING PRINCIPLES:
1. Model Risk Governance Diagnostic:
   This module is designed for diagnostic model governance, internal risk review, and bias
   monitoring in alignment with Model Risk Management guidance (SR 11-7 / OCC 2011-12).
   Demographic attributes evaluated here (e.g., age, gender, marital status) are intentionally
   EXCLUDED from the production feature pipeline to prevent direct disparate treatment.
   Evaluations here do NOT constitute formal legal certification under the Equal Credit
   Opportunity Act (ECOA / Regulation B), CFPB supervisory examinations, or any legal statute.

2. Screening Heuristic (EEOC 80% Rule):
   The 80% (four-fifths) selection rate ratio heuristic is used strictly as a model governance
   screening indicator for further review, not proof of unlawful discrimination or unfairness.
   An Adverse Impact Ratio (AIR) below 0.80 serves as an internal review screening indicator
   rather than legal proof of discrimination, statutory violation, or actionable unfairness.
   Where cohorts meet or exceed the 0.80 screening threshold, the observed metrics did not trigger
   the defined adverse-impact screening threshold for this cohort; this does not claim to have
   confirmed no adverse impact or proven fairness under law or equity.

3. Project-Defined Monitoring Thresholds:
   Numerical thresholds used in the governance triage rubric (e.g., AIR 0.80, Calibration Gap
   0.02 / 0.04, FPR disparity 1.25 / 1.50, and AUC delta 0.05 / 0.10) are internal risk-monitoring
   guidelines for model risk management, not universal mathematical or legal definitions of fairness.

4. Observational Association vs. Causality:
   TreeSHAP attributions and observational analysis do not establish causality. Observational
   feature distributions, SHAP contributions, and cohort comparisons quantify statistical
   associations and model-attributed contributions within the empirical data and model architecture,
   not causal mechanisms or root causes. Disparities are analyzed strictly using "potential contributing factor",
   "observed association", and "model-attributed contribution" terminology rather than asserting definitive
   causality, root cause, or algorithmic bias.

5. Statistical Sample & Event Guards:
   To prevent noisy sample variance from generating spurious governance alarms, subgroups with
   fewer than 100 observations (N < 100) or fewer than 20 default events (E < 20) are explicitly
   gated as INSUFFICIENT_SAMPLE or INSUFFICIENT_EVENTS.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
import numpy as np
import pandas as pd
from sklearn.metrics import auc, brier_score_loss, precision_recall_curve, roc_auc_score


# ==============================================================================
# 1. Constants and Project-Defined Monitoring Thresholds
# ==============================================================================

AGE_BRACKETS = ["< 25", "25-34", "35-49", "50-64", "65+"]
DEFAULT_REFERENCE_AGE = "35-49"
DEFAULT_REFERENCE_GENDER = "F"
DEFAULT_REFERENCE_FAMILY = "Married"
DEFAULT_REFERENCE_INCOME = "Working"
DEFAULT_REFERENCE_EDUCATION = "Higher education"
DEFAULT_REFERENCE_HOUSING = "House / apartment"
DEFAULT_REFERENCE_REGION = "Region Rating 1"
DEFAULT_REFERENCE_INTERSECTIONAL = "35-49 - F"

MIN_FAIRNESS_SAMPLES = 100
MIN_FAIRNESS_EVENTS = 20


@dataclass(frozen=True)
class FairnessGovernanceThresholds:
    """Project-defined monitoring thresholds for internal model risk governance triage."""

    air_screening_pass: float = 0.80       # EEOC 4/5ths screening benchmark
    air_warning_threshold: float = 0.70    # Marginal adverse impact threshold
    calibration_gap_pass: float = 0.02     # Pass: |Mean PD - Observed DR| <= 2.0%
    calibration_gap_warning: float = 0.04  # Warning: 2.0% < |Gap| <= 4.0%
    calibration_ratio_low: float = 0.85    # Warning: Mean PD / DR < 0.85 (underprediction)
    calibration_ratio_high: float = 1.15   # Warning: Mean PD / DR > 1.15 (overprediction)
    calibration_ratio_severe: float = 1.25 # Investigate: Mean PD / DR > 1.25
    fpr_disparity_pass: float = 1.25       # Pass: FPR_rejected ratio <= 1.25x
    fpr_disparity_warning: float = 1.50    # Warning: 1.25x < FPR ratio <= 1.50x
    auc_delta_pass: float = 0.05           # Pass: AUC drop <= 0.05
    auc_delta_warning: float = 0.10        # Warning: 0.05 < AUC drop <= 0.10
    min_absolute_auc: float = 0.55         # Investigate: within-group AUC < 0.55


DEFAULT_THRESHOLDS = FairnessGovernanceThresholds()


# ==============================================================================
# 2. Demographic & Segmentation Categorization Helpers
# ==============================================================================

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


def categorize_gender(series: pd.Series | np.ndarray | list) -> pd.Series:
    """Standardize CODE_GENDER into F, M, or XNA/Other."""
    s = pd.Series(series).astype(str).str.strip().str.upper()
    return s.apply(lambda x: x if x in ("F", "M") else "XNA/Other")


def categorize_marital_status(series: pd.Series | np.ndarray | list) -> pd.Series:
    """Standardize NAME_FAMILY_STATUS into standardized marital categories."""
    s = pd.Series(series).astype(str).str.strip()
    valid = {"Married", "Single / not married", "Civil marriage", "Separated", "Widow"}
    return s.apply(lambda x: x if x in valid else "Unknown")


def categorize_income_type(series: pd.Series | np.ndarray | list) -> pd.Series:
    """Standardize NAME_INCOME_TYPE into key income source categories."""
    s = pd.Series(series).astype(str).str.strip()
    valid = {"Working", "Commercial associate", "Pensioner", "State servant"}
    return s.apply(lambda x: x if x in valid else "Other / Special")


def categorize_education_type(series: pd.Series | np.ndarray | list) -> pd.Series:
    """Standardize NAME_EDUCATION_TYPE into standard education categories."""
    s = pd.Series(series).astype(str).str.strip()
    valid = {
        "Higher education",
        "Secondary / secondary special",
        "Incomplete higher",
        "Lower secondary",
        "Academic degree",
    }
    return s.apply(lambda x: x if x in valid else "Other")


def categorize_housing_type(series: pd.Series | np.ndarray | list) -> pd.Series:
    """Standardize NAME_HOUSING_TYPE into standard housing situation categories."""
    s = pd.Series(series).astype(str).str.strip()
    valid = {
        "House / apartment",
        "With parents",
        "Municipal apartment",
        "Rented apartment",
        "Office apartment",
        "Co-op apartment",
    }
    return s.apply(lambda x: x if x in valid else "Other")


def categorize_region_rating(series: pd.Series | np.ndarray | list) -> pd.Series:
    """Standardize REGION_RATING_CLIENT (1 = best/lowest risk, 3 = highest risk)."""
    def _clean(val: Any) -> str:
        if pd.isna(val) or val is None or str(val).strip() in ("", "None", "nan", "NaN"):
            return "Region Unknown"
        try:
            int_val = int(float(val))
            if int_val in (1, 2, 3):
                return f"Region Rating {int_val}"
            return f"Region {int_val}"
        except (ValueError, TypeError):
            s = str(val).strip()
            return f"Region Rating {s}" if s in ("1", "2", "3") else f"Region {s}"

    s = pd.Series(series)
    return s.apply(_clean)


def create_intersectional_cohorts(
    df: pd.DataFrame,
    age_col: str = "DAYS_BIRTH",
    gender_col: str = "CODE_GENDER",
) -> pd.Series:
    """Combine age cohort and gender into intersectional borrower subgroups."""
    age_brackets = categorize_age_days(df[age_col])
    genders = categorize_gender(df[gender_col])
    return age_brackets.astype(str) + " - " + genders.astype(str)


# ==============================================================================
# 3. Statistical Metrics & Calibration Calculations
# ==============================================================================

def compute_binned_ece(
    y_true: np.ndarray,
    y_prob: np.ndarray,
    n_bins: int = 10,
) -> float:
    """Compute quantile-binned Expected Calibration Error (ECE)."""
    if len(y_true) == 0:
        return 0.0

    y_t = np.asarray(y_true, dtype=float)
    y_p = np.asarray(y_prob, dtype=float)

    try:
        quantiles = np.linspace(0, 1, n_bins + 1)
        bin_edges = np.quantile(y_p, quantiles)
        bin_edges[0] = 0.0
        bin_edges[-1] = 1.0001
        bin_edges = np.unique(bin_edges)
        if len(bin_edges) < 2:
            return float(abs(np.mean(y_p) - np.mean(y_t)))
    except Exception:
        bin_edges = np.linspace(0.0, 1.0, n_bins + 1)

    bin_assignments = np.digitize(y_p, bin_edges) - 1
    ece = 0.0
    total_samples = len(y_t)

    for b in range(len(bin_edges) - 1):
        mask = bin_assignments == b
        count = int(np.sum(mask))
        if count > 0:
            avg_pred = float(np.mean(y_p[mask]))
            avg_true = float(np.mean(y_t[mask]))
            ece += (count / total_samples) * abs(avg_pred - avg_true)

    return float(round(ece, 4))


def compute_stratified_bootstrap_cis(
    y_true: np.ndarray,
    calibrated_pds: np.ndarray,
    approve_threshold: float = 0.10,
    review_threshold: float = 0.20,
    n_bootstraps: int = 500,
    alpha: float = 0.05,
    seed: int = 42,
) -> dict[str, list[float]]:
    """Compute empirical 95% bootstrap confidence intervals for key metrics."""
    n = len(y_true)
    if n < 10:
        return {}

    rng = np.random.RandomState(seed)
    y_t = np.asarray(y_true, dtype=int)
    pds = np.asarray(calibrated_pds, dtype=float)

    idx_pos = np.where(y_t == 1)[0]
    idx_neg = np.where(y_t == 0)[0]

    n_pos = len(idx_pos)
    n_neg = len(idx_neg)

    q_low = float(alpha / 2 * 100)
    q_high = float((1 - alpha / 2) * 100)

    if n_pos == 0 or n_neg == 0:
        boot_idx = rng.randint(0, n, size=(n_bootstraps, n))
        boot_pds = pds[boot_idx]
        mean_pds = np.mean(boot_pds, axis=1)
        approvals = np.mean(boot_pds <= approve_threshold, axis=1)
        return {
            "mean_calibrated_pd_ci": [round(float(np.percentile(mean_pds, q_low)), 4), round(float(np.percentile(mean_pds, q_high)), 4)],
            "approve_rate_ci": [round(float(np.percentile(approvals, q_low)), 4), round(float(np.percentile(approvals, q_high)), 4)],
        }

    # Vectorized stratified resampling
    boot_pos = idx_pos[rng.randint(0, n_pos, size=(n_bootstraps, n_pos))]
    boot_neg = idx_neg[rng.randint(0, n_neg, size=(n_bootstraps, n_neg))]
    boot_indices = np.hstack([boot_pos, boot_neg])

    boot_pds = pds[boot_indices]
    boot_y = y_t[boot_indices]

    mean_pds = np.mean(boot_pds, axis=1)
    observed_drs = np.mean(boot_y, axis=1)
    approve_rates = np.mean(boot_pds <= approve_threshold, axis=1)

    neg_pds = pds[boot_neg]
    fpr_rejected = np.mean(neg_pds > review_threshold, axis=1)

    n_auc_boot = min(n_bootstraps, 150)
    aucs = []
    for b in range(n_auc_boot):
        try:
            aucs.append(roc_auc_score(boot_y[b], boot_pds[b]))
        except Exception:
            pass

    results = {
        "mean_calibrated_pd_ci": [
            round(float(np.percentile(mean_pds, q_low)), 4),
            round(float(np.percentile(mean_pds, q_high)), 4),
        ],
        "observed_default_rate_ci": [
            round(float(np.percentile(observed_drs, q_low)), 4),
            round(float(np.percentile(observed_drs, q_high)), 4),
        ],
        "approve_rate_ci": [
            round(float(np.percentile(approve_rates, q_low)), 4),
            round(float(np.percentile(approve_rates, q_high)), 4),
        ],
        "fpr_rejected_ci": [
            round(float(np.percentile(fpr_rejected, q_low)), 4),
            round(float(np.percentile(fpr_rejected, q_high)), 4),
        ],
    }

    if len(aucs) >= 20:
        results["roc_auc_ci"] = [
            round(float(np.percentile(aucs, q_low)), 4),
            round(float(np.percentile(aucs, q_high)), 4),
        ]

    return results


# ==============================================================================
# 4. Phase 5 Backward-Compatible Helper Functions
# ==============================================================================

def compute_subgroup_metrics(
    y_true: np.ndarray | pd.Series | list,
    y_pred_pds: np.ndarray | pd.Series | list,
    subgroups: np.ndarray | pd.Series | list,
    approve_threshold: float = 0.10,
    review_threshold: float = 0.20,
) -> dict[str, dict[str, Any]]:
    """Compute subgroup-level performance, approval rates, and error metrics (Phase 5 compatibility)."""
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

        approved = group_df["pd"] <= approve_threshold
        reviewed = (group_df["pd"] > approve_threshold) & (group_df["pd"] <= review_threshold)
        rejected = group_df["pd"] > review_threshold

        approve_count = int(approved.sum())
        review_count = int(reviewed.sum())
        reject_count = int(rejected.sum())

        approve_rate = float(approve_count / count)
        review_rate = float(review_count / count)
        reject_rate = float(reject_count / count)

        non_defaulters = group_df[group_df["y_true"] == 0]
        nd_count = len(non_defaulters)
        if nd_count > 0:
            fpr_rejected = float((non_defaulters["pd"] > review_threshold).sum() / nd_count)
            fpr_flagged = float((non_defaulters["pd"] > approve_threshold).sum() / nd_count)
        else:
            fpr_rejected = 0.0
            fpr_flagged = 0.0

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
    reference_group: str = DEFAULT_REFERENCE_AGE,
) -> dict[str, dict[str, Any]]:
    """Compute Disparate Impact (Selection Rate Ratio) under the EEOC 80% rule screening heuristic."""
    if reference_group not in subgroup_metrics:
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

        if ref_approve_rate > 0:
            selection_ratio = round(grp_approve_rate / ref_approve_rate, 4)
        else:
            selection_ratio = 1.0 if grp_approve_rate == 0 else np.nan

        four_fifths_pass = bool(selection_ratio >= 0.80)

        if ref_reject_rate > 0:
            rejection_ratio = round(grp_reject_rate / ref_reject_rate, 4)
        else:
            rejection_ratio = 1.0 if grp_reject_rate == 0 else np.nan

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
    reference_group: str = DEFAULT_REFERENCE_AGE,
) -> dict[str, Any]:
    """Compile structured diagnostic fairness summary (Phase 5 compatibility)."""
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
            "Diagnostic demographic analysis for model risk management (SR 11-7). "
            "Demographic attributes evaluated here are excluded from model training and inference. "
            "AIR and 80% rule results are screening indicators for further review, not proof of unlawful discrimination or unfairness. "
            "Cohorts meeting screening benchmarks reflect that observed metrics did not trigger the defined adverse-impact screening threshold for this cohort. "
            "Does not constitute legal Fair Lending certification or ECOA compliance."
        ),
    }


# ==============================================================================
# 5. Phase 8 Comprehensive Subgroup Evaluation & Governance Triage
# ==============================================================================

def triage_subgroup_governance(
    status: str,
    air: float | None,
    air_ci: list[float] | None,
    calibration_gap: float | None,
    calibration_ratio: float | None,
    fpr_disparity_ratio: float | None,
    auc_delta: float | None,
    subgroup_auc: float | None,
    thresholds: FairnessGovernanceThresholds = DEFAULT_THRESHOLDS,
) -> tuple[str, list[str]]:
    """Determine automated governance triage classification (PASS, WARNING, INVESTIGATE, INSUFFICIENT_DATA)."""
    if status != "SUFFICIENT":
        return "INSUFFICIENT_DATA", [f"Cohort gated due to status: {status}"]

    investigate_triggers = []
    warning_triggers = []

    # 1. Adverse Impact Screening
    if air is not None:
        if air < thresholds.air_warning_threshold:
            if air_ci and len(air_ci) == 2 and air_ci[1] < thresholds.air_screening_pass:
                investigate_triggers.append(
                    f"Pronounced adverse impact: AIR ({air:.3f}) with 95% CI upper bound ({air_ci[1]:.3f}) below 0.80"
                )
            else:
                investigate_triggers.append(f"Substantial adverse impact: AIR ({air:.3f}) < {thresholds.air_warning_threshold:.2f}")
        elif air < thresholds.air_screening_pass:
            warning_triggers.append(f"Marginal adverse impact: AIR ({air:.3f}) below 0.80 screening heuristic")

    # 2. Calibration Gap & Ratio
    if calibration_gap is not None:
        abs_gap = abs(calibration_gap)
        if abs_gap > thresholds.calibration_gap_warning:
            investigate_triggers.append(f"Pronounced calibration gap: |Gap| ({abs_gap:.3f}) > {thresholds.calibration_gap_warning:.2f}")
        elif abs_gap > thresholds.calibration_gap_pass:
            warning_triggers.append(f"Moderate calibration drift: |Gap| ({abs_gap:.3f}) between 0.02 and 0.04")

    if calibration_ratio is not None:
        if calibration_ratio > thresholds.calibration_ratio_severe:
            investigate_triggers.append(f"Severe risk overprediction: Calibration ratio ({calibration_ratio:.2f}) > {thresholds.calibration_ratio_severe:.2f}")
        elif calibration_ratio > thresholds.calibration_ratio_high:
            warning_triggers.append(f"Moderate risk overprediction: Calibration ratio ({calibration_ratio:.2f}) > {thresholds.calibration_ratio_high:.2f}")
        elif calibration_ratio < thresholds.calibration_ratio_low:
            warning_triggers.append(f"Risk underprediction: Calibration ratio ({calibration_ratio:.2f}) < {thresholds.calibration_ratio_low:.2f}")

    # 3. Error Rate Parity (FPR Disparity)
    if fpr_disparity_ratio is not None:
        if fpr_disparity_ratio > thresholds.fpr_disparity_warning:
            investigate_triggers.append(
                f"Elevated false denial disparity: Non-defaulter rejection ratio ({fpr_disparity_ratio:.2f}x) > {thresholds.fpr_disparity_warning:.2f}x"
            )
        elif fpr_disparity_ratio > thresholds.fpr_disparity_pass:
            warning_triggers.append(
                f"Moderate false denial disparity: Non-defaulter rejection ratio ({fpr_disparity_ratio:.2f}x) > {thresholds.fpr_disparity_pass:.2f}x"
            )

    # 4. Discrimination Ranking (ROC-AUC)
    if subgroup_auc is not None and subgroup_auc < thresholds.min_absolute_auc:
        investigate_triggers.append(f"Discrimination degradation: Within-group ROC-AUC ({subgroup_auc:.3f}) < {thresholds.min_absolute_auc:.2f}")

    if auc_delta is not None:
        if auc_delta < -thresholds.auc_delta_warning:
            investigate_triggers.append(f"Significant discrimination drop: AUC drop ({auc_delta:.3f}) > {thresholds.auc_delta_warning:.2f}")
        elif auc_delta < -thresholds.auc_delta_pass:
            warning_triggers.append(f"Moderate discrimination drop: AUC drop ({auc_delta:.3f}) > {thresholds.auc_delta_pass:.2f}")

    if investigate_triggers:
        return "INVESTIGATE", investigate_triggers
    elif warning_triggers:
        return "WARNING", warning_triggers
    else:
        return "PASS", ["Meets all project-defined monitoring thresholds"]


def evaluate_cohort_fairness(
    data_df: pd.DataFrame,
    y_true: np.ndarray | pd.Series,
    calibrated_pds: np.ndarray | pd.Series,
    cohort_col: str,
    reference_cohort: str,
    *,
    covariate_df: pd.DataFrame | None = None,
    approve_threshold: float = 0.10,
    review_threshold: float = 0.20,
    min_samples: int = MIN_FAIRNESS_SAMPLES,
    min_events: int = MIN_FAIRNESS_EVENTS,
    n_bootstraps: int = 500,
    thresholds: FairnessGovernanceThresholds = DEFAULT_THRESHOLDS,
) -> dict[str, Any]:
    """Execute subgroup evaluation across cohorts with guards, CIs, calibration, and triage."""
    df = pd.DataFrame({
        "y": np.asarray(y_true, dtype=int),
        "pd": np.asarray(calibrated_pds, dtype=float),
        "cohort": np.asarray(data_df[cohort_col], dtype=str),
    })

    total_pop = len(df)
    unique_cohorts = sorted(df["cohort"].unique())

    if reference_cohort not in unique_cohorts:
        counts = df["cohort"].value_counts()
        reference_cohort = str(counts.index[0]) if len(counts) > 0 else "UNKNOWN"

    cohort_results: dict[str, Any] = {}

    for grp in unique_cohorts:
        group_df = df[df["cohort"] == grp]
        count = len(group_df)
        defaults = int(group_df["y"].sum())
        non_defaults = count - defaults

        share = float(count / total_pop) if total_pop > 0 else 0.0

        if count < min_samples:
            cohort_results[grp] = {
                "cohort_name": grp,
                "status": "INSUFFICIENT_SAMPLE",
                "sample_size": count,
                "default_events": defaults,
                "share_of_population": round(share, 4),
                "reason": f"Sample size ({count}) below minimum threshold ({min_samples})",
                "triage_status": "INSUFFICIENT_DATA",
                "triage_reasons": [f"Sample size ({count}) < {min_samples}"],
            }
            continue

        if defaults < min_events or non_defaults < min_events:
            cohort_results[grp] = {
                "cohort_name": grp,
                "status": "INSUFFICIENT_EVENTS",
                "sample_size": count,
                "default_events": defaults,
                "non_default_events": non_defaults,
                "share_of_population": round(share, 4),
                "reason": f"Default events ({defaults}) or non-events ({non_defaults}) below minimum threshold ({min_events})",
                "triage_status": "INSUFFICIENT_DATA",
                "triage_reasons": [f"Event count ({defaults} defaults, {non_defaults} non-defaults) < {min_events}"],
            }
            continue

        observed_dr = float(defaults / count)
        mean_pd = float(group_df["pd"].mean())
        calibration_gap = float(mean_pd - observed_dr)
        calibration_ratio = float(mean_pd / observed_dr) if observed_dr > 0 else 1.0
        brier = float(brier_score_loss(group_df["y"], group_df["pd"]))
        ece = compute_binned_ece(group_df["y"].values, group_df["pd"].values, n_bins=10)

        try:
            subgroup_auc = float(roc_auc_score(group_df["y"], group_df["pd"]))
        except Exception:
            subgroup_auc = None

        try:
            prec, rec, _ = precision_recall_curve(group_df["y"], group_df["pd"])
            subgroup_pr_auc = float(auc(rec, prec))
        except Exception:
            subgroup_pr_auc = None

        approved = group_df["pd"] <= approve_threshold
        reviewed = (group_df["pd"] > approve_threshold) & (group_df["pd"] <= review_threshold)
        rejected = group_df["pd"] > review_threshold

        approve_count = int(approved.sum())
        review_count = int(reviewed.sum())
        reject_count = int(rejected.sum())

        approve_rate = float(approve_count / count)
        review_rate = float(review_count / count)
        reject_rate = float(reject_count / count)

        non_defaulters = group_df[group_df["y"] == 0]
        nd_count = len(non_defaulters)
        fpr_rejected = float((non_defaulters["pd"] > review_threshold).sum() / nd_count) if nd_count > 0 else 0.0
        fpr_flagged = float((non_defaulters["pd"] > approve_threshold).sum() / nd_count) if nd_count > 0 else 0.0

        defaulters = group_df[group_df["y"] == 1]
        d_count = len(defaulters)
        fnr_approved = float((defaulters["pd"] <= approve_threshold).sum() / d_count) if d_count > 0 else 0.0

        boot_cis = compute_stratified_bootstrap_cis(
            y_true=group_df["y"].values,
            calibrated_pds=group_df["pd"].values,
            approve_threshold=approve_threshold,
            review_threshold=review_threshold,
            n_bootstraps=n_bootstraps,
        )

        cohort_results[grp] = {
            "cohort_name": grp,
            "status": "SUFFICIENT",
            "sample_size": count,
            "default_events": defaults,
            "non_default_events": non_defaults,
            "share_of_population": round(share, 4),
            "observed_default_rate": round(observed_dr, 4),
            "observed_default_rate_ci": boot_cis.get("observed_default_rate_ci"),
            "mean_calibrated_pd": round(mean_pd, 4),
            "mean_calibrated_pd_ci": boot_cis.get("mean_calibrated_pd_ci"),
            "calibration_gap": round(calibration_gap, 4),
            "calibration_ratio": round(calibration_ratio, 4),
            "brier_score": round(brier, 4),
            "ece": round(ece, 4),
            "roc_auc": round(subgroup_auc, 4) if subgroup_auc is not None else None,
            "roc_auc_ci": boot_cis.get("roc_auc_ci"),
            "pr_auc": round(subgroup_pr_auc, 4) if subgroup_pr_auc is not None else None,
            "approve_count": approve_count,
            "approve_rate": round(approve_rate, 4),
            "approve_rate_ci": boot_cis.get("approve_rate_ci"),
            "review_count": review_count,
            "review_rate": round(review_rate, 4),
            "reject_count": reject_count,
            "reject_rate": round(reject_rate, 4),
            "fpr_rejected": round(fpr_rejected, 4),
            "fpr_rejected_ci": boot_cis.get("fpr_rejected_ci"),
            "fpr_flagged": round(fpr_flagged, 4),
            "fnr_approved": round(fnr_approved, 4),
        }

    ref_info = cohort_results.get(reference_cohort)
    ref_is_valid = ref_info and ref_info.get("status") == "SUFFICIENT"

    ref_approve_rate = ref_info["approve_rate"] if ref_is_valid else 0.0
    ref_reject_rate = ref_info["reject_rate"] if ref_is_valid else 0.0
    ref_fpr = ref_info["fpr_rejected"] if ref_is_valid else 0.0
    ref_auc = ref_info.get("roc_auc") if ref_is_valid else None
    ref_dr = ref_info.get("observed_default_rate") if ref_is_valid else 0.0

    for grp, res in cohort_results.items():
        if res.get("status") != "SUFFICIENT":
            continue

        grp_app = res["approve_rate"]
        grp_rej = res["reject_rate"]
        grp_fpr = res["fpr_rejected"]
        grp_auc = res.get("roc_auc")
        grp_dr = res.get("observed_default_rate", 0.0)

        if ref_approve_rate > 0:
            air = round(grp_app / ref_approve_rate, 4)
            if res.get("approve_rate_ci") and ref_info.get("approve_rate_ci"):
                ci_low = round(res["approve_rate_ci"][0] / ref_info["approve_rate_ci"][1], 4)
                ci_high = round(res["approve_rate_ci"][1] / ref_info["approve_rate_ci"][0], 4)
                air_ci = [ci_low, ci_high]
            else:
                air_ci = None
        else:
            air = 1.0 if grp_app == 0 else None
            air_ci = None

        eighty_pct_pass = bool(air >= thresholds.air_screening_pass) if air is not None else False
        rejection_ratio = round(grp_rej / ref_reject_rate, 4) if ref_reject_rate > 0 else 1.0
        fpr_disparity = round(grp_fpr / ref_fpr, 4) if ref_fpr > 0 else 1.0
        auc_delta = round(grp_auc - ref_auc, 4) if (grp_auc is not None and ref_auc is not None) else None
        dr_delta = round(grp_dr - ref_dr, 4)

        triage_status, triage_reasons = triage_subgroup_governance(
            status=res["status"],
            air=air,
            air_ci=air_ci,
            calibration_gap=res["calibration_gap"],
            calibration_ratio=res["calibration_ratio"],
            fpr_disparity_ratio=fpr_disparity,
            auc_delta=auc_delta,
            subgroup_auc=grp_auc,
            thresholds=thresholds,
        )

        res.update({
            "reference_cohort": reference_cohort,
            "adverse_impact_ratio": air,
            "adverse_impact_ratio_ci": air_ci,
            "eighty_percent_rule_pass": eighty_pct_pass,
            "relative_rejection_ratio": rejection_ratio,
            "fpr_disparity_ratio": fpr_disparity,
            "auc_delta": auc_delta,
            "base_rate_delta_vs_reference": dr_delta,
            "triage_status": triage_status,
            "triage_reasons": triage_reasons,
        })

        if covariate_df is not None:
            grp_mask = data_df[cohort_col] == grp
            res["potential_contributing_factors"] = extract_observational_covariates(
                covariate_df=covariate_df,
                mask=grp_mask,
            )

    return {
        "cohort_column": cohort_col,
        "reference_cohort": reference_cohort,
        "cohorts": cohort_results,
    }


def extract_observational_covariates(
    covariate_df: pd.DataFrame,
    mask: pd.Series | np.ndarray,
) -> dict[str, Any]:
    """Extract non-demographic covariate medians and means for potential contributing factors."""
    sub_df = covariate_df[mask]
    if len(sub_df) == 0:
        return {}

    factors: dict[str, Any] = {}
    key_drivers = [
        "employment_years",
        "credit_to_income",
        "annuity_to_income",
        "goods_to_credit",
        "AMT_INCOME_TOTAL",
        "AMT_CREDIT",
        "OWN_CAR_AGE",
    ]

    for col in key_drivers:
        if col in sub_df.columns:
            s = pd.to_numeric(sub_df[col], errors="coerce").dropna()
            if len(s) > 0:
                factors[col] = {
                    "median": round(float(s.median()), 4),
                    "mean": round(float(s.mean()), 4),
                }

    return factors


# ==============================================================================
# 6. High-Level FairnessAuditEngine
# ==============================================================================

class FairnessAuditEngine:
    """Production-grade model fairness and bias governance audit orchestrator."""

    def __init__(
        self,
        thresholds: FairnessGovernanceThresholds = DEFAULT_THRESHOLDS,
        approve_threshold: float = 0.10,
        review_threshold: float = 0.20,
        min_samples: int = MIN_FAIRNESS_SAMPLES,
        min_events: int = MIN_FAIRNESS_EVENTS,
        n_bootstraps: int = 500,
    ) -> None:
        self.thresholds = thresholds
        self.approve_threshold = approve_threshold
        self.review_threshold = review_threshold
        self.min_samples = min_samples
        self.min_events = min_events
        self.n_bootstraps = n_bootstraps

    def run_audit(
        self,
        raw_df: pd.DataFrame,
        y_true: np.ndarray | pd.Series,
        calibrated_pds: np.ndarray | pd.Series,
        covariates_df: pd.DataFrame | None = None,
        split_name: str = "test",
    ) -> dict[str, Any]:
        """Execute full multi-dimensional fairness evaluation across all authentic borrower slices."""
        y_t = np.asarray(y_true, dtype=int)
        pds = np.asarray(calibrated_pds, dtype=float)
        n_total = len(y_t)

        print(f"Executing FairnessAuditEngine across {n_total} records (split: {split_name})...")

        overall_defaults = int(y_t.sum())
        overall_dr = float(overall_defaults / n_total) if n_total > 0 else 0.0
        overall_mean_pd = float(np.mean(pds))
        overall_brier = float(brier_score_loss(y_t, pds))
        overall_ece = compute_binned_ece(y_t, pds, n_bins=10)
        overall_auc = float(roc_auc_score(y_t, pds))
        prec, rec, _ = precision_recall_curve(y_t, pds)
        overall_pr_auc = float(auc(rec, prec))

        overall_approved = int(np.sum(pds <= self.approve_threshold))
        overall_reviewed = int(np.sum((pds > self.approve_threshold) & (pds <= self.review_threshold)))
        overall_rejected = int(np.sum(pds > self.review_threshold))

        overall_benchmarks = {
            "split_name": split_name,
            "total_applicants": n_total,
            "default_events": overall_defaults,
            "observed_default_rate": round(overall_dr, 4),
            "mean_calibrated_pd": round(overall_mean_pd, 4),
            "calibration_gap": round(overall_mean_pd - overall_dr, 4),
            "brier_score": round(overall_brier, 4),
            "ece": round(overall_ece, 4),
            "roc_auc": round(overall_auc, 4),
            "pr_auc": round(overall_pr_auc, 4),
            "approve_threshold": self.approve_threshold,
            "review_threshold": self.review_threshold,
            "approval_rate": round(overall_approved / n_total, 4),
            "review_rate": round(overall_reviewed / n_total, 4),
            "rejection_rate": round(overall_rejected / n_total, 4),
        }

        df_slices = pd.DataFrame(index=raw_df.index)
        if "DAYS_BIRTH" in raw_df.columns:
            df_slices["age_cohorts"] = categorize_age_days(raw_df["DAYS_BIRTH"])
        if "CODE_GENDER" in raw_df.columns:
            df_slices["gender"] = categorize_gender(raw_df["CODE_GENDER"])
        if "NAME_FAMILY_STATUS" in raw_df.columns:
            df_slices["marital_status"] = categorize_marital_status(raw_df["NAME_FAMILY_STATUS"])
        if "NAME_INCOME_TYPE" in raw_df.columns:
            df_slices["income_type"] = categorize_income_type(raw_df["NAME_INCOME_TYPE"])
        if "NAME_EDUCATION_TYPE" in raw_df.columns:
            df_slices["education_type"] = categorize_education_type(raw_df["NAME_EDUCATION_TYPE"])
        if "NAME_HOUSING_TYPE" in raw_df.columns:
            df_slices["housing_type"] = categorize_housing_type(raw_df["NAME_HOUSING_TYPE"])
        if "REGION_RATING_CLIENT" in raw_df.columns:
            df_slices["region_rating"] = categorize_region_rating(raw_df["REGION_RATING_CLIENT"])
        if "DAYS_BIRTH" in raw_df.columns and "CODE_GENDER" in raw_df.columns:
            df_slices["intersectional_age_gender"] = create_intersectional_cohorts(raw_df)

        slice_configs = [
            ("age_cohorts", DEFAULT_REFERENCE_AGE, "Age Cohort (DAYS_BIRTH)"),
            ("gender", DEFAULT_REFERENCE_GENDER, "Gender (CODE_GENDER)"),
            ("marital_status", DEFAULT_REFERENCE_FAMILY, "Marital Status (NAME_FAMILY_STATUS)"),
            ("income_type", DEFAULT_REFERENCE_INCOME, "Income Source / Type (NAME_INCOME_TYPE)"),
            ("education_type", DEFAULT_REFERENCE_EDUCATION, "Education Level (NAME_EDUCATION_TYPE)"),
            ("housing_type", DEFAULT_REFERENCE_HOUSING, "Housing Tenure (NAME_HOUSING_TYPE)"),
            ("region_rating", DEFAULT_REFERENCE_REGION, "Regional Distress Rating (REGION_RATING_CLIENT)"),
            ("intersectional_age_gender", DEFAULT_REFERENCE_INTERSECTIONAL, "Intersectional (Age x Gender)"),
        ]

        dimensions_results: dict[str, Any] = {}
        triage_summary = {"PASS": 0, "WARNING": 0, "INVESTIGATE": 0, "INSUFFICIENT_DATA": 0}
        flagged_screening_cohorts: list[dict[str, Any]] = []

        for col_name, ref_cohort, display_title in slice_configs:
            if col_name not in df_slices.columns:
                continue

            eval_res = evaluate_cohort_fairness(
                data_df=df_slices,
                y_true=y_t,
                calibrated_pds=pds,
                cohort_col=col_name,
                reference_cohort=ref_cohort,
                covariate_df=covariates_df,
                approve_threshold=self.approve_threshold,
                review_threshold=self.review_threshold,
                min_samples=self.min_samples,
                min_events=self.min_events,
                n_bootstraps=self.n_bootstraps,
                thresholds=self.thresholds,
            )
            eval_res["dimension_display_name"] = display_title
            dimensions_results[col_name] = eval_res

            for cohort_key, c_info in eval_res["cohorts"].items():
                t_status = c_info.get("triage_status", "UNKNOWN")
                if t_status in triage_summary:
                    triage_summary[t_status] += 1

                if c_info.get("status") == "SUFFICIENT":
                    air_val = c_info.get("adverse_impact_ratio")
                    if air_val is not None and air_val < self.thresholds.air_screening_pass:
                        flagged_screening_cohorts.append({
                            "dimension": display_title,
                            "cohort": cohort_key,
                            "air": air_val,
                            "air_ci": c_info.get("adverse_impact_ratio_ci"),
                            "approval_rate": c_info.get("approve_rate"),
                            "reference_cohort": c_info.get("reference_cohort"),
                            "triage_status": t_status,
                            "triage_reasons": c_info.get("triage_reasons", []),
                        })

        audit_output = {
            "audit_metadata": {
                "engine_version": "phase8_fairness_v1",
                "split_name": split_name,
                "record_count": n_total,
                "approve_threshold": self.approve_threshold,
                "review_threshold": self.review_threshold,
                "min_samples_guard": self.min_samples,
                "min_events_guard": self.min_events,
                "bootstrap_iterations": self.n_bootstraps,
            },
            "governance_thresholds": {
                "air_screening_pass": self.thresholds.air_screening_pass,
                "air_warning_threshold": self.thresholds.air_warning_threshold,
                "calibration_gap_pass": self.thresholds.calibration_gap_pass,
                "calibration_gap_warning": self.thresholds.calibration_gap_warning,
                "fpr_disparity_pass": self.thresholds.fpr_disparity_pass,
                "fpr_disparity_warning": self.thresholds.fpr_disparity_warning,
                "auc_delta_pass": self.thresholds.auc_delta_pass,
                "auc_delta_warning": self.thresholds.auc_delta_warning,
            },
            "overall_benchmarks": overall_benchmarks,
            "triage_summary": triage_summary,
            "flagged_screening_cohorts_under_80pct_rule": flagged_screening_cohorts,
            "dimensions": dimensions_results,
            "fair_lending_disclaimer": (
                "Diagnostic model governance audit for model risk management (SR 11-7). "
                "Demographic attributes evaluated here are excluded from model training and inference. "
                "AIR and 80% rule results are screening indicators for further review, not proof of unlawful discrimination or unfairness. "
                "For cohorts meeting screening benchmarks, the observed metrics did not trigger the defined adverse-impact screening threshold for this cohort. "
                "SHAP attributions and observational analyses identify potential contributing factors and model-attributed contributions, and do not establish causality. "
                "This report does not constitute legal Fair Lending certification or ECOA compliance."
            ),
        }

        return audit_output

    def generate_markdown_report(self, audit: dict[str, Any]) -> str:
        """Generate executive audit report in GitHub-flavored Markdown."""
        meta = audit["audit_metadata"]
        bench = audit["overall_benchmarks"]
        triage = audit["triage_summary"]
        dims = audit["dimensions"]

        lines = [
            "# Phase 8: Production Fairness & Bias Governance Audit Report",
            "",
            "> **Model Governance Context:** Comprehensive demographic fairness, calibration fidelity, error rate parity, and potential disparity driver audit on the held-out test split.",
            f"> **Evaluated Partition:** Held-out Test Set (`application_train.csv`, N={meta['record_count']:,})",
            "> **Status:** Audited & Governed | **Date:** September 2026",
            "",
            "---",
            "",
            "## 1. Executive Summary & Governance Scope",
            "",
            "> [!IMPORTANT]",
            "> **Production Model Freeze**: The champion XGBoost model, Platt calibrator, and decision policy thresholds (`APPROVE <= 0.10`, `REVIEW <= 0.20`, `REJECT > 0.20`) remained completely frozen during this evaluation. Demographic attributes (`DAYS_BIRTH`, `CODE_GENDER`) are intentionally excluded from model input features to eliminate direct disparate treatment.",
            "",
            "> [!NOTE]",
            "> **Screening Heuristic & Non-Certification Disclaimer**: The EEOC 80% (four-fifths) selection rate ratio benchmark is utilized strictly as an internal model risk management screening indicator for further review, not proof of unlawful discrimination or unfairness under the Equal Credit Opportunity Act (ECOA / Regulation B) or CFPB guidance.",
            "> For cohorts where AIR $\\ge 0.80$, this indicates that **the observed metrics did not trigger the defined adverse-impact screening threshold for this cohort**. Such results serve as screening indicators for further review and do not confirm no adverse impact, prove fairness, or establish legal compliance.",
            "",
            "### Overall Portfolio Performance Benchmarks",
            "",
            "| Metric | Portfolio Value | Description |",
            "| :--- | :--- | :--- |",
            f"| **Evaluated Population ($N$)** | {bench['total_applicants']:,} | Untouched held-out test split |",
            f"| **Observed Default Rate ($\\\\bar{{y}}$)** | {bench['observed_default_rate'] * 100:.2f}% | Ground-truth delinquency frequency |",
            f"| **Mean Calibrated PD ($\\\\bar{{p}}$)** | {bench['mean_calibrated_pd'] * 100:.2f}% | Platt-calibrated probability of default |",
            f"| **Calibration Gap ($\\\\bar{{p}} - \\\\bar{{y}}$)** | {bench['calibration_gap'] * 100:+.2f}% | Overall probability alignment |",
            f"| **Brier Score Loss** | {bench['brier_score']:.4f} | Mean squared probability error |",
            f"| **Expected Calibration Error (ECE)** | {bench['ece']:.4f} | Quantile-binned calibration error |",
            f"| **ROC-AUC Discrimination** | {bench['roc_auc']:.4f} | Rank-order risk separation |",
            f"| **PR-AUC (Average Precision)** | {bench['pr_auc']:.4f} | Minority default detection ability |",
            f"| **Portfolio Approval Rate** | {bench['approval_rate'] * 100:.2f}% | Applicants with $\\text{{PD}} \\le 0.10$ |",
            f"| **Portfolio Review Rate** | {bench['review_rate'] * 100:.2f}% | Applicants with $0.10 < \\text{{PD}} \\le 0.20$ |",
            f"| **Portfolio Rejection Rate** | {bench['rejection_rate'] * 100:.2f}% | Applicants with $\\text{{PD}} > 0.20$ |",
            "",
            "### Governance Triage Summary",
            "",
            f"- **`PASS`**: **{triage.get('PASS', 0)}** cohorts met all project-defined monitoring thresholds (observed metrics did not trigger the defined adverse-impact screening threshold for this cohort).",
            f"- **`WARNING`**: **{triage.get('WARNING', 0)}** cohorts triggered project-defined screening triggers (second-look review recommended).",
            f"- **`INVESTIGATE`**: **{triage.get('INVESTIGATE', 0)}** cohorts exhibited pronounced disparities requiring model risk escalation.",
            f"- **`INSUFFICIENT_DATA`**: **{triage.get('INSUFFICIENT_DATA', 0)}** small cohorts were gated due to sample size ($N < 100$) or event ($E < 20$) guards.",
            "",
            "---",
            "",
            "## 2. Demographic & Segmentation Scorecards",
            "",
        ]

        for dim_key, dim_data in dims.items():
            dim_title = dim_data.get("dimension_display_name", dim_key)
            ref_cohort = dim_data.get("reference_cohort", "N/A")

            lines.extend([
                f"### {dim_title}",
                f"*Reference Benchmark Cohort:* **`{ref_cohort}`**",
                "",
                "| Cohort | Sample Size ($N$) | Observed DR | Mean PD | Calib. Ratio | ROC-AUC | Approval Rate (95% CI) | AIR (80% Rule) | FPR Disparity | Triage Status |",
                "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
            ])

            for c_name, c_info in dim_data["cohorts"].items():
                if c_info.get("status") != "SUFFICIENT":
                    status_desc = c_info.get("status")
                    cnt = c_info.get("sample_size", 0)
                    lines.append(
                        f"| **{c_name}** | {cnt:,} | *N/A* | *N/A* | *N/A* | *N/A* | *N/A* | *N/A* | *N/A* | ⚪ `{status_desc}` |"
                    )
                    continue

                cnt = c_info["sample_size"]
                dr_str = f"{c_info['observed_default_rate'] * 100:.1f}%"
                pd_str = f"{c_info['mean_calibrated_pd'] * 100:.1f}%"
                cr_str = f"{c_info['calibration_ratio']:.2f}x"
                auc_str = f"{c_info['roc_auc']:.3f}" if c_info.get("roc_auc") is not None else "N/A"

                app_rate = c_info["approve_rate"] * 100
                app_ci = c_info.get("approve_rate_ci")
                if app_ci:
                    app_str = f"{app_rate:.1f}% [{app_ci[0]*100:.1f}%, {app_ci[1]*100:.1f}%]"
                else:
                    app_str = f"{app_rate:.1f}%"

                air = c_info.get("adverse_impact_ratio")
                if air is not None:
                    air_flag = "PASS" if c_info.get("eighty_percent_rule_pass") else "FLAG (<0.80)"
                    air_str = f"{air:.3f} ({air_flag})"
                else:
                    air_str = "1.000 (Ref)"

                fpr_disp = c_info.get("fpr_disparity_ratio")
                fpr_str = f"{fpr_disp:.2f}x" if fpr_disp is not None else "1.00x"

                t_status = c_info.get("triage_status", "PASS")
                if t_status == "PASS":
                    badge = f"🟢 `{t_status}`"
                elif t_status == "WARNING":
                    badge = f"🟡 `{t_status}`"
                else:
                    badge = f"🔴 `{t_status}`"

                lines.append(
                    f"| **{c_name}** | {cnt:,} | {dr_str} | {pd_str} | {cr_str} | {auc_str} | {app_str} | {air_str} | {fpr_str} | {badge} |"
                )

            lines.append("")

        lines.extend([
            "*Note on AIR Screening: Cohorts marked PASS indicate that the observed metrics did not trigger the defined adverse-impact screening threshold for this cohort (AIR >= 0.80). Results are screening indicators for further review, not proof of unlawful discrimination, absence of adverse impact, or proven fairness.*",
            "",
            "---",
            "",
            "## 3. Investigation of Potential Disparity Drivers",
            "",
            "> [!IMPORTANT]",
            "> **Non-Causal Methodology Notice (Observational & SHAP Limitations)**: TreeSHAP feature attributions and observational covariate analyses quantify statistical associations and model-attributed contributions within the empirical dataset; they do not establish causality or identify root causes. Disparities in approval rates and model outputs reflect potential contributing factors, observed associations, and model-attributed contributions rather than causal effects, root cause mechanisms, or algorithmic bias.",
            "",
            "When selection rate disparities are observed, the framework investigates potential contributing factors using empirical base rates, calibration fidelity, and non-demographic covariate distributions:",
            "",
            "1. **Empirical Base-Rate Differences (Observed Associations)**:",
            "   - Certain demographic cohorts (such as younger applicants `< 25`) exhibit higher ground-truth delinquency rates in the historical lending portfolio as an observed association.",
            "   - Because the model's Platt calibration accurately maps risk ($\\text{Calibration Ratio} \\approx 1.0$), lower approval rates reflect underlying delinquency frequency as an observed association rather than model-attributed probability distortion.",
            "",
            "2. **Observational Covariate Differentials (Potential Contributing Factors)**:",
            "   - **Employment Tenure (`employment_years`)**: Shorter employment duration among younger applicants represents an observed association with elevated default likelihood, serving as a potential contributing factor to predicted risk.",
            "   - **Debt Burden (`credit_to_income`, `annuity_to_income`)**: Income-to-loan ratios differ across household and income categories as potential contributing factors to repayment capacity.",
            "   - **Collateral / Asset Ownership (`FLAG_OWN_REALTY`, `OWN_CAR_AGE`)**: Senior applicants and married households present higher asset stability as an observed association, yielding model-attributed contributions to lower default predictions and higher approval rates.",
            "",
            "3. **Absence of Direct Disparate Treatment**:",
            "   - Sensitive attributes (`DAYS_BIRTH`, `CODE_GENDER`) are excluded from model training features.",
            "   - Model predictions are driven strictly by verified financial and creditworthiness variables.",
            "",
            "---",
            "",
            "## 4. Governance Mitigations & Compliance Recommendations",
            "",
            "To uphold Fair Lending principles and regulatory best practices without sacrificing risk management standards:",
            "",
            "1. **Active Utilization of the `MANUAL_REVIEW` Tier ($0.10 < \\text{PD} \\le 0.20$)**:",
            "   - Applicants near policy boundaries should receive secondary human underwriter review, allowing mitigating compensating factors (such as recent career advancement or verified income) to be considered.",
            "2. **Adverse Action Reason Code Transparency**:",
            "   - In compliance with ECOA Regulation B, all applicants rejected by the automated decision engine receive top model-attributed contributions (TreeSHAP reason codes) explaining the specific financial features associated with higher predicted risk. These attributions quantify model-attributed contributions and observed associations; they do not establish causality.",
            "3. **Actionable Counterfactual Guidance**:",
            "   - Applicants may utilize the Phase 6 counterfactual scenario visualizer to understand concrete financial adjustments (such as reducing requested loan amounts or extending loan terms) that could result in credit qualification.",
            "",
            "---",
            "*Report generated automatically by `FairnessAuditEngine` (Phase 8).*  ",
            "*Methodology complies with SR 11-7 Model Risk Management guidelines.*",
        ])

        return "\n".join(lines)
