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
    # Credit-history features (feature pipeline v2), sent with the application as a summary.
    "bureau_loans": {
        "increases_risk": "The number of credit bureau loans on record contributed to higher predicted risk.",
        "decreases_risk": "The number of credit bureau loans on record contributed to lower predicted risk.",
    },
    "bureau_active_loans": {
        "increases_risk": "The number of active credit bureau loans contributed to higher predicted risk.",
        "decreases_risk": "The number of active credit bureau loans contributed to lower predicted risk.",
    },
    "bureau_debt_to_credit": {
        "increases_risk": "Outstanding debt relative to active credit limits contributed to higher predicted risk.",
        "decreases_risk": "Low outstanding debt relative to active credit limits contributed to lower predicted risk.",
    },
    "bureau_max_days_overdue": {
        "increases_risk": "Days overdue on credit bureau loans contributed to higher predicted risk.",
        "decreases_risk": "No days overdue on credit bureau loans contributed to lower predicted risk.",
    },
    "bureau_overdue_amount": {
        "increases_risk": "An overdue amount on credit bureau loans contributed to higher predicted risk.",
        "decreases_risk": "No overdue amount on credit bureau loans contributed to lower predicted risk.",
    },
    "bureau_years_since_last_credit": {
        "increases_risk": "The time since the most recent bureau credit contributed to higher predicted risk.",
        "decreases_risk": "The time since the most recent bureau credit contributed to lower predicted risk.",
    },
    "prev_applications": {
        "increases_risk": "The number of previous applications with this lender contributed to higher predicted risk.",
        "decreases_risk": "The number of previous applications with this lender contributed to lower predicted risk.",
    },
    "prev_refused_share": {
        "increases_risk": "The share of previous applications that were refused contributed to higher predicted risk.",
        "decreases_risk": "Few refused previous applications contributed to lower predicted risk.",
    },
    "prev_years_since_last_decision": {
        "increases_risk": "The time since the last previous application contributed to higher predicted risk.",
        "decreases_risk": "The time since the last previous application contributed to lower predicted risk.",
    },
    "inst_late_share": {
        "increases_risk": "The share of past instalments paid late contributed to higher predicted risk.",
        "decreases_risk": "Past instalments paid on time contributed to lower predicted risk.",
    },
    "inst_mean_days_late": {
        "increases_risk": "How late past instalments were paid contributed to higher predicted risk.",
        "decreases_risk": "Past instalments paid on or before the due date contributed to lower predicted risk.",
    },
    "inst_underpaid_share": {
        "increases_risk": "The share of past instalments paid short contributed to higher predicted risk.",
        "decreases_risk": "Past instalments paid in full contributed to lower predicted risk.",
    },
    "pos_max_days_past_due": {
        "increases_risk": "Days past due on previous point-of-sale loans contributed to higher predicted risk.",
        "decreases_risk": "No days past due on previous point-of-sale loans contributed to lower predicted risk.",
    },
    "cc_mean_utilisation": {
        "increases_risk": "Credit card balance relative to the limit contributed to higher predicted risk.",
        "decreases_risk": "Low credit card utilisation contributed to lower predicted risk.",
    },
    "cc_max_days_past_due": {
        "increases_risk": "Days past due on credit cards contributed to higher predicted risk.",
        "decreases_risk": "No days past due on credit cards contributed to lower predicted risk.",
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


# ---------------------------------------------------------------------------------------
# Principal reasons (adverse-action style statements)
#
# Model features are grouped by the applicant characteristic they describe, so a one-hot
# category or a set of related inputs yields one reason. Only groups with a specific,
# applicant-understandable statement may be stated; the rest are excluded with a written
# rationale. Statements name the factor without asserting a direction or a cause, because
# the model is not monotonic and SHAP attributions are not causal.
# ---------------------------------------------------------------------------------------

PRINCIPAL_REASONS_VERSION = "principal_reasons_v1"
MAX_PRINCIPAL_REASONS = 4

# key: (code, statement, feature names or one-hot prefixes ending in "_")
ELIGIBLE_REASON_GROUPS: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "credit_to_income": ("PR01", "Amount of credit requested relative to income", ("credit_to_income",)),
    "repayment_burden": ("PR02", "Size of loan repayments relative to income", ("annuity_to_income",)),
    "income": ("PR03", "Level of income", ("AMT_INCOME_TOTAL",)),
    "credit_amount": ("PR04", "Amount of credit requested", ("AMT_CREDIT",)),
    "repayment_amount": ("PR05", "Size of scheduled loan repayments", ("AMT_ANNUITY",)),
    "goods": ("PR06", "Price of goods financed relative to the credit amount", ("AMT_GOODS_PRICE", "goods_to_credit")),
    "employment": ("PR07", "Length of employment", ("employment_years", "employment_missing")),
    "income_type": ("PR08", "Type of income", ("NAME_INCOME_TYPE_",)),
    "occupation": ("PR09", "Occupation", ("OCCUPATION_TYPE_",)),
    "employer_type": ("PR10", "Type of employer", ("ORGANIZATION_TYPE_",)),
    "contract_type": ("PR11", "Type of loan requested", ("NAME_CONTRACT_TYPE_",)),
    "enquiries": ("PR12", "Number of recent credit bureau enquiries", ("AMT_REQ_CREDIT_BUREAU_",)),
    "contact_stability": ("PR13", "Time since contact details last changed", ("DAYS_LAST_PHONE_CHANGE",)),
    "housing": ("PR14", "Housing situation and property ownership", ("NAME_HOUSING_TYPE_", "FLAG_OWN_REALTY_")),
    "vehicle": ("PR15", "Vehicle ownership", ("FLAG_OWN_CAR_", "OWN_CAR_AGE")),
    # Credit history (feature pipeline v2)
    "bureau_accounts": ("PR16", "Number of existing credit accounts", ("bureau_loans", "bureau_active_loans")),
    "bureau_utilisation": ("PR17", "Amount owed on existing credit relative to credit limits", ("bureau_debt_to_credit",)),
    "bureau_delinquency": ("PR18", "Overdue payments on existing credit", ("bureau_max_days_overdue", "bureau_overdue_amount")),
    "credit_recency": ("PR19", "Time since most recent credit", ("bureau_years_since_last_credit",)),
    "previous_applications": (
        "PR20", "Number and outcome of previous applications",
        ("prev_applications", "prev_refused_share", "prev_years_since_last_decision"),
    ),
    "repayment_history": (
        "PR21", "Timeliness and completeness of past loan repayments",
        ("inst_late_share", "inst_mean_days_late", "inst_underpaid_share", "pos_max_days_past_due"),
    ),
    "card_history": ("PR22", "Credit card balances and payment history", ("cc_mean_utilisation", "cc_max_days_past_due")),
}

