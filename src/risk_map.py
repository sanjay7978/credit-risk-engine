"""Risk map: the policy decision across a grid of loan amounts and terms for one applicant.

Like counteroffers, only the loan terms a lender controls change: the amount (with the goods
price capped at it) and the term, with the monthly payment computed at the pricing policy's
reference rate. Income, employment, household and every other input stay as submitted.

Every cell is scored in one batch through the unchanged production pipeline. A cell is marked
outside the training range when its amount / payment is longer than the held-out loans' 99th
percentile, the same check counteroffers use. The closest approvable cell is the nearest cell
(in grid steps) that the policy approves and that is within the training range.

Model-based and illustrative: nearby cells are not causal estimates. Nothing is recorded.
"""

from __future__ import annotations

import math
from typing import Any

import pandas as pd

from src.counterfactual import NON_CAUSAL_DISCLAIMER, batch_predict_pd_and_decision
from src.decision import DecisionPolicy
from src.validation import DataValidationError
from src.pricing import DEFAULT_PRICING_POLICY, PricingPolicy, implied_months, monthly_payment, score_terms

# Amount as a share of the requested amount: 40% to 150% in 5% steps (23 columns, 100% included).
AMOUNT_SHARES = tuple(round(0.40 + 0.05 * i, 2) for i in range(23))
# Term in months: 6 to 72 in 6-month steps (12 rows).
TERMS = tuple(range(6, 73, 6))


def _closest_approval(cells: list[list[dict[str, Any]]], col: int, row: int) -> dict[str, Any] | None:
    """The approvable, in-range cell nearest the request (ties: larger amount, then shorter term)."""
    best: tuple[float, float, int] | None = None
    found: dict[str, Any] | None = None
    for r, cells_row in enumerate(cells):
        for c, cell in enumerate(cells_row):
            if cell["decision"] != "APPROVE" or not cell["within_training_range"]:
                continue
            key = (math.hypot(c - col, r - row), -cell["amount"], cell["months"])
            if best is None or key < best:
                best, found = key, {**cell, "col": c, "row": r}
    return found


def build_risk_map(
    applicant: dict[str, Any],
    *,
    policy: PricingPolicy = DEFAULT_PRICING_POLICY,
    decision_policy: DecisionPolicy | None = None,
) -> dict[str, Any]:
    """Score the amount x term grid for one applicant and find the closest approvable terms."""
    amount = float(applicant.get("AMT_CREDIT") or 0)
    if amount <= 0:
        raise DataValidationError("The application must have a loan amount (AMT_CREDIT) above zero.")
    submitted_payment = applicant.get("AMT_ANNUITY")
    has_payment = submitted_payment not in (None, "") and float(submitted_payment) > 0
    # Only to place the request on the term axis when no payment was given (as pricing does).
    payment = float(submitted_payment) if has_payment else amount / 20.0
    apr = policy.reference_apr

    amounts = [round(amount * s, 2) for s in AMOUNT_SHARES]
    terms = [(a, n, apr) for n in TERMS for a in amounts]
    # Scored exactly as counteroffers score loan terms (src/pricing.py score_terms).
    scored = score_terms(applicant, terms, decision_policy=decision_policy)
    actual = batch_predict_pd_and_decision(pd.DataFrame([applicant]), policy=decision_policy)[0]

    cells: list[list[dict[str, Any]]] = []
    for r, months in enumerate(TERMS):
        cells_row = []
        for c, cell_amount in enumerate(amounts):
            cell_payment = monthly_payment(cell_amount, apr, months)
            s = scored[r * len(amounts) + c]
            ratio = cell_amount / cell_payment
            cells_row.append({
                "amount": cell_amount,
                "months": months,
                "payment": round(cell_payment, 2),
                "pd": s["pd"],
                "decision": s["decision"],
                "within_training_range": ratio <= policy.max_amount_to_payment,
                "is_request": False,
            })
        cells.append(cells_row)

    request_months = implied_months(amount, payment, apr, TERMS)
    col, row = AMOUNT_SHARES.index(1.0), TERMS.index(request_months)
    # The request's own cell shows the application as submitted (its real payment, or none if
    # none was given), so the map never contradicts the case's decision.
    cells[row][col].update({
        "payment": round(payment, 2) if has_payment else None,
        "pd": actual["pd"],
        "decision": actual["decision"],
        "within_training_range": amount / payment <= policy.max_amount_to_payment if has_payment else True,
        "is_request": True,
    })
    closest = None if actual["decision"] == "APPROVE" else _closest_approval(cells, col, row)

    counts = {d: sum(cell["decision"] == d for r_ in cells for cell in r_) for d in ("APPROVE", "MANUAL_REVIEW", "REJECT")}
    return {
        "status": "already_approved" if actual["decision"] == "APPROVE" else ("approval_found" if closest else "no_approval_on_map"),
        "amounts": amounts,
        "amount_shares": list(AMOUNT_SHARES),
        "months": list(TERMS),
        "apr": apr,
        "cells": cells,
        "counts": counts,
        "request": {
            "amount": round(amount, 2),
            "payment": round(payment, 2) if has_payment else None,
            "months_inferred": request_months,
            "col": col,
            "row": row,
            "pd": actual["pd"],
            "decision": actual["decision"],
        },
        "closest_approval": closest,
        "policy": {"policy_version": actual["policy_version"], "thresholds": actual["thresholds"]},
        "disclaimer": NON_CAUSAL_DISCLAIMER,
        "notes": [
            f"Each cell's payment is computed at the {apr:.0%} reference rate; only amount and term change. The outlined cell is the application as submitted.",
            "Hatched cells are longer-looking loans than the model saw in training, so their scores are extrapolations.",
        ],
    }
