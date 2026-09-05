import numpy as np
import pandas as pd
from xgboost import XGBClassifier

from src.explain import global_explanation, local_explanation, transformed_feature_names
from src.features import build_features
from src.preprocessing import build_preprocessor, infer_feature_types


def _fit_small_xgboost(application_frame):
    features = build_features(application_frame)
    numeric, categorical = infer_feature_types(features)
    preprocessor = build_preprocessor(numeric, categorical)
    transformed = preprocessor.fit_transform(features)
    names = transformed_feature_names(preprocessor)
    matrix = transformed.toarray() if hasattr(transformed, "toarray") else transformed
    model = XGBClassifier(
        objective="binary:logistic",
        eval_metric="logloss",
        n_estimators=5,
        max_depth=2,
        learning_rate=0.2,
        random_state=42,
        n_jobs=1,
        tree_method="hist",
    )
    model.fit(matrix, application_frame["TARGET"])
    return model, matrix, names


def test_shap_explanation_returns_expected_structure(application_frame):
    model, matrix, names = _fit_small_xgboost(application_frame)
    transformed = pd.DataFrame(matrix, columns=names)

    global_result = global_explanation(model, transformed, max_rows=10, top_n=5)
    local_result = local_explanation(model, transformed, row_position=0, top_n=3)

    assert global_result["feature_count"] == len(names)
    assert len(global_result["top_features"]) == 5
    assert set(global_result["top_features"][0]) == {"feature", "mean_abs_shap"}
    assert len(local_result["increases_risk"]) == 3
    assert len(local_result["decreases_risk"]) == 3
    assert 0 <= local_result["raw_probability"] <= 1


def test_shap_values_correspond_to_features_and_are_deterministic(application_frame):
    model, matrix, names = _fit_small_xgboost(application_frame)
    transformed = pd.DataFrame(matrix, columns=names)

    first = global_explanation(model, transformed, max_rows=10, top_n=5, random_seed=42)
    second = global_explanation(model, transformed, max_rows=10, top_n=5, random_seed=42)

    assert first["shap_values"].shape[1] == len(names)
    assert list(first["features"].columns) == names
    np.testing.assert_allclose(first["shap_values"], second["shap_values"])
