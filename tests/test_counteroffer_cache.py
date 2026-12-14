"""Counteroffer speed-ups (deduped single-batch scoring, LRU cache) never change the offers found."""

import json
from pathlib import Path

import pandas as pd
import pytest

import src.counteroffer as counteroffer
import src.pricing as pricing
from src.counterfactual import batch_predict_pd_and_decision
from src.counteroffer import AMOUNT_SHARES, find_counteroffers
from src.pricing import DEFAULT_PRICING_POLICY, _terms_row, apr_grid, monthly_payment, score_terms

PRESETS = json.loads(Path("backend/presets.json").read_text())
HIGH = PRESETS["high_risk"]


@pytest.fixture(autouse=True)
def _empty_cache():
    counteroffer.clear_cache()
    yield
    counteroffer.clear_cache()


def _grid(applicant):
    policy = DEFAULT_PRICING_POLICY
    amount = float(applicant["AMT_CREDIT"])
    return [
        (round(amount * s, 2), int(n), float(r))
        for s in AMOUNT_SHARES if s >= policy.min_amount_share - 1e-9
        for n in policy.tenures
        for r in apr_grid(policy.max_apr)
    ]


def test_deduped_batch_scoring_equals_scoring_every_row_directly():
    terms = _grid(HIGH)
    direct = batch_predict_pd_and_decision(
        pd.DataFrame([_terms_row(HIGH, a, monthly_payment(a, r, n)) for a, n, r in terms])
    )
    assert score_terms(HIGH, terms) == direct


def test_duplicate_terms_are_scored_once(monkeypatch):
    rows_scored = []
    real = pricing.batch_predict_pd_and_decision

    def spy(frame, **kwargs):
        rows_scored.append(len(frame))
        return real(frame, **kwargs)

    monkeypatch.setattr(pricing, "batch_predict_pd_and_decision", spy)
    terms = _grid(HIGH)
    doubled = score_terms(HIGH, terms + terms)
    assert doubled == score_terms(HIGH, terms) * 2
    assert rows_scored[0] == rows_scored[1] <= len(terms)


def test_cached_result_is_identical_to_a_fresh_search_and_skips_the_grid(monkeypatch):
    fresh = counteroffer._search(HIGH, policy=DEFAULT_PRICING_POLICY, decision_policy=None, limit=3)
    first = find_counteroffers(HIGH)
    assert first == fresh and first["status"] == "offers_found" and first["offers"]

    monkeypatch.setattr(counteroffer, "score_terms", lambda *a, **k: pytest.fail("the cache should have answered"))
    assert find_counteroffers(HIGH) == fresh


def test_callers_cannot_poison_the_cache():
    first = find_counteroffers(HIGH)
    first["offers"].clear()
    assert find_counteroffers(HIGH)["offers"]


def test_cache_key_covers_applicant_limit_and_policy():
    other = {**HIGH, "AMT_INCOME_TOTAL": HIGH["AMT_INCOME_TOTAL"] * 1.5}
    policy = DEFAULT_PRICING_POLICY
    keys = {
        counteroffer._cache_key(HIGH, policy, None, 3),
        counteroffer._cache_key(other, policy, None, 3),
        counteroffer._cache_key(HIGH, policy, None, 1),
        counteroffer._cache_key(HIGH, type(policy)(**{**policy.to_dict(), "tenures": (12, 24)}), None, 3),
    }
    assert len(keys) == 4


def test_cache_is_bounded_and_evicts_least_recently_used(monkeypatch):
    monkeypatch.setattr(counteroffer, "CACHE_SIZE", 2)
    a, b, c = HIGH, {**HIGH, "AMT_CREDIT": HIGH["AMT_CREDIT"] * 0.9}, {**HIGH, "AMT_CREDIT": HIGH["AMT_CREDIT"] * 0.8}
    find_counteroffers(a)
    find_counteroffers(b)
    find_counteroffers(a)  # a is now the most recent
    find_counteroffers(c)  # evicts b
    assert len(counteroffer._cache) == 2
    assert counteroffer._cache_key(b, DEFAULT_PRICING_POLICY, None, 3) not in counteroffer._cache
    assert counteroffer._cache_key(a, DEFAULT_PRICING_POLICY, None, 3) in counteroffer._cache
