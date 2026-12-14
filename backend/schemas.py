"""Pydantic schemas for the Credit Risk Decision Engine API."""

from __future__ import annotations

import os
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from src.validation import (
    MAX_AMT_ANNUITY,
    MAX_AMT_CREDIT,
    MAX_AMT_GOODS_PRICE,
    MAX_AMT_INCOME_TOTAL,
    MAX_EMPLOYMENT_YEARS,
    MIN_DAYS_EMPLOYED,
)

DEFAULT_BATCH_MAX = 25


def batch_max_applicants() -> int:
    """Most applicants in one public POST /assess/batch (BATCH_MAX_APPLICANTS, default 25)."""
    try:
        return max(1, int(os.getenv("BATCH_MAX_APPLICANTS", DEFAULT_BATCH_MAX)))
    except ValueError:
        return DEFAULT_BATCH_MAX


# Category fields the champion's encoder knows (values come from its fitted encoder).
CATEGORY_FIELDS = (
    "NAME_CONTRACT_TYPE", "NAME_INCOME_TYPE", "OCCUPATION_TYPE", "ORGANIZATION_TYPE",
    "NAME_HOUSING_TYPE", "NAME_TYPE_SUITE", "WEEKDAY_APPR_PROCESS_START",
)
CATEGORY_MAX_LENGTH = 100


