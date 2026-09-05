"""Configurable illustrative decision policy engine for calibrated credit risk."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

DEFAULT_POLICY_VERSION = "illustrative_policy_v1"
DEFAULT_APPROVE_THRESHOLD = 0.10
DEFAULT_REVIEW_THRESHOLD = 0.20


@dataclass(frozen=True)
class DecisionPolicy:
    """Configurable credit risk decision policy containing thresholds and policy version.

    NOTE: These thresholds are illustrative project assumptions and are NOT
    official banking, CIBIL, RBI, or industry-standard credit thresholds.
    """

    approve_threshold: float = DEFAULT_APPROVE_THRESHOLD
    review_threshold: float = DEFAULT_REVIEW_THRESHOLD
    policy_version: str = DEFAULT_POLICY_VERSION

    def __post_init__(self) -> None:
        if not (0.0 <= self.approve_threshold <= self.review_threshold <= 1.0):
            raise ValueError(
                f"Invalid thresholds: require 0.0 <= approve_threshold ({self.approve_threshold}) "
                f"<= review_threshold ({self.review_threshold}) <= 1.0"
            )

    @property
    def thresholds(self) -> dict[str, float]:
        return {
            "approve_threshold": self.approve_threshold,
            "review_threshold": self.review_threshold,
        }


DEFAULT_POLICY = DecisionPolicy()


def validate_pd(pd: Any) -> float:
    """Validate that calibrated probability of default is a valid numeric probability in [0, 1]."""
    if pd is None:
        raise ValueError("Calibrated PD cannot be None")
    try:
        val = float(pd)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Calibrated PD must be a numeric value, got {type(pd).__name__}") from exc

    if math.isnan(val):
        raise ValueError("Calibrated PD cannot be NaN")
    if math.isinf(val):
        raise ValueError("Calibrated PD cannot be infinite")
    if val < 0.0 or val > 1.0:
        raise ValueError(f"Calibrated PD must be between 0.0 and 1.0, got {val}")
    return val


def evaluate_decision(pd: Any, policy: DecisionPolicy | None = None) -> dict[str, Any]:
    """Translate calibrated PD into an illustrative risk category and lending decision.

    Decisions and risk categories are based strictly on calibrated PD against policy thresholds.
    SHAP explanations MUST NOT be used to determine the decision.
    """
    valid_pd = validate_pd(pd)
    active_policy = policy or DEFAULT_POLICY

    if valid_pd < active_policy.approve_threshold:
        risk_category = "LOW"
        decision = "APPROVE"
    elif valid_pd < active_policy.review_threshold:
        risk_category = "MEDIUM"
        decision = "MANUAL_REVIEW"
    else:
        risk_category = "HIGH"
        decision = "REJECT"

    return {
        "pd": valid_pd,
        "risk_category": risk_category,
        "decision": decision,
        "policy_version": active_policy.policy_version,
        "thresholds": active_policy.thresholds,
    }
