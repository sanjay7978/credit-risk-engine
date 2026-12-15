"""Probability calibration utilities for the Phase 2A XGBoost model."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import joblib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.calibration import calibration_curve
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score

from src.features import build_features
from src.train import make_splits
from src.validation import TARGET_COLUMN, validate_application_data


@dataclass
class PlattCalibrator:
    """Sigmoid/Platt calibration fitted on raw model probabilities."""

    model: LogisticRegression
    epsilon: float = 1e-6

    @classmethod
    def fit(cls, probabilities: np.ndarray, y_true: pd.Series | np.ndarray) -> "PlattCalibrator":
        calibrator = cls(LogisticRegression(solver="lbfgs", random_state=42))
        calibrator.model.fit(calibrator._logit(probabilities).reshape(-1, 1), np.asarray(y_true))
        return calibrator

    def predict_proba(self, probabilities: np.ndarray) -> np.ndarray:
        return self.model.predict_proba(self._logit(probabilities).reshape(-1, 1))[:, 1]

    def _logit(self, probabilities: np.ndarray) -> np.ndarray:
        clipped = np.clip(np.asarray(probabilities, dtype=float), self.epsilon, 1 - self.epsilon)
        return np.log(clipped / (1 - clipped))


@dataclass
class CalibratedCreditRiskPredictor:
    """Predict raw and calibrated default probabilities from application rows."""

    preprocessor: object
    model: object
    feature_columns: list[str]
    calibrator: PlattCalibrator

    def predict_raw_proba(self, raw_data: pd.DataFrame) -> np.ndarray:
        features = build_features(raw_data).loc[:, self.feature_columns]
        return self.model.predict_proba(self.preprocessor.transform(features))[:, 1]

    def predict_proba(self, raw_data: pd.DataFrame) -> np.ndarray:
        raw_probabilities = self.predict_raw_proba(raw_data)
        calibrated = self.calibrator.predict_proba(raw_probabilities)
        return np.column_stack([1 - calibrated, calibrated])


def calibration_metrics(y_true: pd.Series | np.ndarray, probabilities: np.ndarray) -> dict:
    """Return metrics that compare probability reliability and ranking quality."""
    return {
        "brier_score": float(brier_score_loss(y_true, probabilities)),
        "roc_auc": float(roc_auc_score(y_true, probabilities)),
        "pr_auc": float(average_precision_score(y_true, probabilities)),
    }


def save_calibration_plot(
    y_true: pd.Series | np.ndarray,
    raw_probabilities: np.ndarray,
    calibrated_probabilities: np.ndarray,
    output_path: str | Path,
    n_bins: int = 10,
) -> None:
    """Save a reliability curve comparing raw and calibrated probabilities."""
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    plt.figure(figsize=(6, 5))
    for label, probabilities in [("Raw XGBoost", raw_probabilities), ("Calibrated XGBoost", calibrated_probabilities)]:
        observed, predicted = calibration_curve(y_true, probabilities, n_bins=n_bins, strategy="quantile")
        plt.plot(predicted, observed, marker="o", linewidth=1.5, label=label)
    plt.plot([0, 1], [0, 1], "k--", linewidth=1)
    plt.xlabel("Mean predicted probability")
    plt.ylabel("Observed default rate")
    plt.title("Validation calibration curve")
    plt.legend(loc="best")
    plt.tight_layout()
    plt.savefig(output, dpi=150)
    plt.close()


def fit_calibration(
    data_path: str | Path = "data/raw/application_train.csv",
    output_root: str | Path = ".",
) -> dict:
    """Fit Platt scaling on the validation split and persist Phase 2A artifacts."""
    root = Path(output_root)
    artifacts = root / "models"
    reports = root / "reports" / "calibration_shap"
    reports.mkdir(parents=True, exist_ok=True)

    raw = pd.read_csv(data_path)
    validate_application_data(raw, require_target=True)
    _, validation_raw, _ = make_splits(raw)

    preprocessor = joblib.load(artifacts / "candidate" / "xgboost_preprocessor.joblib")
    model = joblib.load(artifacts / "candidate" / "xgboost_model.joblib")
    metadata = json.loads((artifacts / "model_metadata.json").read_text())
    feature_columns = metadata["feature_list"]

    validation_features = build_features(validation_raw).loc[:, feature_columns]
    raw_probabilities = model.predict_proba(preprocessor.transform(validation_features))[:, 1]
    calibrator = PlattCalibrator.fit(raw_probabilities, validation_raw[TARGET_COLUMN])
    calibrated_probabilities = calibrator.predict_proba(raw_probabilities)

    metrics = {
        "validation_rows": int(len(validation_raw)),
        "method": "sigmoid_platt_scaling",
        "base_model_artifact": "models/candidate/xgboost_model.joblib",
        "calibration_fit_split": "validation",
        "raw": calibration_metrics(validation_raw[TARGET_COLUMN], raw_probabilities),
        "calibrated": calibration_metrics(validation_raw[TARGET_COLUMN], calibrated_probabilities),
    }
    save_calibration_plot(
        validation_raw[TARGET_COLUMN],
        raw_probabilities,
        calibrated_probabilities,
        reports / "xgboost_validation_calibration_curve.png",
    )

    joblib.dump(calibrator, artifacts / "platt_calibrator.joblib")
    joblib.dump(
        CalibratedCreditRiskPredictor(preprocessor, model, feature_columns, calibrator),
        artifacts / "calibrated_xgboost_predictor.joblib",
    )
    (reports / "calibration_results.json").write_text(json.dumps(metrics, indent=2) + "\n")
    return metrics


if __name__ == "__main__":
    print(json.dumps(fit_calibration(), indent=2))