class ApplicantRequest(BaseModel):
    """Raw application-level applicant features strictly matching Phase 1 features.py."""

    model_config = ConfigDict(allow_inf_nan=False)

    # Identifier
    SK_ID_CURR: int | None = Field(default=100000, description="Applicant unique identifier")

    # Financial Information
    AMT_INCOME_TOTAL: float = Field(..., gt=0, le=MAX_AMT_INCOME_TOTAL, description="Total annual income in currency units")
    AMT_CREDIT: float = Field(..., gt=0, le=MAX_AMT_CREDIT, description="Credit amount of the loan")
    AMT_ANNUITY: float | None = Field(default=None, ge=0, le=MAX_AMT_ANNUITY, description="Loan annuity amount")
    AMT_GOODS_PRICE: float | None = Field(default=None, ge=0, le=MAX_AMT_GOODS_PRICE, description="Price of goods for consumer loans")

    # Loan Application Specifics
    NAME_CONTRACT_TYPE: str = Field(..., max_length=CATEGORY_MAX_LENGTH, description="Cash loans or Revolving loans")
    WEEKDAY_APPR_PROCESS_START: str = Field(default="MONDAY", max_length=CATEGORY_MAX_LENGTH, description="Day of week loan application started")
    HOUR_APPR_PROCESS_START: int = Field(default=10, ge=0, le=23, description="Hour of day application started")

    # Employment & Personal Background
    DAYS_EMPLOYED: float = Field(..., ge=MIN_DAYS_EMPLOYED, description="Days employed before application (negative number or 365243 sentinel)")
    NAME_INCOME_TYPE: str = Field(..., max_length=CATEGORY_MAX_LENGTH, description="Income type (e.g. Working, Commercial associate, Pensioner)")
    OCCUPATION_TYPE: str | None = Field(default=None, max_length=CATEGORY_MAX_LENGTH, description="Occupation category")
    ORGANIZATION_TYPE: str = Field(default="Business Entity Type 3", max_length=CATEGORY_MAX_LENGTH, description="Type of employer organization")
    CNT_CHILDREN: int = Field(default=0, ge=0, description="Number of children")
    CNT_FAM_MEMBERS: float | None = Field(default=1.0, ge=1.0, description="Total family member count")

    # Assets & Housing
    FLAG_OWN_CAR: str = Field(default="N", max_length=CATEGORY_MAX_LENGTH, description="Owns a car ('Y' or 'N')")
    OWN_CAR_AGE: float | None = Field(default=None, ge=0, description="Age of applicant car in years")
    FLAG_OWN_REALTY: str = Field(default="Y", max_length=CATEGORY_MAX_LENGTH, description="Owns real estate ('Y' or 'N')")
    NAME_HOUSING_TYPE: str = Field(default="House / apartment", max_length=CATEGORY_MAX_LENGTH, description="Housing situation")
    NAME_TYPE_SUITE: str | None = Field(default="Unaccompanied", max_length=CATEGORY_MAX_LENGTH, description="Who accompanied the applicant")
    REGION_POPULATION_RELATIVE: float = Field(default=0.02, ge=0, description="Normalized population of applicant region")

    # Contact & Bureau Verification
    DAYS_LAST_PHONE_CHANGE: float | None = Field(default=0.0, le=0, description="Days since last phone change (non-positive)")
    FLAG_EMP_PHONE: int = Field(default=1, ge=0, le=1, description="Provided employer phone")
    FLAG_WORK_PHONE: int = Field(default=0, ge=0, le=1, description="Provided work phone")
    FLAG_PHONE: int = Field(default=0, ge=0, le=1, description="Provided home phone")
    FLAG_EMAIL: int = Field(default=0, ge=0, le=1, description="Provided email")

    # Document Flags (FLAG_DOCUMENT_2 to FLAG_DOCUMENT_21)
    FLAG_DOCUMENT_2: int = Field(default=0, ge=0, le=1)
    FLAG_DOCUMENT_3: int = Field(default=1, ge=0, le=1)
    FLAG_DOCUMENT_4: int = Field(default=0, ge=0, le=1)
    FLAG_DOCUMENT_5: int = Field(default=0, ge=0, le=1)
    FLAG_DOCUMENT_6: int = Field(default=0, ge=0, le=1)
    FLAG_DOCUMENT_7: int = Field(default=0, ge=0, le=1)
    FLAG_DOCUMENT_8: int = Field(default=0, ge=0, le=1)
    FLAG_DOCUMENT_9: int = Field(default=0, ge=0, le=1)
    FLAG_DOCUMENT_10: int = Field(default=0, ge=0, le=1)
    FLAG_DOCUMENT_11: int = Field(default=0, ge=0, le=1)
    FLAG_DOCUMENT_12: int = Field(default=0, ge=0, le=1)
    FLAG_DOCUMENT_13: int = Field(default=0, ge=0, le=1)
    FLAG_DOCUMENT_14: int = Field(default=0, ge=0, le=1)
    FLAG_DOCUMENT_15: int = Field(default=0, ge=0, le=1)
    FLAG_DOCUMENT_16: int = Field(default=0, ge=0, le=1)
    FLAG_DOCUMENT_17: int = Field(default=0, ge=0, le=1)
    FLAG_DOCUMENT_18: int = Field(default=0, ge=0, le=1)
    FLAG_DOCUMENT_19: int = Field(default=0, ge=0, le=1)
    FLAG_DOCUMENT_20: int = Field(default=0, ge=0, le=1)
    FLAG_DOCUMENT_21: int = Field(default=0, ge=0, le=1)

    # Credit Bureau Inquiries (defaults to None / missing for imputation)
    AMT_REQ_CREDIT_BUREAU_HOUR: float | None = Field(default=0.0, ge=0)
    AMT_REQ_CREDIT_BUREAU_DAY: float | None = Field(default=0.0, ge=0)
    AMT_REQ_CREDIT_BUREAU_WEEK: float | None = Field(default=0.0, ge=0)
    AMT_REQ_CREDIT_BUREAU_MON: float | None = Field(default=0.0, ge=0)
    AMT_REQ_CREDIT_BUREAU_QRT: float | None = Field(default=0.0, ge=0)
    AMT_REQ_CREDIT_BUREAU_YEAR: float | None = Field(default=0.0, ge=0)

    @field_validator("DAYS_EMPLOYED")
    @classmethod
    def validate_days_employed(cls, value: float) -> float:
        if value > 0 and value != 365243:
            raise ValueError("DAYS_EMPLOYED must be non-positive or use the 365243 sentinel")
        return value

    # Credit history summary (optional; src/history.py). What a lender's system would send from a
    # bureau report and its own records. Used by the challenger model only; leave empty when
    # no history is available.
    bureau_loans: float | None = Field(default=None, ge=0, description="Number of loans the credit bureau reports")
    bureau_active_loans: float | None = Field(default=None, ge=0, description="Number of bureau loans still active")
    bureau_debt_to_credit: float | None = Field(default=None, ge=0, le=10, description="Outstanding debt on active bureau loans / their total credit")
    bureau_max_days_overdue: float | None = Field(default=None, ge=0, description="Most days currently overdue on any bureau loan")
    bureau_overdue_amount: float | None = Field(default=None, ge=0, description="Total amount currently overdue on bureau loans")
    bureau_years_since_last_credit: float | None = Field(default=None, ge=0, le=30, description="Years since the most recent bureau loan was opened")
    prev_applications: float | None = Field(default=None, ge=0, description="Number of earlier applications with this lender")
    prev_refused_share: float | None = Field(default=None, ge=0, le=1, description="Share of earlier applications refused")
    prev_years_since_last_decision: float | None = Field(default=None, ge=0, le=30, description="Years since the most recent earlier application was decided")
    inst_late_share: float | None = Field(default=None, ge=0, le=1, description="Share of installment payments made late")
    inst_mean_days_late: float | None = Field(default=None, ge=0, description="Average days late across installment payments")
    inst_underpaid_share: float | None = Field(default=None, ge=0, le=1, description="Share of installment payments smaller than due")
    pos_max_days_past_due: float | None = Field(default=None, ge=0, description="Most days past due on point-of-sale or cash loans")
    cc_mean_utilisation: float | None = Field(default=None, ge=0, le=10, description="Average card balance / credit limit")
    cc_max_days_past_due: float | None = Field(default=None, ge=0, description="Most days past due on a credit card")

    @field_validator(*CATEGORY_FIELDS)
    @classmethod
    def validate_known_category(cls, value: str | None, info: Any) -> str | None:
        """Reject values the encoder would silently drop (handle_unknown="ignore" changes the PD)."""
        if value is None:
            return value
        from backend.formfill import model_categories

        allowed = model_categories()[info.field_name]
        if value not in allowed:
            sample = ", ".join(repr(v) for v in allowed[:5])
            more = ", ..." if len(allowed) > 5 else ""
            raise ValueError(f"Unknown {info.field_name}; allowed values include {sample}{more}")
        return value

    @model_validator(mode="after")
    def validate_children_fit_household(self) -> "ApplicantRequest":
        if self.CNT_FAM_MEMBERS is not None and self.CNT_CHILDREN >= self.CNT_FAM_MEMBERS:
            raise ValueError("CNT_CHILDREN must be less than CNT_FAM_MEMBERS (household size includes the applicant)")
        return self

    @field_validator("FLAG_OWN_CAR", "FLAG_OWN_REALTY")
    @classmethod
    def validate_binary_flags(cls, value: str) -> str:
        upper = value.strip().upper()
        if upper not in {"Y", "N"}:
            raise ValueError("Flag must be 'Y' or 'N'")
        return upper

    def to_applicant_dict(self) -> dict[str, Any]:
        """Convert to dictionary with exact keys expected by assess_applicant().

        Credit-history fields that were not provided are left out, so the audit snapshot holds
        only what was sent.
        """
        from src.history import HISTORY_COLUMNS

        data = self.model_dump()
        for column in HISTORY_COLUMNS:
            if data.get(column) is None:
                data.pop(column, None)
        return data


