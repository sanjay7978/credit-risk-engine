"""Reproducible Phase 1 training, selection, persistence, and final evaluation."""

from __future__ import annotations

import argparse
import json
import platform
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
import xgboost
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from xgboost import XGBClassifier

from src.evaluate import evaluate_probabilities, save_evaluation_plots, save_metrics
from src.features import ENGINEERED_FEATURES, RAW_FEATURES, build_features
from src.predict import CreditRiskPredictor
from src.preprocessing import build_preprocessor, infer_feature_types
from src.validation import TARGET_COLUMN, validate_application_data

RANDOM_SEED = 42
TRAIN_FRACTION = 0.70
VALIDATION_FRACTION = 0.15
TEST_FRACTION = 0.15


def make_splits(data: pd.DataFrame, random_seed: int = RANDOM_SEED) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Create fixed 70/15/15 stratified application partitions."""
    train, holdout = train_test_split(
        data,
        test_size=VALIDATION_FRACTION + TEST_FRACTION,
        stratify=data[TARGET_COLUMN],
        random_state=random_seed,
    )
    validation, test = train_test_split(
        holdout,
        test_size=0.5,
        stratify=holdout[TARGET_COLUMN],
        random_state=random_seed,
    )
    return train.copy(), validation.copy(), test.copy()


def _build_logistic_pipeline(numeric: list[str], categorical: list[str]) -> Pipeline:
    return Pipeline([
        ("preprocessor", build_preprocessor(numeric, categorical)),
        ("model", LogisticRegression(class_weight="balanced", max_iter=500, random_state=RANDOM_SEED, solver="lbfgs")),
    ])


def _build_xgboost(scale_pos_weight: float) -> XGBClassifier:
    return XGBClassifier(
        objective="binary:logistic", eval_metric="logloss", n_estimators=350,
        max_depth=4, learning_rate=0.05, min_child_weight=5, subsample=0.8,
        colsample_bytree=0.8, reg_lambda=1.0, scale_pos_weight=scale_pos_weight,
        random_state=RANDOM_SEED, n_jobs=-1, tree_method="hist",
    )


def _positive_weight(y: pd.Series) -> float:
    counts = y.value_counts()
    return float(counts[0] / counts[1])


def _split_summary(train: pd.DataFrame, validation: pd.DataFrame, test: pd.DataFrame) -> dict:
    return {
        name: {
            "rows": int(len(frame)),
            "target_counts": {str(key): int(value) for key, value in frame[TARGET_COLUMN].value_counts().sort_index().items()},
            "positive_rate": float(frame[TARGET_COLUMN].mean()),
        }
        for name, frame in {"train": train, "validation": validation, "test": test}.items()
    }


def select_model(validation_metrics: dict[str, dict]) -> str:
    """Select from validation only; favor simplicity for an immaterial XGBoost lift."""
    logistic = validation_metrics["logistic_regression"]
    candidate = validation_metrics["xgboost"]
    if candidate["roc_auc"] >= logistic["roc_auc"] + 0.002 and candidate["pr_auc"] >= logistic["pr_auc"]:
        return "xgboost"
    return "logistic_regression"


def train_and_evaluate(data_path: str | Path, output_root: str | Path = ".") -> dict:
    """Run the approved Phase 1 workflow and persist real results and artifacts."""
    root = Path(output_root)
    artifacts, reports, processed = root / "models", root / "reports" / "baseline", root / "data" / "processed"
    for directory in [artifacts / "baseline", artifacts / "candidate", reports, processed]:
        directory.mkdir(parents=True, exist_ok=True)

    raw = pd.read_csv(data_path)
    validate_application_data(raw, require_target=True)
    train_raw, validation_raw, test_raw = make_splits(raw)
    split_summary = _split_summary(train_raw, validation_raw, test_raw)
    (processed / "split_summary.json").write_text(json.dumps(split_summary, indent=2) + "\n")

    train_features = build_features(train_raw)
    validation_features = build_features(validation_raw).reindex(columns=train_features.columns)
    test_features = build_features(test_raw).reindex(columns=train_features.columns)
    numeric, categorical = infer_feature_types(train_features)
    y_train, y_validation, y_test = train_raw[TARGET_COLUMN], validation_raw[TARGET_COLUMN], test_raw[TARGET_COLUMN]

    logistic_pipeline = _build_logistic_pipeline(numeric, categorical)
    logistic_pipeline.fit(train_features, y_train)
    logistic_validation = logistic_pipeline.predict_proba(validation_features)[:, 1]

    xgb_preprocessor = build_preprocessor(numeric, categorical)
    xgb_train_features = xgb_preprocessor.fit_transform(train_features)
    xgb_validation_features = xgb_preprocessor.transform(validation_features)
    xgb_model = _build_xgboost(_positive_weight(y_train))
    xgb_model.fit(xgb_train_features, y_train)
    xgb_validation = xgb_model.predict_proba(xgb_validation_features)[:, 1]

    validation_metrics = {
        "logistic_regression": evaluate_probabilities(y_validation, logistic_validation),
        "xgboost": evaluate_probabilities(y_validation, xgb_validation),
    }
    selected_model = select_model(validation_metrics)

    # Test data is first accessed here, after validation-only model selection.
    logistic_test = logistic_pipeline.predict_proba(test_features)[:, 1]
    xgb_test = xgb_model.predict_proba(xgb_preprocessor.transform(test_features))[:, 1]
    test_metrics = {
        "logistic_regression": evaluate_probabilities(y_test, logistic_test),
        "xgboost": evaluate_probabilities(y_test, xgb_test),
    }
    for name, values, probabilities in [
        ("logistic_regression_validation", y_validation, logistic_validation),
        ("xgboost_validation", y_validation, xgb_validation),
        ("logistic_regression_test", y_test, logistic_test),
        ("xgboost_test", y_test, xgb_test),
    ]:
        save_evaluation_plots(values, probabilities, name, reports)

    joblib.dump(logistic_pipeline, artifacts / "baseline" / "logistic_regression_pipeline.joblib")
    joblib.dump(xgb_preprocessor, artifacts / "candidate" / "xgboost_preprocessor.joblib")
    joblib.dump(xgb_model, artifacts / "candidate" / "xgboost_model.joblib")

    development_raw = pd.concat([train_raw, validation_raw], axis=0)
    development_features = build_features(development_raw).reindex(columns=train_features.columns)
    if selected_model == "logistic_regression":
        final_pipeline = _build_logistic_pipeline(numeric, categorical)
        final_pipeline.fit(development_features, development_raw[TARGET_COLUMN])
        final_predictor = CreditRiskPredictor(final_pipeline.named_steps["preprocessor"], final_pipeline.named_steps["model"], train_features.columns.tolist())
        selected_configuration = final_pipeline.named_steps["model"].get_params()
    else:
        final_preprocessor = build_preprocessor(numeric, categorical)
        final_model = _build_xgboost(_positive_weight(development_raw[TARGET_COLUMN]))
        final_model.fit(final_preprocessor.fit_transform(development_features), development_raw[TARGET_COLUMN])
        final_predictor = CreditRiskPredictor(final_preprocessor, final_model, train_features.columns.tolist())
        selected_configuration = final_model.get_params()
    joblib.dump(final_predictor, artifacts / "selected_model.joblib")

    results = {
        "split_summary": split_summary,
        "feature_count": len(train_features.columns),
        "feature_columns": train_features.columns.tolist(),
        "validation_metrics": validation_metrics,
        "test_metrics": test_metrics,
        "selected_model": selected_model,
        "selection_rule": "XGBoost requires >=0.002 validation ROC-AUC lift and no PR-AUC decline; otherwise Logistic Regression is selected for simplicity.",
    }
    save_metrics(results, reports / "evaluation_results.json")
    metadata = {
        "phase": "Phase 1 - Core Credit Risk ML Engine", "model_type": selected_model,
        "target": TARGET_COLUMN, "random_seed": RANDOM_SEED, "feature_count": len(train_features.columns),
        "feature_list": train_features.columns.tolist(), "raw_feature_list": RAW_FEATURES,
        "engineered_feature_list": ENGINEERED_FEATURES,
        "split": {"train": TRAIN_FRACTION, "validation": VALIDATION_FRACTION, "test": TEST_FRACTION, "strategy": "stratified random"},
        "split_summary": split_summary, "validation_metrics_used_for_selection": validation_metrics,
        "final_test_metrics_before_refit": test_metrics, "selected_model_configuration": selected_configuration,
        "packages": {"python": platform.python_version(), "scikit_learn": sklearn.__version__, "xgboost": xgboost.__version__},
    }
    (artifacts / "model_metadata.json").write_text(json.dumps(metadata, indent=2, default=str) + "\n")
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Train and evaluate the Phase 1 credit-risk models.")
    parser.add_argument("--data-path", default="data/raw/application_train.csv")
    parser.add_argument("--output-root", default=".")
    arguments = parser.parse_args()
    print(json.dumps(train_and_evaluate(arguments.data_path, arguments.output_root), indent=2))


if __name__ == "__main__":
    main()
