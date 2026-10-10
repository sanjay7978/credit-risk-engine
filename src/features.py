"""Leakage-safe, deterministic feature construction for current applications."""

from __future__ import annotations

import numpy as np
import pandas as pd


DOCUMENT_FEATURES = [f"FLAG_DOCUMENT_{number}" for number in range(2, 22)]
RAW_FEATURES = [
    "NAME_CONTRACT_TYPE", "AMT_CREDIT", "AMT_ANNUITY", "AMT_GOODS_PRICE",
    "AMT_INCOME_TOTAL", "NAME_INCOME_TYPE", "OCCUPATION_TYPE", "ORGANIZATION_TYPE",
    "DAYS_EMPLOYED", "CNT_CHILDREN", "CNT_FAM_MEMBERS", "FLAG_OWN_CAR",
    "OWN_CAR_AGE", "FLAG_OWN_REALTY", "NAME_HOUSING_TYPE", "NAME_TYPE_SUITE",
    "WEEKDAY_APPR_PROCESS_START", "HOUR_APPR_PROCESS_START", "REGION_POPULATION_RELATIVE",
    "FLAG_EMP_PHONE", "FLAG_WORK_PHONE", "FLAG_PHONE", "FLAG_EMAIL",
    *DOCUMENT_FEATURES,
    "DAYS_LAST_PHONE_CHANGE", "AMT_REQ_CREDIT_BUREAU_HOUR", "AMT_REQ_CREDIT_BUREAU_DAY",
    "AMT_REQ_CREDIT_BUREAU_WEEK", "AMT_REQ_CREDIT_BUREAU_MON", "AMT_REQ_CREDIT_BUREAU_QRT",
    "AMT_REQ_CREDIT_BUREAU_YEAR",
]
SENTINEL_DAYS_EMPLOYED = 365243
ENGINEERED_FEATURES = [
    "employment_years", "employment_missing", "credit_to_income", "annuity_to_income",
    "goods_to_credit", "children_to_family",
]


def _safe_ratio(numerator: pd.Series, denominator: pd.Series) -> pd.Series:
    return numerator / denominator.mask(denominator <= 0)


def build_features(data: pd.DataFrame) -> pd.DataFrame:
    """Return approved raw fields plus documented application-time ratios.

    This operation learns no statistics, so it is safe to apply per partition.
    """
    missing_columns = sorted(set(RAW_FEATURES) - set(data.columns))
    if missing_columns:
        raise ValueError(f"Cannot build features; missing columns: {missing_columns}")
    features = data.loc[:, RAW_FEATURES].copy()
    employed_days = features.pop("DAYS_EMPLOYED").replace(SENTINEL_DAYS_EMPLOYED, np.nan)
    features["employment_years"] = -employed_days / 365.25
    features["employment_missing"] = employed_days.isna().astype("int8")
    features["credit_to_income"] = _safe_ratio(features["AMT_CREDIT"], features["AMT_INCOME_TOTAL"])
    features["annuity_to_income"] = _safe_ratio(features["AMT_ANNUITY"], features["AMT_INCOME_TOTAL"])
    features["goods_to_credit"] = _safe_ratio(features["AMT_GOODS_PRICE"], features["AMT_CREDIT"])
    features["children_to_family"] = _safe_ratio(features["CNT_CHILDREN"], features["CNT_FAM_MEMBERS"])
    return features


FEATURE_PIPELINE_V1 = "features_v1.0.0"
FEATURE_PIPELINE_V2 = "features_v2.0.0"


def build_features_v2(data: pd.DataFrame) -> pd.DataFrame:
    """v1 application features plus the credit-history summary (NaN where not provided)."""
    from src.history import history_frame

    return pd.concat([build_features(data), history_frame(data)], axis=1)


def build_features_for(version: str | None, data: pd.DataFrame) -> pd.DataFrame:
    """Build features with the pipeline a model was trained on (its feature_pipeline_version)."""
    if version in (None, FEATURE_PIPELINE_V1):
        return build_features(data)
    if version == FEATURE_PIPELINE_V2:
        return build_features_v2(data)
    raise ValueError(f"Unknown feature pipeline version '{version}'.")
