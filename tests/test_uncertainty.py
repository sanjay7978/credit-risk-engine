"""The advisory PD range and band-ambiguity flag: the maths, the binding to a bundle, and that it never decides."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src import uncertainty
from src.decision import DecisionPolicy
from src.predict import assess_applicant, load_engine_artifacts
from src.uncertainty import (
    METHOD_VERSION,
    PROFILE_RELATIVE_PATH,
    ProfileUnavailable,
    VennAbersProfile,
    exact_venn_abers,
    load_profile,
    sensitivity_scenarios,
    thresholds_crossed,
)

PRESETS = json.loads(Path("backend/presets.json").read_text())


@pytest.fixture(scope="module")
def calibration_sample():
    """Scores from a well-calibrated model: the outcome is a Bernoulli draw at the score itself."""
    rng = np.random.default_rng(7)
    scores = rng.beta(1.2, 6.0, size=6000)
    return scores, (rng.random(6000) < scores).astype(float)


@pytest.fixture(scope="module")
def synthetic_profile(calibration_sample):
    scores, labels = calibration_sample
    return VennAbersProfile.fit(scores, labels, bundle_id="synthetic", bundle_hash="h" * 64, grid_size=300)


def near_threshold(multiplier=1.22):
    """A medium-risk preset with its loan scaled so that +/-1% on an amount can move the band."""
    a = PRESETS["medium_risk"]
    return {**a, "AMT_CREDIT": round(a["AMT_CREDIT"] * multiplier, 2)}


# --- Venn-Abers --------------------------------------------------------------------------------


def test_the_bounds_are_ordered_probabilities_that_rise_with_the_score(calibration_sample):
    scores, labels = calibration_sample
    grid = np.linspace(0.0, 1.0, 25)
    pairs = [exact_venn_abers(scores, labels, s) for s in grid]
    assert all(0.0 <= lo <= hi <= 1.0 for lo, hi in pairs)
    lows, highs = zip(*pairs)
    assert list(lows) == sorted(lows) and list(highs) == sorted(highs)


def test_on_a_calibrated_sample_the_estimate_tracks_the_score(synthetic_profile):
    for score in (0.05, 0.1, 0.2, 0.35):
        lo, hi = (float(v[0]) for v in synthetic_profile.bounds([score]))
        estimate = hi / (1 - lo + hi)
        assert abs(estimate - score) < 0.04
        assert hi - lo < 0.05


def test_the_lookup_matches_the_reference_method(calibration_sample, synthetic_profile):
    scores, labels = calibration_sample
    probe = np.random.default_rng(1).choice(scores, 120, replace=False)
    errors = [max(abs(a - b) for a, b in zip(exact_venn_abers(scores, labels, float(s)), (float(synthetic_profile.bounds([s])[0][0]), float(synthetic_profile.bounds([s])[1][0])))) for s in probe]
    assert np.median(errors) < 1e-3 and np.percentile(errors, 95) < 0.01


def test_scores_outside_zero_to_one_are_clipped_and_profiles_roundtrip(synthetic_profile):
    lo, hi = synthetic_profile.bounds([-0.5, 0.0, 1.0, 1.7])
    assert lo[0] == lo[1] and hi[2] == hi[3]
    again = VennAbersProfile.from_json(synthetic_profile.to_json())
    assert again.meta == synthetic_profile.meta
    assert np.allclose(again.bounds([0.07, 0.3])[0], synthetic_profile.bounds([0.07, 0.3])[0], atol=1e-6)


def test_a_profile_needs_enough_calibration_rows():
    with pytest.raises(ValueError, match="1,000"):
        VennAbersProfile.fit(np.linspace(0, 1, 200), np.zeros(200), bundle_id="b", bundle_hash="h")


# --- binding a profile to a bundle ----------------------------------------------------------------------


def write_profile(tmp_path, profile):
    path = tmp_path / PROFILE_RELATIVE_PATH
    path.parent.mkdir(parents=True)
    path.write_text(profile.to_json())


def test_a_profile_is_used_only_for_the_bundle_it_was_fitted_against(tmp_path, synthetic_profile):
    write_profile(tmp_path, synthetic_profile)
    assert load_profile(tmp_path, "h" * 64).meta["bundle_id"] == "synthetic"
    with pytest.raises(ProfileUnavailable, match="different model bundle"):
        load_profile(tmp_path, "x" * 64)
    with pytest.raises(ProfileUnavailable, match="no bundle hash"):
        load_profile(tmp_path, None)


def test_a_missing_or_outdated_profile_is_unavailable_not_an_error(tmp_path, synthetic_profile):
    with pytest.raises(ProfileUnavailable, match="no uncertainty profile"):
        load_profile(tmp_path, "h" * 64)
    old = VennAbersProfile(synthetic_profile.grid, synthetic_profile.p0, synthetic_profile.p1, {**synthetic_profile.meta, "method_version": "uncertainty_v0"})
    write_profile(tmp_path, old)
    with pytest.raises(ProfileUnavailable, match="uncertainty_v0"):
        load_profile(tmp_path, "h" * 64)


def test_the_committed_profile_is_bound_to_the_serving_champion():
    artifacts = load_engine_artifacts()
    profile = load_profile("models", artifacts.bundle_hash)
    assert profile.meta["method_version"] == METHOD_VERSION and profile.meta["bundle_id"] == artifacts.bundle_id
    assert profile.meta["calibration_rows"] >= 40_000
    assert "scores" not in profile.meta and "labels" not in profile.meta, "no applicant-level data is committed"


# --- crossing a threshold ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("low", "high", "expected"),
    [
        (0.09, 0.11, [0.10]),
        (0.10, 0.12, []),  # a PD of exactly 0.10 is already in the upper band
        (0.08, 0.0999, []),
        (0.0999, 0.10, [0.10]),
        (0.10, 0.10, []),
        (0.09, 0.21, [0.10, 0.20]),
        (0.12, 0.18, []),
    ],
)
def test_a_threshold_is_crossed_when_low_is_below_it_and_high_reaches_it(low, high, expected):
    assert thresholds_crossed(low, high, [0.10, 0.20]) == expected


# --- input sensitivity -------------------------------------------------------------------------------------


def test_scenarios_move_one_amount_at_a_time_and_skip_missing_inputs():
    frame = pd.DataFrame([{**PRESETS["medium_risk"], "AMT_GOODS_PRICE": None, "AMT_ANNUITY": 0}])
    scenarios, labels = sensitivity_scenarios(frame)
    assert labels == [("AMT_INCOME_TOTAL", -0.01), ("AMT_INCOME_TOTAL", 0.01), ("AMT_CREDIT", -0.01), ("AMT_CREDIT", 0.01)]
    income = PRESETS["medium_risk"]["AMT_INCOME_TOTAL"]
    assert scenarios.loc[0, "AMT_INCOME_TOTAL"] == pytest.approx(income * 0.99) and scenarios.loc[0, "AMT_CREDIT"] == PRESETS["medium_risk"]["AMT_CREDIT"]
    assert scenarios.loc[2, "AMT_CREDIT"] == pytest.approx(PRESETS["medium_risk"]["AMT_CREDIT"] * 0.99)
    nothing, no_labels = sensitivity_scenarios(frame, features=("AMT_GOODS_PRICE", "AMT_ANNUITY"))
    assert no_labels == [] and len(nothing) == 0


# --- the range on a real assessment --------------------------------------------------------------------------


def test_the_range_never_changes_the_pd_or_the_decision():
    for name, applicant in PRESETS.items():
        plain = assess_applicant(applicant)
        ranged = assess_applicant(applicant, enable_uncertainty=True)
        assert (ranged["pd"], ranged["risk_category"], ranged["decision"], ranged["raw_probability"]) == (plain["pd"], plain["risk_category"], plain["decision"], plain["raw_probability"]), name
        assert "uncertainty" not in plain


def test_the_range_contains_the_served_pd_and_describes_its_sources():
    result = assess_applicant(PRESETS["medium_risk"], enable_uncertainty=True)
    u = result["uncertainty"]
    assert u["status"] == "ok" and u["method_version"] == METHOD_VERSION
    assert u["range"]["low"] <= result["pd"] <= u["range"]["high"]
    assert u["range"]["width"] == pytest.approx(u["range"]["high"] - u["range"]["low"], abs=1e-4)
    assert u["calibration"]["low"] <= u["calibration"]["high"]
    assert u["sensitivity"]["inputs"] == ["income", "credit amount", "annuity", "goods price"]
    assert u["sensitivity"]["steps"] == ["-1%", "+1%"]
    assert u["band_ambiguous"] is False and u["thresholds_crossed"] == [] and u["drivers"] == []


def test_a_case_near_a_threshold_is_flagged_with_the_inputs_that_would_move_it():
    case = assess_applicant(near_threshold(), enable_uncertainty=True)
    u = case["uncertainty"]
    assert u["band_ambiguous"] is True, "this variant sits next to the 20% threshold; if the model changed, pick another"
    assert u["thresholds_crossed"] == [0.20] and set(u["decisions_reachable"]) == {"MANUAL_REVIEW", "REJECT"}
    assert "input_sensitivity" in u["drivers"]
    assert u["sensitivity"]["flips"] and {f["decision"] for f in u["sensitivity"]["flips"]} == {"MANUAL_REVIEW"}
    assert all(f["label"] in ("income", "credit amount", "annuity", "goods price") for f in u["sensitivity"]["flips"])


def test_a_case_can_be_flagged_by_calibration_alone():
    u = assess_applicant(near_threshold(1.40), enable_uncertainty=True)["uncertainty"]
    assert u["band_ambiguous"] is True and u["drivers"] == ["calibration"] and u["sensitivity"]["flips"] == []


def test_a_failure_or_a_missing_profile_is_recorded_as_unavailable_and_scoring_continues(monkeypatch):
    plain = assess_applicant(PRESETS["low_risk"])

    def boom(*args, **kwargs):
        raise RuntimeError("scoring blew up")

    monkeypatch.setattr(uncertainty, "score_pds", boom)
    failed = assess_applicant(PRESETS["low_risk"], enable_uncertainty=True)
    assert failed["uncertainty"]["status"] == "unavailable" and failed["uncertainty"]["band_ambiguous"] is False
    assert (failed["pd"], failed["decision"]) == (plain["pd"], plain["decision"])
    monkeypatch.undo()

    def no_profile(*args, **kwargs):
        raise ProfileUnavailable("the profile was fitted against a different model bundle")

    monkeypatch.setattr(uncertainty, "load_profile", no_profile)
    missing = assess_applicant(PRESETS["low_risk"], enable_uncertainty=True)
    assert missing["uncertainty"]["reason"] == "the profile was fitted against a different model bundle"
    assert missing["pd"] == plain["pd"]


def test_the_policy_in_force_decides_what_counts_as_a_threshold():
    strict = DecisionPolicy(approve_threshold=0.05, review_threshold=0.10)
    u = assess_applicant(PRESETS["medium_risk"], policy=strict, enable_uncertainty=True)["uncertainty"]
    assert u["status"] == "ok" and all(t in (0.05, 0.10) for t in u["thresholds_crossed"])
