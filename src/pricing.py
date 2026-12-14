"""Illustrative risk-based pricing on top of the calibrated PD.

The model and calibrator are unchanged: pricing only re-scores the applicant through the
production pipeline at the monthly payment each interest rate implies (a higher rate means a
higher payment, which the model sees through AMT_ANNUITY), then applies transparent loan
economics to the calibrated PD.

Loan economics (illustrative, per loan of amount A over n months at annual rate r):
- payment            pmt = A * m / (1 - (1 + m) ** -n), with m = r / 12
- interest if repaid       n * pmt - A
- carrying cost            (funding + operating) * average balance-years, where
                           average balance-years = A * (n + 1) / 24 for an amortising loan
- expected profit          (1 - PD) * interest - PD * LGD * A - carrying cost
- return                   expected profit / average balance-years (an annual rate)

The break-even rate is the lowest rate whose expected profit is at least zero; the suggested
rate is the lowest whose return reaches the target margin. All assumptions are illustrative
project settings, not an approved pricing policy, and amounts carry no currency.

NOTE: AMT_ANNUITY is treated as the monthly payment (credit / annuity is about 20 at the
benchmark median), and the dataset's TARGET marks payment difficulties rather than a final
loss, so profit figures are model-based estimates, not forecasts.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from src.counterfactual import batch_predict_pd_and_decision
from src.decision import DecisionPolicy
from src.validation import DataValidationError

DEFAULT_PRICING_VERSION = "illustrative_pricing_v1"
APR_STEP = 0.005
APR_CEILING = 0.60


@dataclass(frozen=True)
class PricingPolicy:
    """Versioned, illustrative loan-economics assumptions (annual rates, as fractions)."""

    lgd: float = 0.60
    funding_rate: float = 0.09
    operating_rate: float = 0.03
    target_margin: float = 0.04
    max_apr: float = 0.36
    reference_apr: float = 0.18
    tenures: tuple[int, ...] = field(default=(12, 18, 24, 36, 48, 60))
    min_amount_share: float = 0.40
    # Loan amount / monthly payment of an offer may not exceed what the model has seen: 37.8 is
    # the 99th percentile among the 46,127 held-out applications (a longer-looking term than
    # that would be an extrapolation of the model, not an estimate).
    max_amount_to_payment: float = 37.8
    pricing_version: str = DEFAULT_PRICING_VERSION

    def __post_init__(self) -> None:
        for name in ("lgd", "funding_rate", "operating_rate", "target_margin", "reference_apr", "min_amount_share"):
            value = getattr(self, name)
            if not 0.0 <= value <= 1.0:
                raise DataValidationError(f"{name} must be between 0 and 1, got {value}")
        if not 0.0 < self.max_apr <= APR_CEILING:
            raise DataValidationError(f"max_apr must be above 0 and at most {APR_CEILING}, got {self.max_apr}")
        if not self.tenures or any(int(t) != t or not 3 <= t <= 120 for t in self.tenures):
            raise DataValidationError("tenures must be whole months between 3 and 120")
        if not self.max_amount_to_payment > 0:
            raise DataValidationError("max_amount_to_payment must be above 0")

    def to_dict(self) -> dict[str, Any]:
        out = asdict(self)
        out["tenures"] = list(self.tenures)
        return out

    def with_overrides(self, overrides: dict[str, Any] | None) -> PricingPolicy:
        """A copy with the given assumptions replaced (None values ignored)."""
        values = self.to_dict()
        for key, value in (overrides or {}).items():
            if value is None:
                continue
            if key not in values or key == "pricing_version":
                raise DataValidationError(f"Unknown pricing assumption '{key}'.")
            values[key] = value
        values["tenures"] = tuple(int(t) for t in values["tenures"])
        changed = any(values[k] != v for k, v in self.to_dict().items() if k != "tenures") or values["tenures"] != self.tenures
        if changed:
            values["pricing_version"] = f"{self.pricing_version}+custom"
        return PricingPolicy(**values)


DEFAULT_PRICING_POLICY = PricingPolicy()


def monthly_payment(amount: float, apr: float, months: int) -> float:
    """Level monthly payment that repays `amount` over `months` at annual rate `apr`."""
    if months <= 0:
        raise DataValidationError("months must be positive")
    m = apr / 12.0
    if m == 0:
        return amount / months
    return amount * m / (1.0 - (1.0 + m) ** -months)


def balance_years(amount: float, months: int) -> float:
    """Average outstanding balance times life in years for an amortising loan."""
    return amount * (months + 1) / 24.0


def loan_economics(amount: float, months: int, apr: float, pd_value: float, policy: PricingPolicy) -> dict[str, float]:
    """Illustrative expected profit and return for one loan at a given rate and PD."""
    payment = monthly_payment(amount, apr, months)
    interest = months * payment - amount
    exposure = balance_years(amount, months)
    carrying = (policy.funding_rate + policy.operating_rate) * exposure
    expected_loss = pd_value * policy.lgd * amount
    profit = (1.0 - pd_value) * interest - expected_loss - carrying
    return {
        "payment": payment,
        "interest_if_repaid": interest,
        "expected_loss": expected_loss,
        "carrying_cost": carrying,
        "expected_profit": profit,
        "return_on_balance": profit / exposure if exposure else 0.0,
    }


def implied_months(amount: float, payment: float, apr: float, tenures: tuple[int, ...]) -> int:
    """The term a payment implies at `apr`, rounded to the nearest offered tenure.

    Applications record an amount and a payment but no term; this infers one at a stated
    reference rate so offers can be compared with the request.
    """
    m = apr / 12.0
    if payment <= 0:
        return max(tenures)
    if m == 0:
        months = amount / payment
    elif payment <= amount * m:
        months = float("inf")
    else:
        months = -math.log(1.0 - amount * m / payment) / math.log(1.0 + m)
    if math.isinf(months):
        return max(tenures)
    return min(tenures, key=lambda t: (abs(t - months), t))


def apr_grid(max_apr: float = APR_CEILING) -> np.ndarray:
    return np.round(np.arange(0.0, max_apr + 1e-9, APR_STEP), 4)


def _terms_row(applicant: dict[str, Any], amount: float, payment: float) -> dict[str, Any]:
    """The applicant with only the loan terms changed (amount, goods price cap, payment)."""
    row = dict(applicant)  # a flat dict of scalars: a shallow copy is a full copy
    goods = applicant.get("AMT_GOODS_PRICE")
    row["AMT_CREDIT"] = round(float(amount), 2)
    row["AMT_ANNUITY"] = round(float(payment), 2)
    row["AMT_GOODS_PRICE"] = round(min(float(goods), float(amount)), 2) if goods not in (None, "") else row["AMT_CREDIT"]
    return row


def score_terms(
    applicant: dict[str, Any],
    terms: list[tuple[float, int, float]],
    *,
    decision_policy: DecisionPolicy | None = None,
) -> list[dict[str, Any]]:
    """Score (amount, months, apr) terms in one batch through the production pipeline.

    Terms that produce the same (amount, payment) row after rounding are scored once.
    """
    rows = [_terms_row(applicant, a, monthly_payment(a, r, n)) for a, n, r in terms]
    index_of: dict[tuple[float, float], int] = {}
    unique_rows: list[dict[str, Any]] = []
    positions: list[int] = []
    for row in rows:
        key = (row["AMT_CREDIT"], row["AMT_ANNUITY"])
        if key not in index_of:
            index_of[key] = len(unique_rows)
            unique_rows.append(row)
        positions.append(index_of[key])
    scored = batch_predict_pd_and_decision(pd.DataFrame(unique_rows), policy=decision_policy)
    return [scored[i] for i in positions]


def _quote(amount: float, months: int, apr: float, scored: dict[str, Any], policy: PricingPolicy) -> dict[str, Any]:
    econ = loan_economics(amount, months, apr, scored["pd"], policy)
    ratio = amount / econ["payment"] if econ["payment"] else float("inf")
    return {
        "amount": round(amount, 2),
        "months": months,
        "apr": round(apr, 4),
        "payment": round(econ["payment"], 2),
        "pd": scored["pd"],
        "decision": scored["decision"],
        "risk_category": scored["risk_category"],
        "expected_profit": round(econ["expected_profit"], 2),
        "expected_loss": round(econ["expected_loss"], 2),
        "return_on_balance": round(econ["return_on_balance"], 4),
        "amount_to_payment": round(ratio, 2),
        "within_training_range": ratio <= policy.max_amount_to_payment,
    }


def pick_rates(quotes: list[dict[str, Any]], policy: PricingPolicy) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Break-even and suggested quotes: the lowest rates meeting zero profit / the target margin."""
    break_even = next((q for q in quotes if q["expected_profit"] >= 0), None)
    suggested = next((q for q in quotes if q["return_on_balance"] >= policy.target_margin), None)
    return break_even, suggested


