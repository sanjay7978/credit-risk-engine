"""SHAP explainability for the Phase 2A XGBoost credit-risk model."""

from __future__ import annotations

import json
from pathlib import Path

import joblib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import shap

from src.features import build_features
from src.train import make_splits
from src.validation import TARGET_COLUMN, validate_application_data


def transformed_feature_names(preprocessor: object) -> list[str]:
    """Return fitted ColumnTransformer feature names after scaling/encoding."""
    return [name.split("__", 1)[-1] for name in preprocessor.get_feature_names_out()]


def prepare_validation_matrix(
    data_path: str | Path = "data/raw/application_train.csv",
    output_root: str | Path = ".",
) -> tuple[object, object, pd.DataFrame, pd.Series, list[str]]:
    """Load the train-only XGBoost artifact and transform the validation split."""
    root = Path(output_root)
    raw = pd.read_csv(data_path)
    validate_application_data(raw, require_target=True)
    _, validation_raw, _ = make_splits(raw)

    preprocessor = joblib.load(root / "models" / "candidate" / "xgboost_preprocessor.joblib")
    model = joblib.load(root / "models" / "candidate" / "xgboost_model.joblib")
    metadata = json.loads((root / "models" / "model_metadata.json").read_text())
    features = build_features(validation_raw).loc[:, metadata["feature_list"]]
    matrix = preprocessor.transform(features)
    names = transformed_feature_names(preprocessor)
    transformed = pd.DataFrame(matrix.toarray() if hasattr(matrix, "toarray") else matrix, columns=names, index=validation_raw.index)
    return model, preprocessor, transformed, validation_raw[TARGET_COLUMN], names


def shap_values_for_matrix(model: object, transformed_features: pd.DataFrame) -> np.ndarray:
    """Compute SHAP values for an already transformed feature matrix."""
    explainer = shap.TreeExplainer(model)
    values = explainer.shap_values(transformed_features)
    return np.asarray(values)


def global_explanation(
    model: object,
    transformed_features: pd.DataFrame,
    *,
    max_rows: int = 2000,
    top_n: int = 20,
    random_seed: int = 42,
) -> dict:
    """Return mean absolute SHAP importance for a deterministic sample."""
    sample = transformed_features.sample(n=min(max_rows, len(transformed_features)), random_state=random_seed)
    values = shap_values_for_matrix(model, sample)
    importance = (
        pd.DataFrame({"feature": sample.columns, "mean_abs_shap": np.abs(values).mean(axis=0)})
        .sort_values("mean_abs_shap", ascending=False)
        .head(top_n)
        .reset_index(drop=True)
    )
    return {
        "row_count": int(len(sample)),
        "feature_count": int(sample.shape[1]),
        "top_features": importance.to_dict(orient="records"),
        "shap_values": values,
        "features": sample,
    }


def local_explanation(model: object, transformed_features: pd.DataFrame, row_position: int = 0, top_n: int = 10) -> dict:
    """Explain one row with the largest positive and negative SHAP contributions."""
    if row_position < 0 or row_position >= len(transformed_features):
        raise IndexError("row_position is outside the transformed feature matrix")
    row = transformed_features.iloc[[row_position]]
    values = shap_values_for_matrix(model, row)[0]
    contributions = pd.DataFrame({
        "feature": transformed_features.columns,
        "feature_value": row.iloc[0].to_numpy(),
        "shap_value": values,
    })
    increasing = contributions.sort_values("shap_value", ascending=False).head(top_n)
    decreasing = contributions.sort_values("shap_value", ascending=True).head(top_n)
    raw_probability = float(model.predict_proba(row)[:, 1][0])
    return {
        "row_position": int(row_position),
        "raw_probability": raw_probability,
        "increases_risk": increasing.to_dict(orient="records"),
        "decreases_risk": decreasing.to_dict(orient="records"),
    }


def save_shap_outputs(
    data_path: str | Path = "data/raw/application_train.csv",
    output_root: str | Path = ".",
    max_rows: int = 2000,
) -> dict:
    """Generate global/local SHAP artifacts from the validation split."""
    root = Path(output_root)
    reports = root / "reports" / "calibration_shap"
    reports.mkdir(parents=True, exist_ok=True)
    model, _, transformed, _, _ = prepare_validation_matrix(data_path, output_root)
    global_result = global_explanation(model, transformed, max_rows=max_rows)
    local_result = local_explanation(model, transformed, row_position=0)

    shap.summary_plot(global_result["shap_values"], global_result["features"], show=False, max_display=20)
    plt.tight_layout()
    plt.savefig(reports / "xgboost_shap_summary.png", dpi=150, bbox_inches="tight")
    plt.close()

    serializable_global = {key: value for key, value in global_result.items() if key not in {"shap_values", "features"}}
    # The committed report keeps the attributions only: the application's input values are
    # row-level competition data, which is not redistributed.
    local_report = {
        "raw_probability": local_result["raw_probability"],
        **{side: [{k: v for k, v in item.items() if k != "feature_value"} for item in local_result[side]] for side in ("increases_risk", "decreases_risk")},
        "note": "Attributions for one held-out application. Its input values are omitted: row-level competition data is not redistributed.",
    }
    output = {"global": serializable_global, "local": local_report}
    (reports / "shap_explanations.json").write_text(json.dumps(output, indent=2) + "\n")
    return output


if __name__ == "__main__":
    print(json.dumps(save_shap_outputs(), indent=2))
