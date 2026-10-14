"""Centralized configuration definitions for Phase 9 MLOps & Model Lifecycle.

Defines typed configurations for dataset splits, model training hyperparameters,
calibration, decision policies, monitoring thresholds, and deployment runtime environments.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class DatasetConfig:
    """Dataset file location and identification."""

    benchmark_data_path: str = "data/evaluation/test_benchmark.csv.gz"
    raw_data_path: str = "data/raw/application_train.csv"
    target_column: str = "TARGET"
    id_column: str = "SK_ID_CURR"


@dataclass(frozen=True)
class SplitConfig:
    """Deterministic application dataset splitting parameters."""

    random_seed: int = 42
    train_fraction: float = 0.70
    validation_fraction: float = 0.15
    test_fraction: float = 0.15
    stratify_column: str = "TARGET"


@dataclass(frozen=True)
class HyperparameterConfig:
    """Champion XGBoost training hyperparameters."""

    max_depth: int = 4
    learning_rate: float = 0.05
    n_estimators: int = 350
    scale_pos_weight: float = 11.387280223686082
    colsample_bytree: float = 0.8
    subsample: float = 0.8
    tree_method: str = "hist"
    reg_lambda: float = 1.0
    min_child_weight: int = 5
    random_state: int = 42
    eval_metric: str = "logloss"


@dataclass(frozen=True)
class CalibrationConfig:
    """Probability calibration parameters."""

    method: str = "sigmoid_platt_scaling"
    solver: str = "lbfgs"
    random_state: int = 42
    epsilon: float = 1e-6


@dataclass(frozen=True)
class PolicyConfig:
    """Three-tier credit decision policy thresholds."""

    policy_version: str = "illustrative_policy_v1"
    approve_threshold: float = 0.10
    review_threshold: float = 0.20


@dataclass(frozen=True)
class InitialMonitoringThresholds:
    """Initial project-defined monitoring heuristics and review triggers.

    NOTE: These are project-defined monitoring heuristics, not universal regulatory
    or mathematical mandates. Production monitoring thresholds should eventually be
    empirically validated against historical loan performance and business risk appetite.
    """

    # Origination-time Population Stability Index (PSI)
    psi_warning_threshold: float = 0.10
    psi_critical_threshold: float = 0.20

    # Phase 7 OOD Anomaly Detection Rate
    ood_warning_rate: float = 0.03
    ood_critical_rate: float = 0.07

    # Phase 8 Adverse Impact Screening
    air_screening_threshold: float = 0.80
    air_warning_threshold: float = 0.70

    # Delayed-label realized default rate deviation
    realized_default_rate_max_gap: float = 0.03


@dataclass
class EnvironmentConfig:
    """Deployment runtime environment and infrastructure settings."""

    environment: str = field(default_factory=lambda: os.getenv("ENVIRONMENT", "development"))
    database_url: str = field(
        default_factory=lambda: os.getenv(
            "DATABASE_URL",
            "postgresql+psycopg://credit_risk_user:credit_risk_password@localhost:5433/credit_risk",
        )
    )
    bundles_dir: str = field(default_factory=lambda: os.getenv("BUNDLES_DIR", "models/bundles"))
    enable_ood_safeguard: bool = field(
        default_factory=lambda: os.getenv("ENABLE_OOD_SAFEGUARD", "true").lower() in ("true", "1")
    )
    enable_uncertainty: bool = field(
        default_factory=lambda: os.getenv("ENABLE_UNCERTAINTY", "true").lower() in ("true", "1")
    )
    enable_shadow_evaluation: bool = field(
        default_factory=lambda: os.getenv("SHADOW_EVALUATION_ENABLED", "false").lower() in ("true", "1")
    )
    log_level: str = field(default_factory=lambda: os.getenv("LOG_LEVEL", "INFO"))


# Shared default instances
DEFAULT_DATASET_CONFIG = DatasetConfig()
DEFAULT_SPLIT_CONFIG = SplitConfig()
DEFAULT_HYPERPARAMETERS = HyperparameterConfig()
DEFAULT_CALIBRATION_CONFIG = CalibrationConfig()
DEFAULT_POLICY_CONFIG = PolicyConfig()
DEFAULT_MONITORING_THRESHOLDS = InitialMonitoringThresholds()
DEFAULT_ENV_CONFIG = EnvironmentConfig()
