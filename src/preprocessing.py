"""Train-fitted preprocessing for numerical and categorical Phase 1 features."""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, OneHotEncoder, StandardScaler


def infer_feature_types(features: pd.DataFrame) -> tuple[list[str], list[str]]:
    numeric = features.select_dtypes(include=["number", "bool"]).columns.tolist()
    categorical = [column for column in features.columns if column not in numeric]
    if not numeric or not categorical:
        raise ValueError("The selected feature set must contain numeric and categorical columns")
    return numeric, categorical


def build_preprocessor(numeric_features: list[str], categorical_features: list[str]) -> ColumnTransformer:
    """Build an unfitted transformer. Fit only with training features."""
    numerical = Pipeline([("imputer", SimpleImputer(strategy="median")), ("scaler", StandardScaler())])
    categorical = Pipeline([
        ("imputer", SimpleImputer(strategy="most_frequent")),
        ("encoder", OneHotEncoder(handle_unknown="ignore")),
    ])
    return ColumnTransformer([
        ("numeric", numerical, numeric_features),
        ("categorical", categorical, categorical_features),
    ], remainder="drop")


def as_float(values) -> np.ndarray:
    """Numeric columns as float (None and unparseable values become NaN)."""
    return pd.DataFrame(values).apply(pd.to_numeric, errors="coerce").to_numpy(dtype=float)


def build_tree_preprocessor(numeric_features: list[str], categorical_features: list[str]) -> ColumnTransformer:
    """Unfitted transformer for tree models that keeps numeric NaN.

    Numeric columns are only cast to float, so a gradient-boosted model learns its own direction
    for missing values ("no credit history provided" stays distinct from an average history);
    trees need no scaling. The cast matters for single applications built from JSON, where an
    empty field would otherwise make a column non-numeric. Categorical columns are imputed and
    one-hot encoded as in v1.
    """
    categorical = Pipeline([
        ("imputer", SimpleImputer(strategy="most_frequent")),
        ("encoder", OneHotEncoder(handle_unknown="ignore")),
    ])
    return ColumnTransformer([
        ("numeric", FunctionTransformer(as_float, feature_names_out="one-to-one"), numeric_features),
        ("categorical", categorical, categorical_features),
    ], remainder="drop")
