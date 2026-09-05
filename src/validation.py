"""Lightweight input validation for the application-level Phase 1 dataset."""

from __future__ import annotations

from collections.abc import Mapping

import pandas as pd

from src.features import RAW_FEATURES

IDENTIFIER_COLUMN = "SK_ID_CURR"
TARGET_COLUMN = "TARGET"
DOCUMENT_COLUMNS = [f"FLAG_DOCUMENT_{number}" for number in range(2, 22)]


class DataValidationError(ValueError):
    """Raised when input data cannot safely enter the Phase 1 pipeline."""


def required_columns(require_target: bool = True) -> list[str]:
    columns = [IDENTIFIER_COLUMN, *RAW_FEATURES]
    if require_target:
        columns.append(TARGET_COLUMN)
    return list(dict.fromkeys(columns))


def validate_application_data(
    data: pd.DataFrame,
    *,
    require_target: bool = True,
    known_categories: Mapping[str, set[str]] | None = None,
) -> None:
    """Validate schema, target, key, and a small set of safe domain constraints."""
    missing_columns = sorted(set(required_columns(require_target)) - set(data.columns))
    if missing_columns:
        raise DataValidationError(f"Missing required columns: {missing_columns}")
    if data[IDENTIFIER_COLUMN].isna().any():
        raise DataValidationError("SK_ID_CURR contains missing values")
    if data[IDENTIFIER_COLUMN].duplicated().any():
        raise DataValidationError("SK_ID_CURR must be unique at the application level")
    if require_target:
        target = data[TARGET_COLUMN]
        if target.isna().any() or not target.isin([0, 1]).all():
            raise DataValidationError("TARGET must be complete and binary with values 0 or 1")

    for column in ["AMT_INCOME_TOTAL", "AMT_CREDIT"]:
        if (data[column].dropna() <= 0).any():
            raise DataValidationError(f"{column} must be positive when present")
    nonnegative = [
        "AMT_ANNUITY", "AMT_GOODS_PRICE", "CNT_CHILDREN", "CNT_FAM_MEMBERS",
        "OWN_CAR_AGE", "REGION_POPULATION_RELATIVE",
        *[column for column in RAW_FEATURES if column.startswith("AMT_REQ_CREDIT_BUREAU_")],
    ]
    for column in nonnegative:
        if (data[column].dropna() < 0).any():
            raise DataValidationError(f"{column} must be non-negative when present")
    if not data["HOUR_APPR_PROCESS_START"].dropna().between(0, 23).all():
        raise DataValidationError("HOUR_APPR_PROCESS_START must be between 0 and 23")
    if not data["DAYS_EMPLOYED"].dropna().apply(lambda value: value <= 0 or value == 365243).all():
        raise DataValidationError("DAYS_EMPLOYED must be non-positive or use the documented 365243 sentinel")
    if not data["DAYS_LAST_PHONE_CHANGE"].dropna().le(0).all():
        raise DataValidationError("DAYS_LAST_PHONE_CHANGE must be non-positive")
    for column in DOCUMENT_COLUMNS:
        if not data[column].dropna().isin([0, 1]).all():
            raise DataValidationError(f"{column} must contain only 0 or 1")
    if known_categories:
        for column, permitted_values in known_categories.items():
            if column in data.columns:
                unexpected = set(data[column].dropna().astype(str)) - set(permitted_values)
                if unexpected:
                    raise DataValidationError(f"Unexpected categories in {column}: {sorted(unexpected)}")
