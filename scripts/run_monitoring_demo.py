"""Demonstration script for data and prediction drift monitoring."""

from __future__ import annotations

import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from src.features import build_features
from src.monitoring import calculate_psi, monitor_feature_drift, monitor_prediction_drift
from src.predict import _ensure_unpickling_compatibility
from src.train import make_splits
from src.validation import validate_application_data


def run_monitoring_demo(
    data_path: str | Path = "data/raw/application_train.csv",
    output_dir: str | Path = "reports/validation",
    models_dir: str | Path = "models",
) -> dict:
    """Run baseline vs held-out comparison and simulated stress-batch drift monitoring."""
    _ensure_unpickling_compatibility()
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    m_dir = Path(models_dir)

    # 1. Load data
    raw = pd.read_csv(data_path)
    validate_application_data(raw, require_target=True)
    train_raw, val_raw, test_raw = make_splits(raw, random_seed=42)

    # 2. Extract features
    preprocessor = joblib.load(m_dir / "candidate" / "xgboost_preprocessor.joblib")
    model = joblib.load(m_dir / "candidate" / "xgboost_model.joblib")
    calibrator = joblib.load(m_dir / "platt_calibrator.joblib")
    metadata = json.loads((m_dir / "model_metadata.json").read_text())
    feature_columns = metadata["feature_list"]

    val_feats = build_features(val_raw)
    test_feats = build_features(test_raw)

    val_p = calibrator.predict_proba(model.predict_proba(preprocessor.transform(val_feats.loc[:, feature_columns]))[:, 1])
    test_p = calibrator.predict_proba(model.predict_proba(preprocessor.transform(test_feats.loc[:, feature_columns]))[:, 1])

    # 3. Baseline comparison: Validation (Reference) vs Untouched Test (Current)
    pred_drift_baseline = monitor_prediction_drift(val_p, test_p)
    feature_drift_baseline = monitor_feature_drift(val_feats, test_feats)

    # 4. Simulated Stress Scenario:
    # Simulate an economic downturn incoming batch with:
    # - 25% lower income
    # - 30% higher credit amount
    # - shortened employment tenure
    stressed_raw = test_raw.head(5000).copy()
    stressed_raw["AMT_INCOME_TOTAL"] = stressed_raw["AMT_INCOME_TOTAL"] * 0.75
    stressed_raw["AMT_CREDIT"] = stressed_raw["AMT_CREDIT"] * 1.30
    stressed_raw["DAYS_EMPLOYED"] = stressed_raw["DAYS_EMPLOYED"] * 0.50  # Shorter employment

    stressed_feats = build_features(stressed_raw)
    stressed_p = calibrator.predict_proba(
        model.predict_proba(preprocessor.transform(stressed_feats.loc[:, feature_columns]))[:, 1]
    )

    pred_drift_stressed = monitor_prediction_drift(val_p, stressed_p)
    feature_drift_stressed = monitor_feature_drift(val_feats, stressed_feats)

    summary = {
        "evaluation_notes": (
            "PSI thresholds of 0.10 and 0.20 are documented industry heuristics. "
            "Data and prediction drift can be tracked on unlabeled data, but performance drift "
            "requires future ground-truth default outcomes."
        ),
        "baseline_comparison_val_vs_test": {
            "prediction_drift": pred_drift_baseline,
            "feature_drift": feature_drift_baseline,
        },
        "simulated_stress_scenario": {
            "scenario_description": "Incoming batch with 25% lower income, 30% higher credit requested, and 50% shorter job tenure.",
            "prediction_drift": pred_drift_stressed,
            "feature_drift": feature_drift_stressed,
        },
    }

    json_path = out_dir / "drift_monitoring_summary.json"
    json_path.write_text(json.dumps(summary, indent=2) + "\n")

    return summary


if __name__ == "__main__":
    res = run_monitoring_demo()
    print("Baseline test PSI:", res["baseline_comparison_val_vs_test"]["prediction_drift"]["psi"])
    print("Stressed batch test PSI:", res["simulated_stress_scenario"]["prediction_drift"]["psi"])
