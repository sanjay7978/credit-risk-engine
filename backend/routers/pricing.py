"""Pricing policy, price quotes, counteroffer search and the risk map."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, status

from backend.deps import input_error
from backend.ratelimit import rate_limit
from backend.schemas import (
    CounterofferSearchRequest,
    CounterofferSearchResponse,
    PriceRequest,
    PriceResponse,
    PricingPolicyResponse,
    RiskMapResponse,
)
from src.counteroffer import find_counteroffers
from src.pricing import DEFAULT_PRICING_POLICY, PricingPolicy, price_applicant
from src.risk_map import build_risk_map
from src.validation import DataValidationError

router = APIRouter()


def _pricing_policy(assumptions: Any) -> PricingPolicy:
    """The served pricing assumptions, with any per-request overrides applied."""
    overrides = assumptions.model_dump(exclude_none=True) if assumptions is not None else None
    return DEFAULT_PRICING_POLICY.with_overrides(overrides)


@router.get("/pricing/policy", response_model=PricingPolicyResponse, summary="The served (illustrative) pricing assumptions")
def pricing_policy() -> dict[str, Any]:
    return DEFAULT_PRICING_POLICY.to_dict()


@router.post(
    "/assess/price",
    dependencies=[Depends(rate_limit("light"))],
    response_model=PriceResponse,
    status_code=status.HTTP_200_OK,
    summary="Break-even and suggested interest rate for an application (not recorded)",
)
def price(request: PriceRequest) -> dict[str, Any]:
    """Price the application at its requested terms, or at the given amount and term.

    Each rate is scored at the monthly payment it implies, through the unchanged pipeline.
    Illustrative pricing assumptions; nothing is written to the audit ledger.
    """
    try:
        policy = _pricing_policy(request.assumptions)
        return price_applicant(request.applicant.to_applicant_dict(), amount=request.amount, months=request.months, policy=policy)
    except (DataValidationError, ValueError) as exc:
        raise input_error("Pricing validation failed", exc) from exc


@router.post(
    "/assess/counteroffers",
    dependencies=[Depends(rate_limit("heavy"))],
    response_model=CounterofferSearchResponse,
    status_code=status.HTTP_200_OK,
    summary="Priced counteroffers that change only the loan amount and term (not recorded)",
)
def counteroffers(request: CounterofferSearchRequest) -> dict[str, Any]:
    """Search smaller amounts and other terms for offers the policy would approve.

    Only the loan terms change; income, employment and every other input stay as submitted.
    Model-based and illustrative; nothing is written to the audit ledger.
    """
    try:
        policy = _pricing_policy(request.assumptions)
        return find_counteroffers(request.applicant.to_applicant_dict(), policy=policy)
    except (DataValidationError, ValueError) as exc:
        raise input_error("Counteroffer validation failed", exc) from exc


@router.post(
    "/assess/risk-map",
    dependencies=[Depends(rate_limit("heavy"))],
    response_model=RiskMapResponse,
    status_code=status.HTTP_200_OK,
    summary="The decision across a grid of loan amounts and terms (not recorded)",
)
def risk_map(request: CounterofferSearchRequest) -> dict[str, Any]:
    """Score the applicant at 23 amounts x 12 terms and find the closest approvable terms.

    Only the loan terms change, at the pricing policy's reference rate. Model-based and
    illustrative; nothing is written to the audit ledger.
    """
    try:
        policy = _pricing_policy(request.assumptions)
        return build_risk_map(request.applicant.to_applicant_dict(), policy=policy)
    except (DataValidationError, ValueError) as exc:
        raise input_error("Risk map validation failed", exc) from exc
