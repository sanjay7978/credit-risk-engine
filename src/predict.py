"""Serializable prediction wrapper and Phase 2B end-to-end applicant assessment interface."""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from src.features import build_features


@dataclass
class CreditRiskPredictor:
    """Predict default probabilities from raw approved application fields (Phase 1)."""

    preprocessor: object
    model: object
    feature_columns: list[str]

    def predict_proba(self, raw_data: pd.DataFrame) -> np.ndarray:
        features = build_features(raw_data).loc[:, self.feature_columns]
        return self.model.predict_proba(self.preprocessor.transform(features))


from src.decision import DecisionPolicy, evaluate_decision
from src.reason_codes import generate_reason_codes
from src.validation import IDENTIFIER_COLUMN, validate_application_data

DEFAULT_MODEL_VERSION = "xgboost_calibrated_v1"


@dataclass
class DecisionEngineArtifacts:
    """Persisted models and transformers required for end-to-end risk assessment."""

    preprocessor: object
    model: object
    feature_columns: list[str]
    calibrator: object
    model_version: str = DEFAULT_MODEL_VERSION


def _ensure_unpickling_compatibility() -> None:
    """Ensure PlattCalibrator unpickles safely even if dumped under __main__."""
    import src.calibration
    main_module = sys.modules.get("__main__")
    if main_module is not None:
        if not hasattr(main_module, "PlattCalibrator"):
            setattr(main_module, "PlattCalibrator", src.calibration.PlattCalibrator)
        if not hasattr(main_module, "CalibratedCreditRiskPredictor"):
            setattr(main_module, "CalibratedCreditRiskPredictor", src.calibration.CalibratedCreditRiskPredictor)


@lru_cache(maxsize=2)
def load_engine_artifacts(artifacts_dir: str = "models") -> DecisionEngineArtifacts:
    """Load and cache Phase 1 candidate model, preprocessor, and Phase 2A calibrator."""
    root = Path(artifacts_dir)
    _ensure_unpickling_compatibility()

    preprocessor = joblib.load(root / "candidate" / "xgboost_preprocessor.joblib")
    model = joblib.load(root / "candidate" / "xgboost_model.joblib")
    metadata = json.loads((root / "model_metadata.json").read_text())
    feature_columns = metadata["feature_list"]
    calibrator = joblib.load(root / "platt_calibrator.joblib")

    return DecisionEngineArtifacts(
        preprocessor=preprocessor,
        model=model,
        feature_columns=feature_columns,
        calibrator=calibrator,
        model_version=DEFAULT_MODEL_VERSION,
    )


def assess_applicant(
    applicant_data: dict[str, Any] | pd.Series | pd.DataFrame,
    *,
    policy: DecisionPolicy | None = None,
    top_n_reasons: int = 3,
    artifacts_dir: str = "models",
    enable_ood: bool = False,
    ood_detector_path: str = "models/ood_detector.joblib",
) -> dict[str, Any]:
    """Perform an end-to-end assessment of a single loan applicant.

    Flow:
    1. Validate raw applicant input schema and domain bounds.
    2. Extract leakage-safe engineered features.
    3. Transform features via fitted ColumnTransformer.
    4. Predict raw XGBoost probability.
    5. Calibrate probability to produce reliable Probability of Default (PD).
    6. Compute TreeSHAP attributions.
    7. Generate non-causal reason codes for top positive and negative contributors.
    8. Determine risk category and lending decision using the decision policy.
    9. Optionally attach advisory OOD assessment safeguard (Phase 7).

    Parameters
    ----------
    applicant_data: Single applicant's raw fields as a dict, Series, or 1-row DataFrame.
    policy: Optional DecisionPolicy (defaults to illustrative_policy_v1).
    top_n_reasons: Number of top positive and negative reason codes to return.
    artifacts_dir: Path to directory containing persisted model artifacts.
    enable_ood: If True, attach advisory OOD detection assessment.
    ood_detector_path: Path to persisted OODDetector artifact.

    Returns
    -------
    dict containing model_version, raw_probability, pd, risk_category,
    decision, reason_codes, policy metadata, and optional ood_assessment.
    """
    if isinstance(applicant_data, dict):
        raw_frame = pd.DataFrame([applicant_data])
    elif isinstance(applicant_data, pd.Series):
        raw_frame = applicant_data.to_frame().T
    elif isinstance(applicant_data, pd.DataFrame):
        if len(applicant_data) != 1:
            raise ValueError(f"assess_applicant expects exactly 1 applicant row, got {len(applicant_data)} rows")
        raw_frame = applicant_data.copy()
    else:
        raise TypeError(
            f"applicant_data must be a dict, pd.Series, or 1-row pd.DataFrame, got {type(applicant_data).__name__}"
        )

    # Provide a default identifier if not supplied, ensuring schema validation succeeds
    if IDENTIFIER_COLUMN not in raw_frame.columns:
        raw_frame[IDENTIFIER_COLUMN] = 100000

    validate_application_data(raw_frame, require_target=False)

    artifacts = load_engine_artifacts(artifacts_dir)

    from src.explain import local_explanation, transformed_feature_names

    # 1. Feature engineering & ColumnTransformer
    features = build_features(raw_frame).loc[:, artifacts.feature_columns]
    matrix = artifacts.preprocessor.transform(features)
    names = transformed_feature_names(artifacts.preprocessor)
    transformed_df = pd.DataFrame(
        matrix.toarray() if hasattr(matrix, "toarray") else matrix,
        columns=names,
        index=raw_frame.index,
    )

    # 2. Raw XGBoost prediction
    raw_probability = float(artifacts.model.predict_proba(matrix)[:, 1][0])

    # 3. Platt calibration
    calibrated_pd = float(artifacts.calibrator.predict_proba(np.array([raw_probability]))[0])

    # 4. SHAP explainability (reusing existing Phase 2A local_explanation)
    explanation = local_explanation(artifacts.model, transformed_df, row_position=0, top_n=top_n_reasons)

    # 5. Non-causal reason codes
    reason_codes = generate_reason_codes(
        explanation["increases_risk"],
        explanation["decreases_risk"],
        top_n=top_n_reasons,
    )

    # 6. Policy decision based strictly on calibrated PD
    decision_result = evaluate_decision(calibrated_pd, policy=policy)

    output: dict[str, Any] = {
        "model_version": artifacts.model_version,
        "raw_probability": raw_probability,
        "pd": calibrated_pd,
        "risk_category": decision_result["risk_category"],
        "decision": decision_result["decision"],
        "reason_codes": reason_codes,
        "policy": {
            "policy_version": decision_result["policy_version"],
            "thresholds": decision_result["thresholds"],
        },
    }

    if enable_ood:
        from src.ood import load_ood_detector
        detector = load_ood_detector(ood_detector_path)
        output["ood_assessment"] = detector.assess_applicant(raw_frame)

    return output
