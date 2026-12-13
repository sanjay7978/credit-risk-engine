"""Configurable illustrative decision policy engine for calibrated credit risk."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

DEFAULT_POLICY_VERSION = "illustrative_policy_v2"
DEFAULT_APPROVE_THRESHOLD = 0.10
DEFAULT_REVIEW_THRESHOLD = 0.20

# Hard-rule limits (illustrative). Trees extrapolate flat outside the training range, so the PD
# alone can approve an impossible application. Each limit sits at or a little beyond the
# 99.95th-percentile (0.05th for income) envelope stored in models/ood_detector.joblib:
#   income 0.05th pct 31,500  -> floor 15,000
#   credit_to_income 99.95th 21.9 -> cap 25
#   annuity_to_income 99.95th 0.81 -> cap 1.0
#   AMT_CREDIT 99.95th 2.52M -> cap 3.0M
DEFAULT_MIN_ANNUAL_INCOME = 15_000.0
DEFAULT_MAX_CREDIT_TO_INCOME = 25.0
DEFAULT_MAX_ANNUITY_TO_INCOME = 1.0
DEFAULT_MAX_CREDIT_AMOUNT = 3_000_000.0

_DECISION_RANK = {"APPROVE": 0, "MANUAL_REVIEW": 1, "REJECT": 2}


@dataclass(frozen=True)
class DecisionPolicy:
    """Configurable credit risk decision policy containing thresholds and policy version.

    NOTE: These thresholds and hard-rule limits are illustrative project assumptions and are
    NOT official banking, CIBIL, RBI, or industry-standard credit thresholds.
    """

    approve_threshold: float = DEFAULT_APPROVE_THRESHOLD
    review_threshold: float = DEFAULT_REVIEW_THRESHOLD
    policy_version: str = DEFAULT_POLICY_VERSION
    min_annual_income: float = DEFAULT_MIN_ANNUAL_INCOME
    max_credit_to_income: float = DEFAULT_MAX_CREDIT_TO_INCOME
    # Raw AMT_ANNUITY / AMT_INCOME_TOTAL, the same ratio as the model's annuity_to_income feature.
    # AMT_ANNUITY is a roughly monthly payment and income is annual, so 1.0 means one month's
    # payment equal to a full year's income: far outside any plausible application.
    max_annuity_to_income: float = DEFAULT_MAX_ANNUITY_TO_INCOME
    max_credit_amount: float = DEFAULT_MAX_CREDIT_AMOUNT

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


def _num(value: Any) -> float | None:
    try:
        val = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(val) else val


def evaluate_hard_rules(applicant: Any, ood: dict[str, Any] | None = None, policy: DecisionPolicy | None = None) -> list[dict[str, Any]]:
    """The hard policy rules an application breaks (empty when none). Deterministic on the raw inputs."""
    pol = policy or DEFAULT_POLICY
    get = applicant.get if hasattr(applicant, "get") else (lambda k, d=None: d)
    income, credit, annuity = _num(get("AMT_INCOME_TOTAL")), _num(get("AMT_CREDIT")), _num(get("AMT_ANNUITY"))
    fired: list[dict[str, Any]] = []

    def hit(rule_id: str, description: str, value: float, limit: float) -> None:
        fired.append({"rule_id": rule_id, "description": description, "value": round(value, 4), "limit": limit})

    if income is not None and income < pol.min_annual_income:
        hit("MIN_INCOME", f"Annual income is below {pol.min_annual_income:,.0f}.", income, pol.min_annual_income)
    if credit is not None and credit > pol.max_credit_amount:
        hit("MAX_CREDIT", f"Credit amount is above {pol.max_credit_amount:,.0f}.", credit, pol.max_credit_amount)
    if income and income > 0:
        if credit is not None and credit / income > pol.max_credit_to_income:
            hit("MAX_CREDIT_TO_INCOME", f"Credit is above {pol.max_credit_to_income:g}x annual income.", credit / income, pol.max_credit_to_income)
        if annuity is not None and annuity / income > pol.max_annuity_to_income:
            hit("MAX_ANNUITY_TO_INCOME", f"Repayment is above {pol.max_annuity_to_income:g}x annual income.", annuity / income, pol.max_annuity_to_income)
    if ood and ood.get("severity") == "HIGH":
        hit("OOD_HIGH", "The application is far outside the data the model was trained on.", ood.get("ood_score", 0.0), 0.0)
    return fired


def apply_hard_rules(
    decision_result: dict[str, Any],
    applicant: Any,
    ood: dict[str, Any] | None = None,
    policy: DecisionPolicy | None = None,
) -> dict[str, Any]:
    """Return decision_result with hard rules applied. A rule hit never leaves APPROVE: it raises the
    decision to at least MANUAL_REVIEW (risk at least MEDIUM); REJECT stays REJECT. The PD is unchanged.
    Always sets policy_rules; sets model_decision only when a rule changed the decision."""
    out = dict(decision_result)
    rules = evaluate_hard_rules(applicant, ood=ood, policy=policy)
    out["policy_rules"] = rules
    if rules and _DECISION_RANK[out["decision"]] < _DECISION_RANK["MANUAL_REVIEW"]:
        out["model_decision"] = {"decision": out["decision"], "risk_category": out["risk_category"]}
        out["decision"] = "MANUAL_REVIEW"
        out["risk_category"] = "MEDIUM"
    return out
