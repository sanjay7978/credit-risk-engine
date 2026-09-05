import numpy as np

from src.features import SENTINEL_DAYS_EMPLOYED, build_features


def test_feature_engineering_replaces_employment_sentinel(application_frame):
    application_frame.loc[0, "DAYS_EMPLOYED"] = SENTINEL_DAYS_EMPLOYED
    features = build_features(application_frame)
    assert "DAYS_EMPLOYED" not in features.columns
    assert np.isnan(features.loc[0, "employment_years"])
    assert features.loc[0, "employment_missing"] == 1
    assert features.loc[1, "employment_missing"] == 0
    assert "credit_to_income" in features.columns
