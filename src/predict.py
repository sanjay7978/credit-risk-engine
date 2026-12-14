"""Serializable prediction wrapper and Phase 2B end-to-end applicant assessment interface."""

from __future__ import annotations

import json
import logging
import os
import sys
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from src.features import build_features, build_features_for


@dataclass
class CreditRiskPredictor:
    """Predict default probabilities from raw approved application fields (Phase 1)."""

    preprocessor: object
    model: object
    feature_columns: list[str]

    def predict_proba(self, raw_data: pd.DataFrame) -> np.ndarray:
        features = build_features(raw_data).loc[:, self.feature_columns]
        return self.model.predict_proba(self.preprocessor.transform(features))


from src.decision import DEFAULT_POLICY, DecisionPolicy, apply_hard_rules, evaluate_decision
from src.reason_codes import generate_principal_reasons, generate_reason_codes
from src.validation import IDENTIFIER_COLUMN, validate_application_data

logger = logging.getLogger(__name__)

DEFAULT_MODEL_VERSION = "xgboost_calibrated_v1"


@dataclass
class DecisionEngineArtifacts:
    """Persisted models and transformers required for end-to-end risk assessment."""

    preprocessor: object
    model: object
    feature_columns: list[str]
    calibrator: object
    model_version: str = DEFAULT_MODEL_VERSION
    bundle_id: str | None = None
    bundle_hash: str | None = None
    bundle_model_version: str | None = None
    calibration_version: str = "platt_v1.0.0"
    feature_pipeline_version: str = "features_v1.0.0"
    policy_version: str = "illustrative_policy_v2"
    ood_detector: object | None = None


def _ensure_unpickling_compatibility() -> None:
    """Ensure PlattCalibrator unpickles safely even if dumped under __main__."""
    import src.calibration
    main_module = sys.modules.get("__main__")
    if main_module is not None:
        if not hasattr(main_module, "PlattCalibrator"):
            setattr(main_module, "PlattCalibrator", src.calibration.PlattCalibrator)
        if not hasattr(main_module, "CalibratedCreditRiskPredictor"):
            setattr(main_module, "CalibratedCreditRiskPredictor", src.calibration.CalibratedCreditRiskPredictor)


def _artifacts_from_bundle(bundle) -> DecisionEngineArtifacts:
    """Serving artifacts and version provenance from a verified ModelBundle."""
    vm = bundle.manifest.get("version_metadata", {})
    m_ver = bundle.manifest.get("model_version") or vm.get("model_version", DEFAULT_MODEL_VERSION)
    c_ver = bundle.manifest.get("calibration_version") or vm.get("calibration_version", "platt_v1.0.0")
    f_ver = bundle.manifest.get("feature_pipeline_version") or vm.get("feature_pipeline_version", "features_v1.0.0")
    p_ver = bundle.manifest.get("policy_version") or vm.get("policy_version", "illustrative_policy_v2")
    return DecisionEngineArtifacts(
        preprocessor=bundle.preprocessor,
        model=bundle.model,
        feature_columns=bundle.feature_columns,
        calibrator=bundle.calibrator,
        # v1 records keep their historical label; later pipelines record the bundle's own version.
        model_version=DEFAULT_MODEL_VERSION if f_ver == "features_v1.0.0" else m_ver,
        bundle_id=bundle.bundle_id,
        bundle_hash=bundle.bundle_hash,
        bundle_model_version=m_ver,
        calibration_version=c_ver,
        feature_pipeline_version=f_ver,
        policy_version=p_ver,
        ood_detector=bundle.ood_detector,
    )


CHAMPION_BUNDLE_ENV = "CHAMPION_BUNDLE_DIR"


def configured_champion_dir() -> Path | None:
    """The serving bundle set by CHAMPION_BUNDLE_DIR, if any. Promotion is a change to this setting."""
    value = os.environ.get(CHAMPION_BUNDLE_ENV, "").strip()
    return Path(value) if value else None


