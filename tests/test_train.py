import numpy as np

from src.features import build_features
from src.preprocessing import build_preprocessor, infer_feature_types
from src.train import _build_xgboost, make_splits


def test_split_reproducibility(application_frame):
    first = make_splits(application_frame, random_seed=7)
    second = make_splits(application_frame, random_seed=7)
    for left, right in zip(first, second):
        assert left["SK_ID_CURR"].tolist() == right["SK_ID_CURR"].tolist()
    assert sum(len(partition) for partition in first) == len(application_frame)


def test_model_prediction_output(application_frame):
    train_raw, validation_raw, _ = make_splits(application_frame, random_seed=11)
    train = build_features(train_raw)
    validation = build_features(validation_raw).reindex(columns=train.columns)
    numeric, categorical = infer_feature_types(train)
    transformer = build_preprocessor(numeric, categorical)
    train_matrix = transformer.fit_transform(train)
    model = _build_xgboost(scale_pos_weight=1.0)
    model.set_params(n_estimators=5, n_jobs=1)
    model.fit(train_matrix, train_raw["TARGET"])
    probabilities = model.predict_proba(transformer.transform(validation))[:, 1]
    assert probabilities.shape == (len(validation),)
    assert np.all((probabilities >= 0) & (probabilities <= 1))
