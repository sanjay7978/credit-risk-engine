"""Production fairness, disparate impact, and bias governance evaluation runner (Phases 5 & 8).

Supports evaluating model predictions on the held-out test split (default) or validation split
across multiple borrower segments using the Phase 8 FairnessAuditEngine.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import joblib
import numpy as np
import pandas as pd

from src.fairness import (
    FairnessAuditEngine,
    categorize_age_days,
    compute_disparate_impact,
    compute_subgroup_metrics,
    summarize_fairness_findings,
)
from src.features import build_features
from src.predict import _ensure_unpickling_compatibility
from src.train import make_splits
from src.validation import TARGET_COLUMN, validate_application_data


def run_phase8_fairness_evaluation(
    data_path: str | Path = "data/raw/application_train.csv",
    output_dir: str | Path = "reports/phase8",
    models_dir: str | Path = "models",
    split_name: str = "test",
    n_bootstraps: int = 500,
) -> dict:
    """Execute comprehensive Phase 8 fairness audit across all demographic and economic slices."""
    _ensure_unpickling_compatibility()
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    m_dir = Path(models_dir)

    print(f"1. Loading raw dataset and generating {split_name} split...")
    raw = pd.read_csv(data_path)
    validate_application_data(raw, require_target=True)
    train_raw, val_raw, test_raw = make_splits(raw, random_seed=42)

    eval_raw = test_raw if split_name.lower() == "test" else val_raw
    print(f"   Evaluated partition: {split_name.upper()} (N={len(eval_raw):,})")

    print("2. Predicting calibrated PD on evaluated split...")
    preprocessor = joblib.load(m_dir / "candidate" / "xgboost_preprocessor.joblib")
    model = joblib.load(m_dir / "candidate" / "xgboost_model.joblib")
    calibrator = joblib.load(m_dir / "platt_calibrator.joblib")
    metadata = json.loads((m_dir / "model_metadata.json").read_text())
    feature_columns = metadata["feature_list"]

    eval_features = build_features(eval_raw)
    X_eval_transformed = preprocessor.transform(eval_features.loc[:, feature_columns])
    raw_probs = model.predict_proba(X_eval_transformed)[:, 1]
    calibrated_pds = calibrator.predict_proba(raw_probs)

    y_eval = eval_raw[TARGET_COLUMN].values

    print(f"3. Initializing FairnessAuditEngine (bootstraps={n_bootstraps})...")
    engine = FairnessAuditEngine(
        approve_threshold=0.10,
        review_threshold=0.20,
        min_samples=100,
        min_events=20,
        n_bootstraps=n_bootstraps,
    )

    audit_result = engine.run_audit(
        raw_df=eval_raw,
        y_true=y_eval,
        calibrated_pds=calibrated_pds,
        covariates_df=eval_features,
        split_name=split_name,
    )

    # Save JSON metrics
    json_path = out_dir / "fairness_metrics.json"
    with open(json_path, "w") as f:
        json.dump(audit_result, f, indent=2)
    print(f"Saved complete metrics JSON to: {json_path}")

    # Generate Markdown report
    md_content = engine.generate_markdown_report(audit_result)
    md_path = out_dir / "FAIRNESS_REPORT.md"
    md_path.write_text(md_content)
    print(f"Saved executive audit report to: {md_path}")

    return audit_result


def run_legacy_phase5_fairness_evaluation(
    data_path: str | Path = "data/raw/application_train.csv",
    output_dir: str | Path = "reports/phase5",
    models_dir: str | Path = "models",
    reference_group: str = "35-49",
) -> dict:
    """Execute legacy Phase 5 demographic fairness evaluation across age cohorts."""
    _ensure_unpickling_compatibility()
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    m_dir = Path(models_dir)

    print("1. Loading raw dataset and generating validation split (Phase 5)...")
    raw = pd.read_csv(data_path)
    validate_application_data(raw, require_target=True)
    _, val_raw, _ = make_splits(raw, random_seed=42)

    print("2. Predicting calibrated PD on validation split...")
    preprocessor = joblib.load(m_dir / "candidate" / "xgboost_preprocessor.joblib")
    model = joblib.load(m_dir / "candidate" / "xgboost_model.joblib")
    calibrator = joblib.load(m_dir / "platt_calibrator.joblib")
    metadata = json.loads((m_dir / "model_metadata.json").read_text())
    feature_columns = metadata["feature_list"]

    val_features = build_features(val_raw)
    X_val_transformed = preprocessor.transform(val_features.loc[:, feature_columns])
    raw_probs = model.predict_proba(X_val_transformed)[:, 1]
    calibrated_pds = calibrator.predict_proba(raw_probs)

    y_val = val_raw[TARGET_COLUMN].values
    age_brackets = categorize_age_days(val_raw["DAYS_BIRTH"]).values

    print("3. Computing demographic subgroup metrics and disparate impact...")
    subgroup_metrics = compute_subgroup_metrics(
        y_true=y_val,
        y_pred_pds=calibrated_pds,
        subgroups=age_brackets,
        approve_threshold=0.10,
        review_threshold=0.20,
    )

    disparate_impact = compute_disparate_impact(
        subgroup_metrics=subgroup_metrics,
        reference_group=reference_group,
    )

    findings = summarize_fairness_findings(
        subgroup_metrics=subgroup_metrics,
        disparate_impact=disparate_impact,
        reference_group=reference_group,
    )

    json_path = out_dir / "fairness_analysis.json"
    with open(json_path, "w") as f:
        json.dump(findings, f, indent=2)
    print(f"Saved Phase 5 JSON report to {json_path}")

    return findings


def main():
    parser = argparse.ArgumentParser(description="Credit Risk Engine Fairness & Bias Evaluation Runner")
    parser.add_argument("--data-path", default="data/raw/application_train.csv", help="Path to raw dataset")
    parser.add_argument("--output-dir", default="reports/phase8", help="Output directory for reports")
    parser.add_argument("--models-dir", default="models", help="Directory containing trained model artifacts")
    parser.add_argument("--split", default="test", choices=["test", "validation"], help="Dataset split to evaluate")
    parser.add_argument("--phase", default=8, type=int, choices=[5, 8], help="Governance phase evaluation version")
    parser.add_argument("--bootstraps", default=500, type=int, help="Number of bootstrap iterations for CIs")

    args = parser.parse_args()

    if args.phase == 5 or "phase5" in str(args.output_dir):
        run_legacy_phase5_fairness_evaluation(
            data_path=args.data_path,
            output_dir=args.output_dir,
            models_dir=args.models_dir,
        )
    else:
        run_phase8_fairness_evaluation(
            data_path=args.data_path,
            output_dir=args.output_dir,
            models_dir=args.models_dir,
            split_name=args.split,
            n_bootstraps=args.bootstraps,
        )


if __name__ == "__main__":
    main()