LEGACY_ARTIFACTS_ENV = "ALLOW_LEGACY_ARTIFACTS"


def legacy_artifacts_allowed() -> bool:
    """Whether a bundle that fails to load may fall back to the loose, unverified files in models/."""
    return os.environ.get(LEGACY_ARTIFACTS_ENV, "").strip() == "1"


@lru_cache(maxsize=4)
def load_engine_artifacts(artifacts_dir: str = "models") -> DecisionEngineArtifacts:
    """Load and cache Phase 1 candidate model, preprocessor, and Phase 2A calibrator.

    Prefers verified Phase 9 ModelBundle when available in artifacts_dir or models/bundles/champion-v1.0.0.
    For the default artifacts_dir, CHAMPION_BUNDLE_DIR overrides that choice, and a configured bundle
    that fails to load is an error rather than a silent fallback to another model. A discovered
    bundle that fails to load is logged at ERROR and re-raised, unless ALLOW_LEGACY_ARTIFACTS=1 permits
    the fallback to the loose artifacts in artifacts_dir.
    """
    root = Path(artifacts_dir)
    _ensure_unpickling_compatibility()

    configured = configured_champion_dir() if artifacts_dir == "models" else None
    if configured is not None:
        from src.mlops.bundle import ModelBundle
        return _artifacts_from_bundle(ModelBundle.load(configured))

    # Check for verified ModelBundle
    target_bundle_path = None
    if (root / "bundle_manifest.json").exists():
        target_bundle_path = root
    elif (root / "bundles" / "champion-v1.0.0" / "bundle_manifest.json").exists():
        target_bundle_path = root / "bundles" / "champion-v1.0.0"

    if target_bundle_path is not None:
        try:
            from src.mlops.bundle import ModelBundle
            return _artifacts_from_bundle(ModelBundle.load(target_bundle_path))
        except Exception:
            logger.error("The verified model bundle at %s failed to load.", target_bundle_path, exc_info=True)
            if not legacy_artifacts_allowed():
                raise
            logger.error("ALLOW_LEGACY_ARTIFACTS=1: falling back to the unverified loose artifacts in %s.", root)

    preprocessor = joblib.load(root / "candidate" / "xgboost_preprocessor.joblib")
    model = joblib.load(root / "candidate" / "xgboost_model.joblib")
    metadata = json.loads((root / "model_metadata.json").read_text())
    feature_columns = metadata["feature_list"]
    calibrator = joblib.load(root / "platt_calibrator.joblib")
    ood_path = root / "ood_detector.joblib"

    return DecisionEngineArtifacts(
        preprocessor=preprocessor,
        model=model,
        feature_columns=feature_columns,
        calibrator=calibrator,
        model_version=DEFAULT_MODEL_VERSION,
        bundle_id="champion-v1.0.0",
        bundle_hash=None,
        ood_detector=joblib.load(ood_path) if ood_path.is_file() else None,
    )


