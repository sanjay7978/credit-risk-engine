"""Evaluate decision policy thresholds and precision-recall-approval trade-offs on validation data."""

from __future__ import annotations

import json
from pathlib import Path

import joblib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src.features import build_features
from src.predict import _ensure_unpickling_compatibility
from src.train import make_splits
from src.validation import TARGET_COLUMN, validate_application_data


def run_threshold_analysis(
    data_path: str | Path = "data/raw/application_train.csv",
    output_dir: str | Path = "reports/validation",
    models_dir: str | Path = "models",
) -> dict:
    """Analyze threshold tradeoffs strictly using the validation split."""
    _ensure_unpickling_compatibility()
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    m_dir = Path(models_dir)

    # 1. Load data and split
    raw = pd.read_csv(data_path)
    validate_application_data(raw, require_target=True)
    _, val_raw, _ = make_splits(raw, random_seed=42)

    # 2. Load candidate model and calibrator
    preprocessor = joblib.load(m_dir / "candidate" / "xgboost_preprocessor.joblib")
    model = joblib.load(m_dir / "candidate" / "xgboost_model.joblib")
    calibrator = joblib.load(m_dir / "platt_calibrator.joblib")
    metadata = json.loads((m_dir / "model_metadata.json").read_text())
    feature_columns = metadata["feature_list"]

    # 3. Generate calibrated PD on validation split
    val_features = build_features(val_raw).loc[:, feature_columns]
    X_val_transformed = preprocessor.transform(val_features)
    raw_probs = model.predict_proba(X_val_transformed)[:, 1]
    calibrated_pds = calibrator.predict_proba(raw_probs)

    y_val = val_raw[TARGET_COLUMN].values
    total_applicants = len(y_val)
    total_defaults = int(y_val.sum())

    # 4. Sweep thresholds across a granular range
    threshold_grid = [
        0.02, 0.04, 0.06, 0.08, 0.10, 0.12, 0.14, 0.16, 0.18, 0.20,
        0.22, 0.25, 0.30, 0.35, 0.40
    ]

    sweep_records = []
    for t in threshold_grid:
        flagged = (calibrated_pds >= t).astype(int)
        tp = int(((flagged == 1) & (y_val == 1)).sum())
        fp = int(((flagged == 1) & (y_val == 0)).sum())
        fn = int(((flagged == 0) & (y_val == 1)).sum())
        tn = int(((flagged == 0) & (y_val == 0)).sum())

        precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
        approval_rate = (tn + fn) / total_applicants
        flagged_rate = (tp + fp) / total_applicants
        default_rate_in_approved = fn / (tn + fn) if (tn + fn) > 0 else 0.0

        # Illustrative cost model:
        # Assume an illustrative loss given default cost of 5x the lost margin of a false rejection
        # This is strictly an illustrative scenario, NOT an empirical banking optimum
        illustrative_unit_cost = (fn * 5.0 + fp * 1.0) / total_applicants

        sweep_records.append({
            "threshold": t,
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "tn": tn,
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
            "approval_rate": round(approval_rate, 4),
            "flagged_rate": round(flagged_rate, 4),
            "default_rate_in_approved": round(default_rate_in_approved, 4),
            "illustrative_unit_cost": round(illustrative_unit_cost, 4),
        })

    # 5. Evaluate the current illustrative three-tier policy:
    # LOW: PD < 0.10, MEDIUM: 0.10 <= PD < 0.20, HIGH: PD >= 0.20
    low_mask = calibrated_pds < 0.10
    med_mask = (calibrated_pds >= 0.10) & (calibrated_pds < 0.20)
    high_mask = calibrated_pds >= 0.20

    policy_tiers = {
        "LOW_RISK_APPROVE": {
            "pd_range": "PD < 0.10",
            "action": "APPROVE",
            "count": int(low_mask.sum()),
            "portfolio_share": round(float(low_mask.mean()), 4),
            "defaults": int(y_val[low_mask].sum()),
            "empirical_default_rate": round(float(y_val[low_mask].mean()), 4),
        },
        "MEDIUM_RISK_MANUAL_REVIEW": {
            "pd_range": "0.10 <= PD < 0.20",
            "action": "MANUAL_REVIEW",
            "count": int(med_mask.sum()),
            "portfolio_share": round(float(med_mask.mean()), 4),
            "defaults": int(y_val[med_mask].sum()),
            "empirical_default_rate": round(float(y_val[med_mask].mean()), 4),
        },
        "HIGH_RISK_REJECT": {
            "pd_range": "PD >= 0.20",
            "action": "REJECT",
            "count": int(high_mask.sum()),
            "portfolio_share": round(float(high_mask.mean()), 4),
            "defaults": int(y_val[high_mask].sum()),
            "empirical_default_rate": round(float(y_val[high_mask].mean()), 4),
        },
    }

    results = {
        "dataset_split_used": "validation (46,127 applicants, strictly held out from test)",
        "population_default_rate": round(float(total_defaults / total_applicants), 4),
        "current_illustrative_policy": policy_tiers,
        "threshold_sweep": sweep_records,
        "disclaimer": (
            "Thresholds and cost models are illustrative project demonstrations. "
            "They do not represent regulatory mandates, credit bureau cutoffs, or optimal banking policies."
        ),
    }

    # Save JSON report
    json_path = out_dir / "threshold_analysis.json"
    json_path.write_text(json.dumps(results, indent=2) + "\n")

    # 6. Generate Tradeoff Visualizations
    df_sweep = pd.DataFrame(sweep_records)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))

    # Panel 1: Precision, Recall, and Approval Rate vs Threshold
    ax1.plot(df_sweep["threshold"], df_sweep["recall"], marker="o", linewidth=2, label="Recall (Default Capture)", color="#e74c3c")
    ax1.plot(df_sweep["threshold"], df_sweep["precision"], marker="s", linewidth=2, label="Precision (Default Accuracy)", color="#2980b9")
    ax1.plot(df_sweep["threshold"], df_sweep["approval_rate"], marker="^", linewidth=2, label="Approval Rate", color="#27ae60")
    ax1.axvline(0.10, color="orange", linestyle="--", alpha=0.7, label="Illustrative Approve Cutoff (0.10)")
    ax1.axvline(0.20, color="red", linestyle="--", alpha=0.7, label="Illustrative Review Cutoff (0.20)")
    ax1.set_xlabel("Calibrated PD Threshold", fontsize=11)
    ax1.set_ylabel("Rate / Fraction", fontsize=11)
    ax1.set_title("Performance & Operational Trade-offs vs Threshold", fontsize=11, fontweight="bold")
    ax1.legend(loc="best", fontsize=9)
    ax1.grid(True, linestyle="--", alpha=0.5)

    # Panel 2: False Negatives vs False Positives (Count)
    ax2.plot(df_sweep["threshold"], df_sweep["fn"], marker="o", linewidth=2, label="False Negatives (Missed Defaults)", color="#c0392b")
    ax2.plot(df_sweep["threshold"], df_sweep["fp"], marker="s", linewidth=2, label="False Positives (Declined Non-Defaults)", color="#8e44ad")
    ax2.axvline(0.10, color="orange", linestyle="--", alpha=0.7, label="Cutoff 0.10")
    ax2.axvline(0.20, color="red", linestyle="--", alpha=0.7, label="Cutoff 0.20")
    ax2.set_xlabel("Calibrated PD Threshold", fontsize=11)
    ax2.set_ylabel("Applicant Count", fontsize=11)
    ax2.set_title("Error Counts (FP vs FN) across Thresholds", fontsize=11, fontweight="bold")
    ax2.legend(loc="best", fontsize=9)
    ax2.grid(True, linestyle="--", alpha=0.5)

    plt.tight_layout()
    plot_path = out_dir / "threshold_tradeoffs.png"
    plt.savefig(plot_path, dpi=150)
    plt.close()

    return results


if __name__ == "__main__":
    res = run_threshold_analysis()
    print(json.dumps(res["current_illustrative_policy"], indent=2))
