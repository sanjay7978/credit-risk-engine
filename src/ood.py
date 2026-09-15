"""Out-of-Distribution (OOD) and covariate anomaly detection engine (Phase 7).

This module implements a dual-layer distributional anomaly detection system:
1. Empirical Quantile Envelopes (0.05% to 99.95%) on key continuous financial attributes.
2. Multivariate Density Anomaly Scoring via Isolation Forest.

GOVERNANCE & ADVISORY DISCLAIMER:
OOD detection evaluates whether an incoming applicant profile deviates substantially
from the historical training distribution. It is an anomaly/distributional detection
safeguard, NOT a direct measurement of epistemic uncertainty, and does NOT alter,
replace, or fabricate calibrated default probabilities.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import RobustScaler

from src.features import build_features
from src.validation import IDENTIFIER_COLUMN

OOD_KEY_CONTINUOUS_FEATURES = [
    "AMT_INCOME_TOTAL",
    "AMT_CREDIT",
    "AMT_ANNUITY",
    "credit_to_income",
    "annuity_to_income",
    "goods_to_credit",
    "employment_years",
    "DAYS_LAST_PHONE_CHANGE",
    "CNT_FAM_MEMBERS",
]

DEFAULT_LOWER_QUANTILE = 0.0005  # 0.05th percentile
DEFAULT_UPPER_QUANTILE = 0.9995  # 99.95th percentile

OOD_DISCLAIMER = (
    "Distributional anomaly detection only; does not replace or modify calibrated default probability."
)


class OODDetector:
    """Distributional anomaly detector combining quantile envelopes and an Isolation Forest."""

    def __init__(
        self,
        features: list[str] | None = None,
        lower_quantile: float = DEFAULT_LOWER_QUANTILE,
        upper_quantile: float = DEFAULT_UPPER_QUANTILE,
        contamination: float = 0.03,
        random_state: int = 42,
        random_seed: int | None = None,
    ) -> None:
        self.features = features or list(OOD_KEY_CONTINUOUS_FEATURES)
        self.lower_quantile = lower_quantile
        self.upper_quantile = upper_quantile
        self.contamination = contamination
        self.random_state = random_seed if random_seed is not None else random_state

        self.quantile_bounds_: dict[str, tuple[float, float]] = {}
        self.scaler_: RobustScaler | None = None
        self.isolation_forest_: IsolationForest | None = None
        self.score_min_: float = 0.0
        self.score_max_: float = 1.0
        self.is_fitted_: bool = False

    def _extract_feature_frame(self, data: pd.DataFrame) -> pd.DataFrame:
        """Extract or build the continuous feature set needed for OOD detection."""
        df = data.copy()
        if IDENTIFIER_COLUMN not in df.columns:
            df[IDENTIFIER_COLUMN] = np.arange(100000, 100000 + len(df))

        # Build engineered features if missing
        missing_engineered = [f for f in self.features if f not in df.columns]
        if missing_engineered:
            feats = build_features(df)
            for f in self.features:
                if f not in df.columns and f in feats.columns:
                    df[f] = feats[f]

        extracted = df.loc[:, [f for f in self.features if f in df.columns]].copy()
        for f in self.features:
            if f not in extracted.columns:
                extracted[f] = np.nan
        return extracted.loc[:, self.features]

    def fit(self, train_df: pd.DataFrame) -> "OODDetector":
        """Fit quantile envelopes and Isolation Forest on training data.

        Must be executed strictly on the training partition to prevent data leakage.
        """
        feats_df = self._extract_feature_frame(train_df)

        # 1. Empirical Quantile Envelopes
        self.quantile_bounds_ = {}
        for col in self.features:
            valid_vals = feats_df[col].dropna()
            if len(valid_vals) > 0:
                q_low = float(valid_vals.quantile(self.lower_quantile))
                q_high = float(valid_vals.quantile(self.upper_quantile))
                self.quantile_bounds_[col] = (q_low, q_high)
            else:
                self.quantile_bounds_[col] = (-np.inf, np.inf)

        # 2. Impute median and scale for Isolation Forest
        clean_df = feats_df.copy()
        for col in self.features:
            clean_df[col] = clean_df[col].fillna(clean_df[col].median())

        self.scaler_ = RobustScaler()
        scaled_mat = self.scaler_.fit_transform(clean_df)

        # 3. Fit Isolation Forest
        self.isolation_forest_ = IsolationForest(
            n_estimators=100,
            contamination=self.contamination,
            random_state=self.random_state,
            n_jobs=-1,
        )
        self.isolation_forest_.fit(scaled_mat)

        # Compute empirical range of anomaly scores on training data for normalization and thresholding
        raw_scores = -self.isolation_forest_.score_samples(scaled_mat)
        self.score_min_ = float(np.min(raw_scores))
        self.score_max_ = float(np.max(raw_scores))
        self.score_p99_ = float(np.percentile(raw_scores, 99.0))
        self.score_p999_ = float(np.percentile(raw_scores, 99.9))
        self.is_fitted_ = True
        return self

    def _normalize_score(self, raw_score: float) -> float:
        """Normalize raw Isolation Forest score to [0, 1] range."""
        if self.score_max_ <= self.score_min_:
            return 0.5
        norm = (raw_score - self.score_min_) / (self.score_max_ - self.score_min_)
        return float(np.clip(norm, 0.0, 1.0))

    def assess_applicant(self, applicant_data: dict[str, Any] | pd.Series | pd.DataFrame) -> dict[str, Any]:
        """Perform an advisory Out-of-Distribution evaluation for a single applicant."""
        if not self.is_fitted_:
            raise ValueError("OODDetector must be fitted before calling assess_applicant()")

        if isinstance(applicant_data, dict):
            raw_frame = pd.DataFrame([applicant_data])
        elif isinstance(applicant_data, pd.Series):
            raw_frame = applicant_data.to_frame().T
        elif isinstance(applicant_data, pd.DataFrame):
            raw_frame = applicant_data.copy()
        else:
            raise TypeError(f"Expected dict, Series, or DataFrame, got {type(applicant_data).__name__}")

        feats_df = self._extract_feature_frame(raw_frame).iloc[0:1].copy()

        # 1. Quantile envelope check
        flagged_features = []
        for col in self.features:
            val = feats_df[col].iloc[0]
            if pd.notna(val) and col in self.quantile_bounds_:
                q_low, q_high = self.quantile_bounds_[col]
                if val < q_low:
                    flagged_features.append({
                        "feature": col,
                        "value": round(float(val), 4),
                        "lower_bound": round(q_low, 4),
                        "upper_bound": round(q_high, 4),
                        "direction": "BELOW_MINIMUM",
                        "description": f"{col} ({val:,.2f}) is below training 0.05% threshold ({q_low:,.2f})",
                    })
                elif val > q_high:
                    flagged_features.append({
                        "feature": col,
                        "value": round(float(val), 4),
                        "lower_bound": round(q_low, 4),
                        "upper_bound": round(q_high, 4),
                        "direction": "ABOVE_MAXIMUM",
                        "description": f"{col} ({val:,.2f}) exceeds training 99.95% threshold ({q_high:,.2f})",
                    })

        # 2. Isolation Forest score
        clean_df = feats_df.copy()
        for col in self.features:
            med_val = (self.quantile_bounds_[col][0] + self.quantile_bounds_[col][1]) / 2.0
            clean_df[col] = clean_df[col].fillna(med_val)

        scaled = self.scaler_.transform(clean_df)
        raw_score = float(-self.isolation_forest_.score_samples(scaled)[0])
        norm_score = self._normalize_score(raw_score)

        # 3. Classify severity
        num_flags = len(flagged_features)
        p99 = getattr(self, "score_p99_", 0.65)
        p999 = getattr(self, "score_p999_", 0.75)

        if raw_score >= p999 or num_flags >= 2:
            severity = "HIGH"
            is_ood = True
            recommended_action = "UNDERWRITER_REVIEW_REQUIRED"
            explanation = (
                f"Severe covariate anomaly detected (score: {norm_score:.2f}, "
                f"{num_flags} extreme quantile violations). Model prediction should be verified by an underwriter."
            )
        elif raw_score >= p99 or num_flags == 1:
            severity = "MODERATE"
            is_ood = True
            recommended_action = "UNDERWRITER_REVIEW_REQUIRED"
            explanation = (
                f"Moderate distribution shift detected (score: {norm_score:.2f}, "
                f"{num_flags} extreme quantile violations). Review borrower financials."
            )
        else:
            severity = "NORMAL"
            is_ood = False
            recommended_action = "STANDARD_PROCESSING"
            explanation = "Applicant profile is consistent with historical origination distributions."

        return {
            "is_ood": is_ood,
            "ood_score": round(norm_score, 4),
            "severity": severity,
            "flagged_features": flagged_features,
            "recommended_action": recommended_action,
            "method": "empirical_quantile_envelope_and_isolation_forest",
            "disclaimer": OOD_DISCLAIMER,
        }

    def save(self, filepath: str | Path = "models/ood_detector.joblib") -> None:
        """Persist fitted detector artifact."""
        Path(filepath).parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self, filepath)

    @classmethod
    def load(cls, filepath: str | Path = "models/ood_detector.joblib") -> "OODDetector":
        """Load persisted detector artifact."""
        if not os.path.exists(filepath):
            raise FileNotFoundError(f"Persisted OOD detector artifact not found at {filepath}")
        return joblib.load(filepath)


def load_ood_detector(filepath: str | Path = "models/ood_detector.joblib") -> OODDetector:
    """Convenience helper to load persisted OODDetector artifact."""
    return OODDetector.load(filepath)

