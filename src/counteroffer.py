"""Counteroffers: turn a declined or referred application into a safe, priced offer.

Only the loan terms a lender controls change: the amount (with the goods price capped at it)
and the term, with the monthly payment computed from amount, term and rate. The applicant's
income, employment, household and every other input stay exactly as submitted, unlike the
counterfactual search in src/counterfactual.py, which also explores income and employment.

Every candidate (amount share x term x rate) is scored in one batch through the unchanged
production pipeline, priced with src/pricing.py, and kept only if its terms are within what the
model has seen (amount / payment no longer than the held-out loans' 99th percentile) and, at
its suggested rate, the policy decision is APPROVE, the rate is within the pricing policy's
cap, and the expected profit is positive. Each offer also carries the advisory data check. Offers are model-based and illustrative; nothing is recorded here.
"""

from __future__ import annotations

import copy
import hashlib
import json
import threading
from collections import OrderedDict
from typing import Any

import pandas as pd

from src.counterfactual import NON_CAUSAL_DISCLAIMER, batch_predict_pd_and_decision
from src.decision import DecisionPolicy
from src.validation import DataValidationError
from src.predict import load_engine_artifacts
from src.pricing import (
    DEFAULT_PRICING_POLICY,
    PricingPolicy,
    _quote,
    _terms_row,
    apr_grid,
    implied_months,
    pick_rates,
    price_applicant,
    score_terms,
)

AMOUNT_SHARES = (1.0, 0.95, 0.9, 0.85, 0.8, 0.75, 0.7, 0.65, 0.6, 0.55, 0.5, 0.45, 0.4)


def _request_summary(applicant: dict[str, Any], policy: PricingPolicy, decision_policy: DecisionPolicy | None) -> dict[str, Any]:
    amount = float(applicant.get("AMT_CREDIT") or 0)
    if amount <= 0:
        raise DataValidationError("The application must have a loan amount (AMT_CREDIT) above zero.")
    payment = float(applicant.get("AMT_ANNUITY") or amount / 20.0)
    scored = batch_predict_pd_and_decision(pd.DataFrame([applicant]), policy=decision_policy)[0]
    return {
        "amount": round(amount, 2),
        "payment": round(payment, 2),
        "months_inferred": implied_months(amount, payment, policy.reference_apr, policy.tenures),
        "pd": scored["pd"],
        "decision": scored["decision"],
        "risk_category": scored["risk_category"],
        "thresholds": scored["thresholds"],
        "policy_version": scored["policy_version"],
    }


CACHE_SIZE = 64
_cache: OrderedDict[str, dict[str, Any]] = OrderedDict()
_cache_lock = threading.Lock()


def clear_cache() -> None:
    with _cache_lock:
        _cache.clear()


def _cache_key(applicant: dict[str, Any], policy: PricingPolicy, decision_policy: DecisionPolicy | None, limit: int) -> str:
    """Hash of everything the result depends on: the applicant, both policies, the limit and the serving model."""
    artifacts = load_engine_artifacts()
    payload = json.dumps(
        [applicant, policy.to_dict(), repr(decision_policy), limit, artifacts.bundle_hash or id(artifacts)],
        sort_keys=True,
        default=str,
    )
    return hashlib.sha256(payload.encode()).hexdigest()


def find_counteroffers(
    applicant: dict[str, Any],
    *,
    policy: PricingPolicy = DEFAULT_PRICING_POLICY,
    decision_policy: DecisionPolicy | None = None,
    limit: int = 3,
) -> dict[str, Any]:
    """Up to `limit` priced offers, each at a different amount, closest to the request first.

    Results are held in a small LRU cache (CACHE_SIZE entries) keyed on a hash of the applicant,
    policies, limit and serving bundle; repeated requests skip the grid search. Callers get a copy.
    """
    key = _cache_key(applicant, policy, decision_policy, limit)
    with _cache_lock:
        if key in _cache:
            _cache.move_to_end(key)
            return copy.deepcopy(_cache[key])
    result = _search(applicant, policy=policy, decision_policy=decision_policy, limit=limit)
    with _cache_lock:
        _cache[key] = copy.deepcopy(result)
        while len(_cache) > CACHE_SIZE:
            _cache.popitem(last=False)
    return result


def _search(
    applicant: dict[str, Any],
    *,
    policy: PricingPolicy,
    decision_policy: DecisionPolicy | None,
    limit: int,
) -> dict[str, Any]:
    request = _request_summary(applicant, policy, decision_policy)
    base = {
        "request": request,
        "pricing": policy.to_dict(),
        "policy": {"policy_version": request["policy_version"], "thresholds": request["thresholds"]},
        "disclaimer": NON_CAUSAL_DISCLAIMER,
    }

    if request["decision"] == "APPROVE":
        pricing = price_applicant(applicant, months=request["months_inferred"], policy=policy, decision_policy=decision_policy)
        return {**base, "status": "already_approved", "offers": [], "requested_pricing": pricing}

    grid = [float(r) for r in apr_grid(policy.max_apr)]
    shares = [s for s in AMOUNT_SHARES if s >= policy.min_amount_share - 1e-9]
    combos = [(round(request["amount"] * s, 2), int(n)) for s in shares for n in policy.tenures]
    terms = [(a, n, r) for a, n in combos for r in grid]
    scored = score_terms(applicant, terms, decision_policy=decision_policy)

    by_amount: dict[float, dict[str, Any]] = {}
    per_combo = len(grid)
    for i, (amount, months) in enumerate(combos):
        quotes = [_quote(amount, months, r, s, policy) for r, s in zip(grid, scored[i * per_combo:(i + 1) * per_combo])]
        _, suggested = pick_rates(quotes, policy)
        if suggested is None or suggested["decision"] != "APPROVE" or suggested["expected_profit"] <= 0:
            continue
        # The rate comes from the economics; the term must then be one the model has seen (a
        # too-long-looking loan would be an extrapolation), so such terms are dropped, not repriced.
        if not suggested["within_training_range"]:
            continue
        best = by_amount.get(amount)
        # Per amount keep the most profitable term (shorter term on a tie).
        if best is None or (suggested["expected_profit"], -months) > (best["expected_profit"], -best["months"]):
            by_amount[amount] = suggested

    ranked = sorted(by_amount.values(), key=lambda q: (-q["amount"], -q["expected_profit"], q["months"]))
    detector = load_engine_artifacts().ood_detector
    offers = []
    for offer in ranked:
        # The advisory data check on the offered terms, as on every recorded assessment. A HIGH
        # result is a hard policy rule, so such terms are not offered as approvable.
        if detector is not None:
            check = detector.assess_applicant(_terms_row(applicant, offer["amount"], offer["payment"]))
            if check["severity"] == "HIGH":
                continue
            offer["ood"] = {"is_ood": check["is_ood"], "severity": check["severity"]}
        offer["amount_change"] = round(offer["amount"] - request["amount"], 2)
        offer["amount_share"] = round(offer["amount"] / request["amount"], 4)
        offers.append(offer)
        if len(offers) == limit:
            break

    return {**base, "status": "offers_found" if offers else "no_feasible_offer", "offers": offers, "requested_pricing": None}
