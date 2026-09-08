"""Pydantic schemas for the Credit Risk Decision Engine API."""

from __future__ import annotations

from typing import Any
from pydantic import BaseModel, Field, field_validator


class ApplicantRequest(BaseModel):
    """Raw application-level applicant features strictly matching Phase 1 features.py."""

    # Identifier
    SK_ID_CURR: int | None = Field(default=100000, description="Applicant unique identifier")

    # Financial Information
    AMT_INCOME_TOTAL: float = Field(..., gt=0, description="Total annual income in currency units")
    AMT_CREDIT: float = Field(..., gt=0, description="Credit amount of the loan")
    AMT_ANNUITY: float | None = Field(default=None, ge=0, description="Loan annuity amount")
    AMT_GOODS_PRICE: float | None = Field(default=None, ge=0, description="Price of goods for consumer loans")

    # Loan Application Specifics
    NAME_CONTRACT_TYPE: str = Field(..., description="Cash loans or Revolving loans")
    WEEKDAY_APPR_PROCESS_START: str = Field(default="MONDAY", description="Day of week loan application started")
    HOUR_APPR_PROCESS_START: int = Field(default=10, ge=0, le=23, description="Hour of day application started")

    # Employment & Personal Background
    DAYS_EMPLOYED: float = Field(..., description="Days employed before application (negative number or 365243 sentinel)")
    NAME_INCOME_TYPE: str = Field(..., description="Income type (e.g. Working, Commercial associate, Pensioner)")
    OCCUPATION_TYPE: str | None = Field(default=None, description="Occupation category")
    ORGANIZATION_TYPE: str = Field(default="Business Entity Type 3", description="Type of employer organization")
    CNT_CHILDREN: int = Field(default=0, ge=0, description="Number of children")
    CNT_FAM_MEMBERS: float | None = Field(default=1.0, ge=1.0, description="Total family member count")

    # Assets & Housing
    FLAG_OWN_CAR: str = Field(default="N", description="Owns a car ('Y' or 'N')")
    OWN_CAR_AGE: float | None = Field(default=None, ge=0, description="Age of applicant car in years")
    FLAG_OWN_REALTY: str = Field(default="Y", description="Owns real estate ('Y' or 'N')")
    NAME_HOUSING_TYPE: str = Field(default="House / apartment", description="Housing situation")
    NAME_TYPE_SUITE: str | None = Field(default="Unaccompanied", description="Who accompanied the applicant")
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

    @field_validator("FLAG_OWN_CAR", "FLAG_OWN_REALTY")
    @classmethod
    def validate_binary_flags(cls, value: str) -> str:
        upper = value.strip().upper()
        if upper not in {"Y", "N"}:
            raise ValueError("Flag must be 'Y' or 'N'")
        return upper

    def to_applicant_dict(self) -> dict[str, Any]:
        """Convert to dictionary with exact keys expected by assess_applicant()."""
        return self.model_dump()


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


class AssessmentResponse(BaseModel):
    """Structured decision engine output."""

    assessment_id: str | None = Field(default=None, description="Unique audit identifier for the assessment")
    model_version: str
    raw_probability: float
    pd: float
    risk_category: str
    decision: str
    reason_codes: list[ReasonCodeItem]
    policy: PolicyInfo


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


class AssessmentHistoryResponse(BaseModel):
    """Paginated list of historical credit assessments."""

    items: list[AssessmentHistoryItem]
    total_count: int
    limit: int
    offset: int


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


class BatchAssessmentRequest(BaseModel):
    """Batch assessment request containing up to 100 applicants."""

    applicants: list[ApplicantRequest] = Field(..., min_length=1, max_length=100)


class BatchAssessmentResponse(BaseModel):
    """Summary and itemized results of batch assessment."""

    total_requested: int
    total_successful: int
    total_failed: int = 0
    assessments: list[AssessmentResponse]
    summary: dict[str, Any]
