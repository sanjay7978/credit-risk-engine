from __future__ import annotations

import copy
import hashlib
import json
import shutil
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from src.features import build_features_for
from src.predict import _ensure_unpickling_compatibility


class ModelIntegrityError(Exception):
    """Raised when a model bundle fails cryptographic integrity or compatibility checks."""
    pass


def compute_file_sha256(filepath: str | Path) -> tuple[str, int]:
    """Compute the SHA-256 checksum and size in bytes of a file on disk."""
    path = Path(filepath)
    if not path.is_file():
        raise ModelIntegrityError(f"Artifact file not found: {filepath}")

    hasher = hashlib.sha256()
    size = 0
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            hasher.update(chunk)
            size += len(chunk)

    return hasher.hexdigest(), size


def compute_canonical_bundle_hash(pre_manifest: dict[str, Any]) -> str:
    """Compute SHA-256 hash over a canonical pre-manifest dictionary WITHOUT bundle_hash.

    Deterministic serialization ensures key ordering and compact separators.
    """
    if "bundle_hash" in pre_manifest:
        raise ValueError("pre_manifest dictionary must NOT contain bundle_hash (non-circular design)")

    canonical_bytes = json.dumps(pre_manifest, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical_bytes).hexdigest()


def verify_bundle_integrity(bundle_dir: str | Path) -> dict[str, Any]:
    """Cryptographically verify a bundle directory against its bundle_manifest.json.

    Steps:
    1. Confirm bundle_manifest.json exists.
    2. Extract bundle_hash and compute canonical hash on remaining manifest fields.
    3. Verify computed canonical hash matches declared bundle_hash.
    4. Compute SHA-256 for each artifact file on disk and compare with manifest entries.

    Returns the verified manifest dictionary.
    Raises ModelIntegrityError if any discrepancy is detected.
    """
    root = Path(bundle_dir)
    manifest_path = root / "bundle_manifest.json"
    if not manifest_path.is_file():
        raise ModelIntegrityError(f"bundle_manifest.json not found in bundle directory: {bundle_dir}")

    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise ModelIntegrityError(f"Failed to parse bundle_manifest.json: {exc}") from exc

    declared_bundle_hash = manifest.get("bundle_hash")
    if not declared_bundle_hash:
        raise ModelIntegrityError("bundle_manifest.json is missing required bundle_hash field")

    # Verify manifest canonical hash
    pre_manifest = copy.deepcopy(manifest)
    pre_manifest.pop("bundle_hash", None)
    expected_bundle_hash = compute_canonical_bundle_hash(pre_manifest)

    if declared_bundle_hash != expected_bundle_hash:
        raise ModelIntegrityError(
            f"Bundle manifest checksum mismatch! Declared: {declared_bundle_hash} | Recomputed: {expected_bundle_hash}"
        )

    # Verify individual artifact files
    artifacts = manifest.get("artifacts", {})
    if not artifacts:
        raise ModelIntegrityError("bundle_manifest.json contains no artifact definitions")

    for filename, meta in artifacts.items():
        artifact_path = root / filename
        if not artifact_path.is_file():
            raise ModelIntegrityError(f"Declared artifact file missing from bundle: {filename}")

        expected_hash = meta.get("sha256")
        expected_size = meta.get("size_bytes")
        actual_hash, actual_size = compute_file_sha256(artifact_path)

        if actual_hash != expected_hash:
            raise ModelIntegrityError(
                f"Artifact hash mismatch for {filename}: expected {expected_hash}, calculated {actual_hash}"
            )
        if expected_size is not None and actual_size != expected_size:
            raise ModelIntegrityError(
                f"Artifact size mismatch for {filename}: expected {expected_size} bytes, got {actual_size} bytes"
            )

    return manifest