# key: (label, rationale, feature names or one-hot prefixes ending in "_")
EXCLUDED_REASON_GROUPS: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "application_timing": (
        "Application day and hour",
        "When an application was submitted says nothing about the applicant's creditworthiness.",
        ("WEEKDAY_APPR_PROCESS_START_", "HOUR_APPR_PROCESS_START"),
    ),
    "documents": (
        "Document indicators",
        "Document flags are unlabelled in the source data, so no specific reason can be stated.",
        ("FLAG_DOCUMENT_",),
    ),
    "region": (
        "Region population density",
        "A geographic characteristic; not stated as a reason because of fair-lending sensitivity.",
        ("REGION_POPULATION_RELATIVE",),
    ),
    "household": (
        "Household composition",
        "Can relate to familial status; excluded from stated reasons pending policy review.",
        ("CNT_CHILDREN", "CNT_FAM_MEMBERS", "children_to_family"),
    ),
    "accompanied_by": (
        "Who accompanied the applicant",
        "Describes the application visit, not the applicant's credit.",
        ("NAME_TYPE_SUITE_",),
    ),
    "contact_channels": (
        "Phone and email provided",
        "Contact-channel indicators do not describe creditworthiness.",
        ("FLAG_PHONE", "FLAG_EMAIL", "FLAG_EMP_PHONE", "FLAG_WORK_PHONE"),
    ),
}


def _matches(feature: str, patterns: tuple[str, ...]) -> bool:
    return any(feature.startswith(p) if p.endswith("_") else feature == p for p in patterns)


def reason_group_for(feature: str) -> tuple[str, bool]:
    """Return (group key, eligible) for a model feature. Unknown features are ineligible."""
    for key, (_, _, patterns) in ELIGIBLE_REASON_GROUPS.items():
        if _matches(feature, patterns):
            return key, True
    for key, (_, _, patterns) in EXCLUDED_REASON_GROUPS.items():
        if _matches(feature, patterns):
            return key, False
    return f"unmapped:{feature}", False


def generate_principal_reasons(
    contributions: list[dict[str, Any]],
    *,
    max_reasons: int = MAX_PRINCIPAL_REASONS,
) -> dict[str, Any]:
    """Select the principal reasons an adverse decision would state.

    Parameters
    ----------
    contributions: every feature's local attribution, as dicts with 'feature' and 'shap_value'.
    max_reasons: maximum number of reasons to state (adverse-action notices commonly give up to 4).

    Returns
    -------
    dict with 'reasons' (eligible groups that raised the estimate, strongest first),
    'excluded' (ineligible groups that ranked at least as high as a stated reason, with the
    rationale for not stating them), and 'version'.
    """
    totals: dict[str, float] = {}
    members: dict[str, list[tuple[str, float]]] = {}
    for item in contributions:
        value = float(item.get("shap_value", 0.0))
        key, _ = reason_group_for(str(item["feature"]))
        totals[key] = totals.get(key, 0.0) + value
        members.setdefault(key, []).append((str(item["feature"]), value))

    adverse = sorted((key for key, total in totals.items() if total > 0), key=lambda k: totals[k], reverse=True)
    stated = [key for key in adverse if key in ELIGIBLE_REASON_GROUPS][:max_reasons]

    reasons = []
    for key in stated:
        code, statement, _ = ELIGIBLE_REASON_GROUPS[key]
        features = [name for name, value in sorted(members[key], key=lambda m: m[1], reverse=True) if value > 0]
        reasons.append({"code": code, "group": key, "statement": statement, "contribution": round(totals[key], 6), "features": features})

    # Report an excluded factor only if it outranks the weakest stated reason (or fewer than
    # max_reasons could be stated), so reviewers see what was deliberately left out.
    floor = totals[stated[-1]] if len(stated) == max_reasons else 0.0
    excluded = []
    for key in adverse:
        if key in ELIGIBLE_REASON_GROUPS or totals[key] < floor:
            continue
        if key.startswith("unmapped:"):
            label, rationale = key.split(":", 1)[1], "No reviewed statement exists for this model feature."
        else:
            label, rationale, _ = EXCLUDED_REASON_GROUPS[key]
        excluded.append({"group": key, "label": label, "rationale": rationale, "contribution": round(totals[key], 6)})

    return {"version": PRINCIPAL_REASONS_VERSION, "reasons": reasons, "excluded": excluded}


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
