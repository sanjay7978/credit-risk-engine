"""Serializable prediction wrapper for the selected Phase 1 model."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from src.features import build_features


@dataclass
class CreditRiskPredictor:
    """Predict default probabilities from raw approved application fields."""

    preprocessor: object
    model: object
    feature_columns: list[str]

    def predict_proba(self, raw_data: pd.DataFrame) -> np.ndarray:
        features = build_features(raw_data).loc[:, self.feature_columns]
        return self.model.predict_proba(self.preprocessor.transform(features))
