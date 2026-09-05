"""Human-readable, non-causal reason code generation from SHAP feature attributions."""

from __future__ import annotations

from typing import Any

# Curated non-causal explanation templates for top observed model features.
# Language describes model attribution, NOT real-world causality.
FEATURE_REASON_TEMPLATES: dict[str, dict[str, str]] = {
    "employment_years": {
        "increases_risk": "Shorter employment tenure contributed to higher predicted risk.",
        "decreases_risk": "Longer employment history reduced the model's predicted risk.",
    },
    "AMT_GOODS_PRICE": {
        "increases_risk": "The goods price of the loan contributed to higher predicted risk.",
        "decreases_risk": "The goods price of the loan contributed to lower predicted risk.",
    },
    "goods_to_credit": {
        "increases_risk": "The goods-to-credit ratio contributed to higher predicted risk.",
        "decreases_risk": "A higher goods-to-credit ratio contributed to lower predicted risk.",
    },
    "DAYS_LAST_PHONE_CHANGE": {
        "increases_risk": "Recent phone or contact change contributed to higher predicted risk.",
        "decreases_risk": "Longer duration since last phone change contributed to lower predicted risk.",
    },
    "AMT_ANNUITY": {
        "increases_risk": "The applicant's loan annuity amount contributed to higher predicted risk.",
        "decreases_risk": "The applicant's loan annuity amount contributed to lower predicted risk.",
    },
    "REGION_POPULATION_RELATIVE": {
        "increases_risk": "The applicant's region population density contributed to higher predicted risk.",
        "decreases_risk": "The applicant's region population density contributed to lower predicted risk.",
    },
    "NAME_INCOME_TYPE_Working": {
        "increases_risk": "Income type categorization as working contributed to higher predicted risk.",
        "decreases_risk": "Income type categorization as working contributed to lower predicted risk.",
    },
    "FLAG_WORK_PHONE": {
        "increases_risk": "Work phone registration status contributed to higher predicted risk.",
        "decreases_risk": "Presence of a verified work phone contributed to lower predicted risk.",
    },
    "OWN_CAR_AGE": {
        "increases_risk": "Vehicle age profile contributed to higher predicted risk.",
        "decreases_risk": "Vehicle age profile contributed to lower predicted risk.",
    },
    "FLAG_DOCUMENT_3": {
        "increases_risk": "Document 3 filing status contributed to higher predicted risk.",
        "decreases_risk": "Document 3 filing status contributed to lower predicted risk.",
    },
    "AMT_CREDIT": {
        "increases_risk": "A larger credit loan amount contributed to higher predicted risk.",
        "decreases_risk": "The requested credit amount contributed to lower predicted risk.",
    },
}

GENERIC_TEMPLATES: dict[str, str] = {
    "increases_risk": "The model associated this feature with higher predicted risk.",
    "decreases_risk": "The model associated this feature with lower predicted risk.",
}


def create_reason_code(feature: str, shap_value: float) -> dict[str, Any]:
    """Transform a single feature's SHAP contribution into a structured, non-causal reason code."""
    val = float(shap_value)
    direction = "increases_risk" if val > 0 else "decreases_risk"

    feature_templates = FEATURE_REASON_TEMPLATES.get(feature)
    if feature_templates and direction in feature_templates:
        reason = feature_templates[direction]
    else:
        reason = GENERIC_TEMPLATES[direction]

    return {
        "feature": str(feature),
        "direction": direction,
        "shap_value": val,
        "reason": reason,
    }


def generate_reason_codes(
    increases_risk: list[dict[str, Any]] | None = None,
    decreases_risk: list[dict[str, Any]] | None = None,
    *,
    top_n: int = 3,
) -> list[dict[str, Any]]:
    """Generate top N positive and negative reason codes from local SHAP attributions.

    Parameters
    ----------
    increases_risk: list of feature attribution dicts with 'feature' and 'shap_value'
    decreases_risk: list of feature attribution dicts with 'feature' and 'shap_value'
    top_n: number of top positive and negative contributors to include (must be >= 1)
    """
    if top_n < 1:
        raise ValueError(f"top_n must be >= 1, got {top_n}")

    reason_codes: list[dict[str, Any]] = []

    if increases_risk:
        # Sort descending by SHAP value, filtering strictly positive contributions
        positives = [item for item in increases_risk if item.get("shap_value", 0) > 0]
        positives.sort(key=lambda item: item["shap_value"], reverse=True)
        for item in positives[:top_n]:
            reason_codes.append(create_reason_code(item["feature"], item["shap_value"]))

    if decreases_risk:
        # Sort ascending (most negative first) by SHAP value, filtering strictly negative contributions
        negatives = [item for item in decreases_risk if item.get("shap_value", 0) < 0]
        negatives.sort(key=lambda item: item["shap_value"])
        for item in negatives[:top_n]:
            reason_codes.append(create_reason_code(item["feature"], item["shap_value"]))

    return reason_codes
