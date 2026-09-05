from src.features import build_features
from src.preprocessing import build_preprocessor, infer_feature_types


def test_preprocessing_handles_missing_and_unknown_categories(application_frame):
    train = build_features(application_frame.iloc[:20])
    holdout = build_features(application_frame.iloc[20:])
    numeric, categorical = infer_feature_types(train)
    preprocessor = build_preprocessor(numeric, categorical)
    transformed_train = preprocessor.fit_transform(train)
    holdout.loc[:, "NAME_CONTRACT_TYPE"] = "New product"
    transformed_holdout = preprocessor.transform(holdout)
    assert transformed_train.shape[1] == transformed_holdout.shape[1]
    assert transformed_holdout.shape[0] == len(holdout)