class ReasonCodeItem(BaseModel):
    feature: str
    direction: str
    shap_value: float
    reason: str


class PolicyThresholds(BaseModel):
    approve_threshold: float
    review_threshold: float


class PolicyInfo(BaseModel):
    policy_version: str
    thresholds: PolicyThresholds


class OODFlaggedFeature(BaseModel):
    feature: str
    value: float
    lower_bound: float
    upper_bound: float
    direction: str
    description: str


class OODAssessment(BaseModel):
    """Advisory out-of-distribution check. It never changes the PD or the decision."""

    is_ood: bool
    ood_score: float
    severity: str = Field(..., description="NORMAL, MODERATE or HIGH")
    flagged_features: list[OODFlaggedFeature]
    recommended_action: str
    method: str
    disclaimer: str


class UncertaintyBounds(BaseModel):
    low: float
    high: float


class UncertaintyRange(UncertaintyBounds):
    width: float


class UncertaintyFlip(BaseModel):
    input: str
    label: str
    change: str
    pd: float
    decision: str


class UncertaintySensitivity(UncertaintyBounds):
    inputs: list[str]
    steps: list[str]
    flips: list[UncertaintyFlip]


class UncertaintyAssessment(BaseModel):
    """Advisory PD range and band-ambiguity flag. It never changes the PD or the decision."""

    status: str = Field(..., description="ok, or unavailable when no range could be computed")
    method_version: str
    reason: str | None = Field(default=None, description="Why the range is unavailable")
    band_ambiguous: bool = Field(default=False, description="The range crosses a policy threshold")
    drivers: list[str] = Field(default=[], description="calibration and/or input_sensitivity: which signal reaches a threshold")
    calibration: UncertaintyBounds | None = None
    sensitivity: UncertaintySensitivity | None = None
    range: UncertaintyRange | None = None
    thresholds_crossed: list[float] = []
    decisions_reachable: list[str] = []