def price_applicant(
    applicant: dict[str, Any],
    *,
    amount: float | None = None,
    months: int | None = None,
    policy: PricingPolicy = DEFAULT_PRICING_POLICY,
    decision_policy: DecisionPolicy | None = None,
) -> dict[str, Any]:
    """Break-even and suggested rate for one applicant at the given (or requested) terms.

    Each rate on the grid is scored at the payment it implies, so the PD behind every quote
    matches its price. Nothing is recorded.
    """
    requested_amount = float(applicant.get("AMT_CREDIT") or 0)
    amount = float(amount) if amount is not None else requested_amount
    if amount <= 0:
        raise DataValidationError("Loan amount must be greater than zero.")
    requested_payment = float(applicant.get("AMT_ANNUITY") or requested_amount / 20.0)
    months = int(months) if months is not None else implied_months(requested_amount, requested_payment, policy.reference_apr, policy.tenures)
    if not 3 <= months <= 120:
        raise DataValidationError("Loan term must be between 3 and 120 months.")

    grid = apr_grid()
    scored = score_terms(applicant, [(amount, months, float(r)) for r in grid], decision_policy=decision_policy)
    quotes = [_quote(amount, months, float(r), s, policy) for r, s in zip(grid, scored)]
    break_even, suggested = pick_rates(quotes, policy)
    within = lambda q: q is not None and q["apr"] <= policy.max_apr  # noqa: E731
    return {
        "amount": round(amount, 2),
        "months": months,
        "break_even": break_even,
        "suggested": suggested,
        "break_even_within_max_apr": within(break_even),
        "suggested_within_max_apr": within(suggested),
        "pricing": policy.to_dict(),
        "notes": [
            "Illustrative pricing assumptions, not an approved pricing policy.",
            "Each rate is scored at the monthly payment it implies; the model itself is unchanged.",
        ],
    }
