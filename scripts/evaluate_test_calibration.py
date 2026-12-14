"""Evaluate existing Phase 2A Platt calibrator on the untouched test set."""

from __future__ import annotations

import json
from pathlib import Path

# pyrefly: ignore [missing-import]
import joblib
# pyrefly: ignore [missing-import]
import matplotlib.pyplot as plt
# pyrefly: ignore [missing-import]
import numpy as np
import pandas as pd
from sklearn.calibration import calibration_curve

from src.calibration import calibration_metrics
from src.features import build_features
from src.predict import _ensure_unpickling_compatibility
from src.train import make_splits
from src.validation import TARGET_COLUMN, validate_application_data


def run_test_calibration_evaluation(
    data_path: str | Path = "data/raw/application_train.csv",
    output_dir: str | Path = "reports/validation",
    models_dir: str | Path = "models",
) -> dict:
    """Evaluate existing candidate XGBoost and Platt calibrator on untouched test data."""
    _ensure_unpickling_compatibility()
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    m_dir = Path(models_dir)

    # 1. Load data and split
    raw = pd.read_csv(data_path)
    validate_application_data(raw, require_target=True)
    _, _, test_raw = make_splits(raw, random_seed=42)

    # 2. Load existing model and preprocessor (NO refitting)
    preprocessor = joblib.load(m_dir / "candidate" / "xgboost_preprocessor.joblib")
    model = joblib.load(m_dir / "candidate" / "xgboost_model.joblib")
    calibrator = joblib.load(m_dir / "platt_calibrator.joblib")
    metadata = json.loads((m_dir / "model_metadata.json").read_text())
    feature_columns = metadata["feature_list"]

    # 3. Generate raw and calibrated predictions on untouched test set
    test_features = build_features(test_raw).loc[:, feature_columns]
    X_test_transformed = preprocessor.transform(test_features)
    raw_probabilities = model.predict_proba(X_test_transformed)[:, 1]
    calibrated_probabilities = calibrator.predict_proba(raw_probabilities)

    y_test = test_raw[TARGET_COLUMN].values

    # 4. Compute metrics
    raw_metrics = calibration_metrics(y_test, raw_probabilities)
    calibrated_metrics = calibration_metrics(y_test, calibrated_probabilities)

    brier_reduction_pct = (
        (raw_metrics["brier_score"] - calibrated_metrics["brier_score"])
        / raw_metrics["brier_score"]
    ) * 100.0

    results = {
        "dataset": "Home Credit Default Risk (application_train.csv)",
        "split_evaluated": "test (untouched held-out split)",
        "test_rows": int(len(test_raw)),
        "test_defaults": int(y_test.sum()),
        "test_default_rate": float(y_test.mean()),
        "calibrator_fit_split": "validation (fitted during Phase 2A)",
        "calibrator_refitted_on_test": False,
        "raw_xgboost": raw_metrics,
        "calibrated_xgboost": calibrated_metrics,
        "brier_score_improvement_pct": float(brier_reduction_pct),
        "calibration_method": "sigmoid_platt_scaling",
        "notes": (
            "The test set was strictly held out and was NOT used to fit or tune the Platt calibrator. "
            "ROC-AUC and PR-AUC are identical between raw and calibrated models because Platt scaling "
            "is a strictly monotonic transformation that preserves rank ordering."
        ),
    }

    # Save JSON report
    json_path = out_dir / "test_calibration_results.json"
    json_path.write_text(json.dumps(results, indent=2) + "\n")

    # 5. Generate and save reliability / calibration curve plot
    fig, ax = plt.subplots(figsize=(7, 6))
    for label, probs in [
        ("Raw XGBoost (Test)", raw_probabilities),
        ("Calibrated XGBoost (Test)", calibrated_probabilities),
    ]:
        observed, predicted = calibration_curve(y_test, probs, n_bins=10, strategy="quantile")
        ax.plot(predicted, observed, marker="o", linewidth=2, label=label)

    ax.plot([0, 1], [0, 1], "k--", linewidth=1.2, label="Perfect Calibration (y = x)")
    ax.set_xlabel("Mean Predicted Probability", fontsize=11)
    ax.set_ylabel("Observed Default Rate", fontsize=11)
    ax.set_title("Untouched Test Set Reliability Curve (Quantile Binning)", fontsize=12, fontweight="bold")
    ax.legend(loc="upper left", frameon=True)
    ax.grid(True, linestyle="--", alpha=0.5)
    plt.tight_layout()

    plot_path = out_dir / "test_calibration_curve.png"
    plt.savefig(plot_path, dpi=150)
    plt.close()

    return results


if __name__ == "__main__":
    res = run_test_calibration_evaluation()
    print(json.dumps(res, indent=2))