class PrincipalReason(BaseModel):
    code: str
    group: str
    statement: str
    contribution: float = Field(..., description="Summed SHAP log-odds attribution of the group's features")
    features: list[str]


class ExcludedReason(BaseModel):
    group: str
    label: str
    rationale: str
    contribution: float


class PrincipalReasons(BaseModel):
    """Statements an adverse decision would give, drawn from a fixed list with eligibility rules."""

    version: str
    reasons: list[PrincipalReason]
    excluded: list[ExcludedReason]


class PolicyRule(BaseModel):
    """A hard policy rule that fired: it keeps an application from being auto-approved."""

    rule_id: str
    description: str
    value: float
    limit: float


class ModelDecision(BaseModel):
    """What the PD thresholds alone would have decided, when a policy rule changed it."""

    decision: str
    risk_category: str


class AssessmentResponse(BaseModel):
    """Structured decision engine output."""

    assessment_id: str | None = Field(default=None, description="Unique audit identifier for the assessment")
    model_version: str
    raw_probability: float
    pd: float
    risk_category: str
    decision: str
    reason_codes: list[ReasonCodeItem]
    principal_reasons: PrincipalReasons | None = None
    policy_rules: list[PolicyRule] = Field(default_factory=list, description="Hard policy rules that fired")
    model_decision: ModelDecision | None = Field(default=None, description="The PD-only decision, present when a rule changed it")
    policy: PolicyInfo
    bundle_id: str | None = Field(default=None, description="Active champion bundle identifier")
    bundle_hash: str | None = Field(default=None, description="SHA-256 integrity hash of active champion bundle")
    bundle_model_version: str | None = Field(default=None, description="MLOps semantic model version from active champion bundle")
    ood_assessment: OODAssessment | None = Field(default=None, description="Advisory out-of-distribution check")
    uncertainty: UncertaintyAssessment | None = Field(default=None, description="Advisory PD range and band-ambiguity flag")