def assess_applicant(
    applicant_data: dict[str, Any] | pd.Series | pd.DataFrame,
    *,
    policy: DecisionPolicy | None = None,
    top_n_reasons: int = 3,
    artifacts_dir: str = "models",
    enable_ood: bool = False,
    ood_detector_path: str = "models/ood_detector.joblib",
    enable_uncertainty: bool = False,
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
    10. Optionally attach the advisory PD range and band-ambiguity flag (src/uncertainty.py).

    Parameters
    ----------
    applicant_data: Single applicant's raw fields as a dict, Series, or 1-row DataFrame.
    policy: Optional DecisionPolicy (defaults to illustrative_policy_v2).
    top_n_reasons: Number of top positive and negative reason codes to return.
    artifacts_dir: Path to directory containing persisted model artifacts.
    enable_ood: If True, attach advisory OOD detection assessment.
    ood_detector_path: Path to persisted OODDetector artifact.
    enable_uncertainty: If True, attach the advisory PD range. It never changes the PD or the decision,
        and a failure to compute it is recorded as unavailable instead of failing the assessment.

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

    validate_application_data(raw_frame, require_target=False, enforce_input_caps=True)

    artifacts = load_engine_artifacts(artifacts_dir)

    from src.explain import local_explanation, transformed_feature_names

    # 1. Feature engineering & ColumnTransformer
    features = build_features_for(artifacts.feature_pipeline_version, raw_frame).loc[:, artifacts.feature_columns]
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

    # 4. SHAP explainability (reusing existing Phase 2A local_explanation). Every feature's
    #    attribution is kept: principal reasons group features before ranking them.
    explanation = local_explanation(artifacts.model, transformed_df, row_position=0, top_n=len(names))

    # 5. Non-causal reason codes (top contributors) and principal reasons (grouped, eligible)
    reason_codes = generate_reason_codes(
        explanation["increases_risk"],
        explanation["decreases_risk"],
        top_n=top_n_reasons,
    )
    principal_reasons = generate_principal_reasons(explanation["increases_risk"])

    # 6. Policy decision: calibrated PD against the thresholds, then the hard rules (impossible or
    #    clearly unaffordable applications never auto-approve; a HIGH OOD flag is one of them).
    ood_assessment = None
    if enable_ood:
        # Prefer the detector packaged with the serving bundle, so the check matches the model.
        detector = artifacts.ood_detector
        if detector is None:
            from src.ood import load_ood_detector
            detector = load_ood_detector(ood_detector_path)
        ood_assessment = detector.assess_applicant(raw_frame)
    decision_result = apply_hard_rules(
        evaluate_decision(calibrated_pd, policy=policy), raw_frame.iloc[0], ood=ood_assessment, policy=policy
    )

    output: dict[str, Any] = {
        "model_version": artifacts.model_version,
        "raw_probability": raw_probability,
        "pd": calibrated_pd,
        "risk_category": decision_result["risk_category"],
        "decision": decision_result["decision"],
        "reason_codes": reason_codes,
        "principal_reasons": principal_reasons,
        "policy_rules": decision_result["policy_rules"],
        "policy": {
            "policy_version": decision_result["policy_version"],
            "thresholds": decision_result["thresholds"],
        },
        "bundle_id": getattr(artifacts, "bundle_id", None),
        "bundle_hash": getattr(artifacts, "bundle_hash", None),
        "bundle_model_version": getattr(artifacts, "bundle_model_version", None),
        "calibration_version": getattr(artifacts, "calibration_version", "platt_v1.0.0"),
        "feature_pipeline_version": getattr(artifacts, "feature_pipeline_version", "features_v1.0.0"),
    }
    if decision_result.get("model_decision"):
        output["model_decision"] = decision_result["model_decision"]
    if ood_assessment is not None:
        output["ood_assessment"] = ood_assessment

    if enable_uncertainty:
        output["uncertainty"] = _uncertainty_for(
            artifacts, artifacts_dir, raw_frame, raw_probability, calibrated_pd, policy or DEFAULT_POLICY
        )

    return output


def _uncertainty_for(artifacts: Any, artifacts_dir: str, raw_frame: pd.DataFrame, raw_probability: float, calibrated_pd: float, policy: DecisionPolicy) -> dict[str, Any]:
    """The advisory PD range, or an "unavailable" record saying why. Never raises."""
    from src import uncertainty

    try:
        profile = uncertainty.load_profile(artifacts_dir, getattr(artifacts, "bundle_hash", None))
        return uncertainty.assess_uncertainty(
            raw_frame=raw_frame,
            artifacts=artifacts,
            raw_probability=raw_probability,
            calibrated_pd=calibrated_pd,
            policy=policy,
            profile=profile,
        )
    except uncertainty.ProfileUnavailable as exc:
        return uncertainty.unavailable(str(exc))
    except Exception as exc:  # the range is advisory: scoring must never depend on it
        logger.warning("Uncertainty range failed: %s", exc)
        return uncertainty.unavailable("the range could not be computed")