@dataclass
class ModelBundle:
    """In-memory, cryptographically verified production model bundle."""

    bundle_id: str
    bundle_dir: Path
    manifest: dict[str, Any]
    model: Any
    preprocessor: Any
    calibrator: Any
    ood_detector: Any | None
    feature_columns: list[str]
    bundle_hash: str
    model_version: str
    calibration_version: str
    feature_pipeline_version: str
    policy_version: str

    def predict_raw_proba(self, raw_data: pd.DataFrame) -> np.ndarray:
        """Predict raw XGBoost probabilities from un-engineered raw application dataframe."""
        features = build_features_for(self.feature_pipeline_version, raw_data).loc[:, self.feature_columns]
        X_trans = self.preprocessor.transform(features)
        return self.model.predict_proba(X_trans)[:, 1]

    def predict_calibrated_pd(self, raw_data: pd.DataFrame) -> np.ndarray:
        """Predict Platt-calibrated Probability of Default (PD)."""
        raw_probs = self.predict_raw_proba(raw_data)
        return self.calibrator.predict_proba(raw_probs)

    def dry_run_self_test(self) -> None:
        """Execute a compatibility self-test verifying pipeline end-to-end execution."""
        from src.features import RAW_FEATURES

        categorical = {
            "NAME_CONTRACT_TYPE": "Cash loans",
            "NAME_INCOME_TYPE": "Working",
            "OCCUPATION_TYPE": "Laborers",
            "ORGANIZATION_TYPE": "Business Entity Type 3",
            "FLAG_OWN_CAR": "N",
            "FLAG_OWN_REALTY": "Y",
            "NAME_HOUSING_TYPE": "House / apartment",
            "NAME_TYPE_SUITE": "Unaccompanied",
            "WEEKDAY_APPR_PROCESS_START": "MONDAY",
        }
        dummy_applicant: dict[str, Any] = {}
        for column in RAW_FEATURES:
            if column in categorical:
                dummy_applicant[column] = categorical[column]
            elif column.startswith("FLAG_DOCUMENT_") or column.startswith("FLAG_"):
                dummy_applicant[column] = 0
            elif column.startswith("AMT_REQ_CREDIT_BUREAU_"):
                dummy_applicant[column] = 0.0
            elif column == "DAYS_EMPLOYED":
                dummy_applicant[column] = -1500.0
            elif column == "DAYS_LAST_PHONE_CHANGE":
                dummy_applicant[column] = -500.0
            elif column == "HOUR_APPR_PROCESS_START":
                dummy_applicant[column] = 10
            elif column == "AMT_INCOME_TOTAL":
                dummy_applicant[column] = 150000.0
            elif column == "AMT_CREDIT":
                dummy_applicant[column] = 500000.0
            elif column == "AMT_ANNUITY":
                dummy_applicant[column] = 25000.0
            elif column == "AMT_GOODS_PRICE":
                dummy_applicant[column] = 450000.0
            elif column == "REGION_POPULATION_RELATIVE":
                dummy_applicant[column] = 0.02
            elif column == "OWN_CAR_AGE":
                dummy_applicant[column] = 5.0
            elif column == "CNT_FAM_MEMBERS":
                dummy_applicant[column] = 2.0
            elif column == "CNT_CHILDREN":
                dummy_applicant[column] = 0
            else:
                dummy_applicant[column] = 0.0

        df = pd.DataFrame([dummy_applicant])
        pd_val = self.predict_calibrated_pd(df)[0]

        if not np.isfinite(pd_val) or not (0.0 <= pd_val <= 1.0):
            raise ModelIntegrityError(f"Dry run self-test produced invalid PD: {pd_val}")

        if self.ood_detector is not None:
            ood_res = self.ood_detector.assess_applicant(df)
            if "is_ood" not in ood_res:
                raise ModelIntegrityError("OOD detector dry-run failed to return is_ood")

        return True

    @classmethod
    def load(cls, bundle_dir: str | Path, verify: bool = True) -> ModelBundle:
        """Load and cryptographically verify a ModelBundle from disk."""
        root = Path(bundle_dir)
        _ensure_unpickling_compatibility()

        if verify:
            manifest = verify_bundle_integrity(root)
        else:
            manifest_path = root / "bundle_manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

        model = joblib.load(root / "model.joblib")
        preprocessor = joblib.load(root / "preprocessor.joblib")
        calibrator = joblib.load(root / "calibrator.joblib")

        ood_detector = None
        ood_path = root / "ood_detector.joblib"
        if ood_path.is_file():
            try:
                ood_detector = joblib.load(ood_path)
            except Exception:
                ood_detector = None

        bundle = cls(
            bundle_id=manifest["bundle_id"],
            bundle_dir=root,
            manifest=manifest,
            model=model,
            preprocessor=preprocessor,
            calibrator=calibrator,
            ood_detector=ood_detector,
            feature_columns=manifest["feature_columns"],
            bundle_hash=manifest["bundle_hash"],
            model_version=manifest["model_version"],
            calibration_version=manifest["calibration_version"],
            feature_pipeline_version=manifest["feature_pipeline_version"],
            policy_version=manifest["policy_version"],
        )

        if verify:
            bundle.dry_run_self_test()

        return bundle

    @classmethod
    def pack(
        cls,
        output_bundle_dir: str | Path,
        model_path: str | Path,
        preprocessor_path: str | Path,
        calibrator_path: str | Path,
        ood_detector_path: str | Path | None,
        bundle_id: str,
        model_version: str,
        calibration_version: str,
        feature_pipeline_version: str,
        policy_version: str,
        feature_columns: list[str],
        training_metadata_path: str | Path | None = None,
        evaluation_metrics_path: str | Path | None = None,
        robustness_summary_path: str | Path | None = None,
        fairness_summary_path: str | Path | None = None,
        git_commit: str | None = None,
    ) -> ModelBundle:
        """Pack artifacts into a versioned bundle directory with a non-circular manifest."""
        out_dir = Path(output_bundle_dir)
        out_dir.mkdir(parents=True, exist_ok=True)

        # 1. Copy required binary artifacts
        shutil.copy2(model_path, out_dir / "model.joblib")
        shutil.copy2(preprocessor_path, out_dir / "preprocessor.joblib")
        shutil.copy2(calibrator_path, out_dir / "calibrator.joblib")

        artifacts_map: dict[str, dict[str, Any]] = {}
        for fname in ["model.joblib", "preprocessor.joblib", "calibrator.joblib"]:
            h, sz = compute_file_sha256(out_dir / fname)
            artifacts_map[fname] = {"sha256": h, "size_bytes": sz}

        if ood_detector_path and Path(ood_detector_path).is_file():
            shutil.copy2(ood_detector_path, out_dir / "ood_detector.joblib")
            h, sz = compute_file_sha256(out_dir / "ood_detector.joblib")
            artifacts_map["ood_detector.joblib"] = {"sha256": h, "size_bytes": sz}

        # 2. Copy supplementary metadata if available
        if training_metadata_path and Path(training_metadata_path).is_file():
            shutil.copy2(training_metadata_path, out_dir / "training_metadata.json")
        if evaluation_metrics_path and Path(evaluation_metrics_path).is_file():
            shutil.copy2(evaluation_metrics_path, out_dir / "evaluation_metrics.json")
        if robustness_summary_path and Path(robustness_summary_path).is_file():
            shutil.copy2(robustness_summary_path, out_dir / "robustness_summary.json")
        if fairness_summary_path and Path(fairness_summary_path).is_file():
            shutil.copy2(fairness_summary_path, out_dir / "fairness_summary.json")

        if git_commit is None:
            try:
                git_commit = subprocess.check_output(
                    ["git", "rev-parse", "HEAD"], text=True, stderr=subprocess.DEVNULL
                ).strip()
            except Exception:
                git_commit = "untracked"

        # 3. Construct Canonical Pre-Manifest (WITHOUT bundle_hash)
        pre_manifest = {
            "bundle_id": bundle_id,
            "model_version": model_version,
            "calibration_version": calibration_version,
            "feature_pipeline_version": feature_pipeline_version,
            "policy_version": policy_version,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "git_commit": git_commit,
            "feature_columns": list(feature_columns),
            "artifacts": artifacts_map,
        }

        # 4. Compute Non-Circular Bundle Hash
        bundle_hash = compute_canonical_bundle_hash(pre_manifest)

        # 5. Write Final Manifest with bundle_hash
        final_manifest = copy.deepcopy(pre_manifest)
        final_manifest["bundle_hash"] = bundle_hash
        manifest_path = out_dir / "bundle_manifest.json"
        manifest_path.write_text(json.dumps(final_manifest, indent=2), encoding="utf-8")

        return cls.load(out_dir, verify=True)
        return True

    