class ReviewCreateRequest(BaseModel):
    """Underwriter decision on a recorded assessment."""

    final_decision: Literal["APPROVE", "REJECT"]
    reason_category: str = Field(..., description="One of backend.reviews.REVIEW_REASON_CATEGORIES")
    note: str = Field(..., min_length=10, max_length=1000, description="What the reviewer checked and why they decided")
    reviewer: str = Field(..., min_length=2, max_length=100, description="Reviewer name or ID (self-declared; the API has no authentication)")

    @field_validator("note", "reviewer", mode="before")
    @classmethod
    def strip_text(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value

    @field_validator("reason_category")
    @classmethod
    def validate_reason_category(cls, value: str) -> str:
        from backend.reviews import REVIEW_REASON_CATEGORIES

        if value not in REVIEW_REASON_CATEGORIES:
            raise ValueError(f"reason_category must be one of {sorted(REVIEW_REASON_CATEGORIES)}")
        return value


class ReviewResponse(BaseModel):
    review_id: str
    assessment_id: str
    created_at: str | None = None
    reviewer: str
    model_decision: str
    final_decision: str
    outcome_type: str
    reason_category: str
    note: str


class RecentReviewItem(ReviewResponse):
    calibrated_pd: float
    policy_version: str


class ReviewSummaryResponse(BaseModel):
    pending: int
    manual_review_total: int
    reviewed_total: int
    resolved: dict[str, int]
    confirmed: int
    overrides: dict[str, int]
    automatic_decisions_total: int
    override_rate: float | None = Field(default=None, description="Overrides / automatic (APPROVE + REJECT) decisions")
    reason_categories: dict[str, int]


class AssessmentHistoryItem(BaseModel):
    """Summarized assessment audit item for ledger listing."""

    assessment_id: str
    created_at: str | None = None
    raw_probability: float
    calibrated_pd: float
    risk_category: str
    decision: str
    model_version: str
    policy_version: str
    bundle_id: str | None = None
    bundle_model_version: str | None = None
    ood_severity: str | None = Field(default=None, description="NORMAL, MODERATE or HIGH; null when the case was not checked")
    ambiguous: bool = Field(default=False, description="The PD range crossed a policy threshold when this case was assessed")
    review_final_decision: str | None = Field(default=None, description="Underwriter's final decision, when reviewed")
    review_outcome_type: str | None = Field(default=None, description="RESOLVED, CONFIRMED, LOW_SIDE_OVERRIDE or HIGH_SIDE_OVERRIDE")
    source: Literal["live", "tour"] = Field(default="live", description="'tour' marks a guided-tour demo case (listed only with include_demo)")


class AssessmentHistoryResponse(BaseModel):
    """Paginated list of historical credit assessments."""

    items: list[AssessmentHistoryItem]
    total_count: int
    limit: int
    offset: int


class PricingAssumptions(BaseModel):
    """Optional overrides of the served (illustrative) pricing assumptions; annual fractions."""

    model_config = ConfigDict(allow_inf_nan=False)

    lgd: float | None = Field(default=None, ge=0, le=1, description="Loss given default, share of the loan amount")
    funding_rate: float | None = Field(default=None, ge=0, le=1, description="Annual cost of funds")
    operating_rate: float | None = Field(default=None, ge=0, le=1, description="Annual operating cost")
    target_margin: float | None = Field(default=None, ge=0, le=1, description="Target annual return on average balance")
    max_apr: float | None = Field(default=None, gt=0, le=0.6, description="Highest rate the lender will charge")


class PricingPolicyResponse(BaseModel):
    lgd: float
    funding_rate: float
    operating_rate: float
    target_margin: float
    max_apr: float
    reference_apr: float
    tenures: list[int]
    min_amount_share: float
    max_amount_to_payment: float
    pricing_version: str


class RateQuote(BaseModel):
    amount: float
    months: int
    apr: float
    payment: float
    pd: float
    decision: str
    risk_category: str
    expected_profit: float
    expected_loss: float
    return_on_balance: float
    amount_to_payment: float
    within_training_range: bool


class PriceRequest(BaseModel):
    """Price an application at the requested terms, or at the given amount and term."""

    model_config = ConfigDict(allow_inf_nan=False)

    applicant: ApplicantRequest
    amount: float | None = Field(default=None, gt=0, le=MAX_AMT_CREDIT, description="Loan amount to price (default: the requested amount)")
    months: int | None = Field(default=None, ge=3, le=120, description="Term in months (default: inferred from the requested payment)")
    assumptions: PricingAssumptions | None = None


class PriceResponse(BaseModel):
    amount: float
    months: int
    break_even: RateQuote | None = None
    suggested: RateQuote | None = None
    break_even_within_max_apr: bool
    suggested_within_max_apr: bool
    pricing: PricingPolicyResponse
    notes: list[str]


class CounterofferSearchRequest(BaseModel):
    applicant: ApplicantRequest
    assumptions: PricingAssumptions | None = None


class OfferDataCheck(BaseModel):
    is_ood: bool
    severity: str


class CounterofferOption(RateQuote):
    amount_change: float
    amount_share: float
    ood: OfferDataCheck | None = None


class CounterofferRequestSummary(BaseModel):
    amount: float
    payment: float
    months_inferred: int
    pd: float
    decision: str
    risk_category: str
    thresholds: PolicyThresholds
    policy_version: str


class CounterofferSearchResponse(BaseModel):
    status: Literal["offers_found", "no_feasible_offer", "already_approved"]
    request: CounterofferRequestSummary
    offers: list[CounterofferOption]
    requested_pricing: PriceResponse | None = None
    pricing: PricingPolicyResponse
    policy: PolicyInfo
    disclaimer: str


class RiskMapCell(BaseModel):
    amount: float
    months: int
    payment: float | None = Field(default=None, description="Monthly payment; None only on the request cell when no annuity was given")
    pd: float
    decision: str
    within_training_range: bool
    is_request: bool = False


class RiskMapClosest(RiskMapCell):
    col: int
    row: int


class RiskMapRequestCell(BaseModel):
    amount: float
    payment: float | None = None
    months_inferred: int
    col: int
    row: int
    pd: float
    decision: str


class RiskMapResponse(BaseModel):
    status: Literal["approval_found", "no_approval_on_map", "already_approved"]
    amounts: list[float]
    amount_shares: list[float]
    months: list[int]
    apr: float
    cells: list[list[RiskMapCell]]
    counts: dict[str, int]
    request: RiskMapRequestCell
    closest_approval: RiskMapClosest | None = None
    policy: PolicyInfo
    disclaimer: str
    notes: list[str]


class CounterofferIssueRequest(BaseModel):
    """Issue one of the offered terms; the server re-prices it before recording."""

    model_config = ConfigDict(allow_inf_nan=False)

    amount: float = Field(..., gt=0, le=MAX_AMT_CREDIT)
    months: int = Field(..., ge=3, le=120)
    issued_by: str = Field(..., min_length=2, max_length=100, description="Who issued the offer (self-declared; the API has no authentication)")
    note: str = Field(default="", max_length=1000)

    @field_validator("note", "issued_by", mode="before")
    @classmethod
    def strip_text(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value


class ShadowScoreItem(BaseModel):
    """The challenger's score of this assessment (shadow mode; never used for the decision)."""

    assessment_id: str
    created_at: str | None = None
    bundle_id: str
    bundle_hash: str
    raw_probability: float
    calibrated_pd: float
    decision: str
    history_provided: bool
    latency_ms: float | None = None


class CounterofferRecord(BaseModel):
    offer_id: str
    assessment_id: str
    created_at: str | None = None
    issued_by: str
    note: str
    model_decision: str
    requested_amount: float
    offered_amount: float
    months: int
    apr: float
    monthly_payment: float
    offered_pd: float
    offered_decision: str
    expected_profit: float
    policy_version: str
    pricing_version: str
    pricing_assumptions: dict[str, Any]


class DecisionLetterRecord(BaseModel):
    """A letter drafted for the applicant: AI-worded (validated) or the template."""

    letter_id: str
    assessment_id: str
    created_at: str | None = None
    kind: Literal["decline", "counteroffer"]
    generated_by: Literal["ai", "template"]
    model: str | None = None
    prompt_version: str
    fallback_reason: str | None = None
    letter: dict[str, Any]


class LetterRequest(BaseModel):
    use_ai: bool = Field(default=True, description="Word the letter with the AI when available; false always uses the template")


class GuideMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=8000)


class GuideRequest(BaseModel):
    messages: list[GuideMessage] = Field(..., min_length=1, max_length=12, description="The conversation so far, ending with the visitor's question")


class GuideCitation(BaseModel):
    document: str
    path: str | None = None
    quote: str


class GuidePart(BaseModel):
    text: str
    citations: list[GuideCitation]


class GuideSource(BaseModel):
    document: str
    path: str | None = None


class GuideResponse(BaseModel):
    answer: str
    parts: list[GuidePart] = []
    sources: list[GuideSource] = []
    model: str
    prompt_version: str
    usage: dict[str, int] = {}
    saved: bool = Field(default=False, description="Answered from a stored answer to the same question (no AI call)")


class AssessmentDetailResponse(BaseModel):
    """Complete historical assessment audit record including input snapshot and reason codes."""

    id: int
    assessment_id: str
    created_at: str | None = None
    applicant_data: dict[str, Any]
    raw_probability: float
    calibrated_pd: float
    risk_category: str
    decision: str
    reason_codes: list[dict[str, Any]]
    model_version: str
    calibration_version: str
    feature_pipeline_version: str
    policy_version: str
    bundle_id: str | None = None
    bundle_hash: str | None = None
    bundle_model_version: str | None = None
    ood_assessment: OODAssessment | None = None
    uncertainty: UncertaintyAssessment | None = None
    principal_reasons: PrincipalReasons | None = None
    policy_rules: list[PolicyRule] = Field(default_factory=list)
    review: ReviewResponse | None = None
    counteroffer: CounterofferRecord | None = None
    shadow: ShadowScoreItem | None = None
    letter: DecisionLetterRecord | None = None
    source: Literal["live", "tour"] = "live"


class PolicyThresholds(BaseModel):
    approve_threshold: float
    review_threshold: float


class PolicyHardRules(BaseModel):
    min_annual_income: float
    max_credit_to_income: float
    max_annuity_to_income: float
    max_credit_amount: float


class PolicyResponse(BaseModel):
    """The decision policy in force: thresholds and hard rules (illustrative, not an industry standard)."""

    policy_version: str
    thresholds: PolicyThresholds
    hard_rules: PolicyHardRules
    disclaimer: str


class BatchAssessmentRequest(BaseModel):
    """Batch assessment request; the size cap is BATCH_MAX_APPLICANTS (default 25), read per request."""

    applicants: list[ApplicantRequest] = Field(..., min_length=1)

    @field_validator("applicants")
    @classmethod
    def _within_batch_cap(cls, value: list[ApplicantRequest]) -> list[ApplicantRequest]:
        cap = batch_max_applicants()
        if len(value) > cap:
            raise ValueError(f"A batch holds at most {cap} applicants.")
        return value


class BatchFailure(BaseModel):
    """One applicant a batch could not assess: its position in the request and a safe message."""

    index: int
    message: str


class BatchAssessmentResponse(BaseModel):
    """Summary and itemized results of batch assessment."""

    total_requested: int
    total_successful: int
    total_failed: int = 0
    failures: list[BatchFailure] = Field(default_factory=list)
    assessments: list[AssessmentResponse]
    summary: dict[str, Any]


# ==============================================================================
# Phase 6: What-If Loan Simulator & Counterfactual Explanation Schemas
# ==============================================================================

class SimulationModifications(BaseModel):
    """Actionable modifications for What-If scenario simulation."""

    model_config = ConfigDict(allow_inf_nan=False)

    AMT_CREDIT: float | None = Field(default=None, gt=0, le=MAX_AMT_CREDIT, description="Hypothetical loan credit amount")
    AMT_INCOME_TOTAL: float | None = Field(default=None, gt=0, le=MAX_AMT_INCOME_TOTAL, description="Hypothetical total annual income")
    AMT_ANNUITY: float | None = Field(default=None, ge=0, le=MAX_AMT_ANNUITY, description="Hypothetical loan annuity amount")
    DAYS_EMPLOYED: float | None = Field(default=None, ge=MIN_DAYS_EMPLOYED, description="Hypothetical days employed (negative or 365243 sentinel)")
    employment_years: float | None = Field(default=None, ge=0, le=MAX_EMPLOYMENT_YEARS, description="Hypothetical employment duration in years")
    AMT_GOODS_PRICE: float | None = Field(default=None, ge=0, le=MAX_AMT_GOODS_PRICE, description="Hypothetical goods price")


    @field_validator("DAYS_EMPLOYED")
    @classmethod
    def validate_days_employed(cls, value: float | None) -> float | None:
        if value is not None and value > 0 and value != 365243:
            raise ValueError("DAYS_EMPLOYED must be non-positive or use the 365243 sentinel")
        return value


class SimulationRequest(BaseModel):
    """Request payload for What-If loan risk simulation."""

    applicant: ApplicantRequest
    modifications: SimulationModifications


class SimulationChangeItem(BaseModel):
    """Individual parameter change in a simulation."""

    feature: str
    original_value: Any
    scenario_value: Any
    description: str | None = None


class SimulationSummary(BaseModel):
    """Summarized risk outcome for an applicant scenario."""

    pd: float
    raw_probability: float
    risk_category: str
    decision: str
    policy_rules: list[PolicyRule] = Field(default_factory=list)


class SimulationResponse(BaseModel):
    """Comparative evaluation of original vs scenario risk."""

    original: SimulationSummary
    scenario: SimulationSummary
    changes: list[SimulationChangeItem]
    threshold_crossed: bool
    decision_change: str
    policy: PolicyInfo
    disclaimer: str


class CounterfactualRequest(BaseModel):
    """Request payload for minimal-change counterfactual explanation search."""

    applicant: ApplicantRequest
    target_decision: str = Field(default="APPROVE", max_length=50, description="Target decision tier: 'APPROVE' or 'MANUAL_REVIEW'")


class CounterfactualChangeItem(BaseModel):
    """Individual actionable modification discovered by counterfactual search."""

    feature: str
    original_value: Any
    new_value: Any
    pct_change: float | None = None
    description: str


class CounterfactualResponse(BaseModel):
    """Counterfactual explanation with potential model-based scenario changes."""

    status: str = Field(..., description="'scenario_found', 'no_feasible_scenario', or 'already_in_target_tier'")
    current: SimulationSummary
    counterfactual: SimulationSummary | None = None
    changes: list[CounterfactualChangeItem]
    distance: float | None = None
    policy: PolicyInfo
    disclaimer: str



# Phase 9 MLOps Schemas
class PromoteCandidateRequest(BaseModel):
    bundle_id: str = Field(..., max_length=100)
    reason: str = Field(..., max_length=1000)
    actor: str = Field(default="system", max_length=100)


class RollbackCandidateRequest(BaseModel):
    target_bundle_id: str | None = Field(default=None, max_length=100)
    reason: str = Field(..., max_length=1000)
    actor: str = Field(default="system", max_length=100)


class LoanOutcomeCreateRequest(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    assessment_id: str = Field(..., max_length=100)
    maturity_months: int
    performance_status: str = Field(..., max_length=50)
    days_past_due: int = 0
    loss_given_default: float | None = None
    metadata_info: dict[str, Any] | None = None


class FillFormRequest(BaseModel):
    """A plain-text description of an applicant, to be read into the assessment form."""

    text: str = Field(..., min_length=10, max_length=1500)

    @field_validator("text", mode="before")
    @classmethod
    def strip_text(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value


class FillIgnored(BaseModel):
    topic: str
    reason: str
    evidence: str


class FillDropped(BaseModel):
    field: str
    reason: str


class FillFormResponse(BaseModel):
    """Values the text states and the server verified, plus what was left out and why."""

    fields: dict[str, Any]
    evidence: dict[str, str]
    missing_required: list[str]
    ignored: list[FillIgnored]
    dropped: list[FillDropped]
    notes: list[str]
    model: str
    prompt_version: str
