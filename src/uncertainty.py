"""How sure is a decision? A PD range and a band-ambiguity flag, advisory only.

Two signals are combined, because each answers a different question:

1. **Calibration interval** (inductive Venn-Abers). Fitted on the champion's validation scores
   and outcomes, the same set the Platt calibrator was fit on. For a raw score s, two isotonic
   fits with (s, 0) and (s, 1) appended give p0 <= p1: how well the calibration map is known at
   that score. With tens of thousands of validation rows it is narrow for most applicants.
2. **Input sensitivity**. The same applicant is re-scored with small changes to the reported
   amounts (income, credit, annuity, goods price), in one batched call. It answers "what if the
   figures are slightly off?", which is what the robustness report found can flip a decision.

``band_ambiguous`` is true when the combined range crosses a policy threshold, so the case could
fall in a different band. It never changes the PD, the risk category or the decision.

The fitted profile stores only the precomputed p0/p1 grids (no applicant-level scores or
labels) and is bound to the bundle hash it was fitted against: if the serving bundle differs,
no range is produced rather than a wrong one.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.isotonic import IsotonicRegression

from src.decision import DecisionPolicy, evaluate_decision
from src.features import build_features_for

logger = logging.getLogger(__name__)

METHOD_VERSION = "uncertainty_v1"
PROFILE_RELATIVE_PATH = Path("uncertainty") / "venn_abers_v1.json"

# Inputs a reviewer can check, and how far they are moved: 1% either way, the same size the
# robustness report uses. Wider steps flag far more cases (about 14% at 2%, 23% at 5%, against
# 11.7% at 1% on the test split); see reports/uncertainty/UNCERTAINTY_REPORT.md.
SENSITIVITY_FEATURES = ("AMT_INCOME_TOTAL", "AMT_CREDIT", "AMT_ANNUITY", "AMT_GOODS_PRICE")
SENSITIVITY_STEPS = (-0.01, 0.01)

FEATURE_LABELS = {
    "AMT_INCOME_TOTAL": "income",
    "AMT_CREDIT": "credit amount",
    "AMT_ANNUITY": "annuity",
    "AMT_GOODS_PRICE": "goods price",
}


class ProfileUnavailable(Exception):
    """No usable calibration profile for the serving bundle (the reason is the message)."""


# ---------------------------------------------------------------------------------------
# Venn-Abers calibration interval
# ---------------------------------------------------------------------------------------


def exact_venn_abers(scores: np.ndarray, labels: np.ndarray, score: float) -> tuple[float, float]:
    """The reference method: (p0, p1) at `score`, from two isotonic fits with (score, 0 | 1) appended."""
    bounds = []
    for label in (0.0, 1.0):
        isotonic = IsotonicRegression(y_min=0.0, y_max=1.0, increasing=True, out_of_bounds="clip")
        isotonic.fit(np.append(scores, score), np.append(labels, label))
        bounds.append(float(isotonic.predict([score])[0]))
    return bounds[0], bounds[1]


@dataclass
class VennAbersProfile:
    """Precomputed (p0, p1) as a step function over raw scores, with the metadata that binds it to a bundle.

    `grid[i]` starts a gap; `p0[i]` and `p1[i]` are the exact bounds for scores in it.
    """

    grid: np.ndarray
    p0: np.ndarray
    p1: np.ndarray
    meta: dict[str, Any]

    @classmethod
    def fit(cls, scores: np.ndarray, labels: np.ndarray, *, bundle_id: str, bundle_hash: str, grid_size: int = 1000) -> "VennAbersProfile":
        scores = np.asarray(scores, dtype=float)
        labels = np.asarray(labels, dtype=float)
        if len(scores) != len(labels) or len(scores) < 1000:
            raise ValueError("Venn-Abers needs at least 1,000 calibration rows with matching labels.")
        # Evenly spaced quantiles, plus every calibration score in the bottom 1% and the top 12%.
        # Where calibration points are scarce the bounds jump in large steps, and the top tail is
        # where the 20% threshold sits, so a coarse grid would be wrong there by several points.
        low_cut, high_cut = np.quantile(scores, [0.01, 0.88])
        tails = scores[(scores <= low_cut) | (scores >= high_cut)]
        grid = np.unique(np.concatenate([[0.0, 1.0], np.quantile(scores, np.linspace(0.0, 1.0, grid_size)), tails]))
        # The bounds depend only on where a score falls among the calibration scores, so they are a
        # step function that jumps at the calibration scores. Each grid node holds the exact value
        # for the gap that starts there (evaluated at the gap's midpoint); lookup picks the gap.
        probes = np.append((grid[:-1] + grid[1:]) / 2.0, grid[-1])
        bounds = np.array([exact_venn_abers(scores, labels, float(s)) for s in probes])
        # Both bounds are non-decreasing in the score; enforce it against floating-point noise.
        p0 = np.maximum.accumulate(bounds[:, 0])
        p1 = np.maximum.accumulate(bounds[:, 1])
        meta = {
            "method_version": METHOD_VERSION,
            "method": "inductive_venn_abers_isotonic",
            "bundle_id": bundle_id,
            "bundle_hash": bundle_hash,
            "fitted_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "calibration_rows": int(len(scores)),
            "calibration_positives": int(labels.sum()),
            "grid_points": int(len(grid)),
        }
        return cls(grid=grid, p0=p0, p1=p1, meta=meta)

    def bounds(self, raw_scores: Any) -> tuple[np.ndarray, np.ndarray]:
        scores = np.clip(np.asarray(raw_scores, dtype=float), 0.0, 1.0)
        gap = np.clip(np.searchsorted(self.grid, scores, side="right") - 1, 0, len(self.grid) - 1)
        return self.p0[gap], self.p1[gap]

    def to_json(self) -> str:
        payload = {**self.meta, "grid": np.round(self.grid, 6).tolist(), "p0": np.round(self.p0, 6).tolist(), "p1": np.round(self.p1, 6).tolist()}
        return json.dumps(payload, separators=(",", ":")) + "\n"

    @classmethod
    def from_json(cls, text: str) -> "VennAbersProfile":
        data = json.loads(text)
        meta = {k: v for k, v in data.items() if k not in ("grid", "p0", "p1")}
        return cls(grid=np.array(data["grid"]), p0=np.array(data["p0"]), p1=np.array(data["p1"]), meta=meta)


@lru_cache(maxsize=4)
def _read_profile(path: str, mtime_ns: int) -> VennAbersProfile:
    return VennAbersProfile.from_json(Path(path).read_text())


def load_profile(artifacts_dir: str | Path, bundle_hash: str | None) -> VennAbersProfile:
    """The profile for this bundle, or ProfileUnavailable saying why not."""
    path = Path(artifacts_dir) / PROFILE_RELATIVE_PATH
    if not bundle_hash:
        raise ProfileUnavailable("the serving model has no bundle hash to bind a profile to")
    if not path.is_file():
        raise ProfileUnavailable(f"no uncertainty profile at {path}")
    profile = _read_profile(str(path), path.stat().st_mtime_ns)
    if profile.meta.get("method_version") != METHOD_VERSION:
        raise ProfileUnavailable(f"the profile was built by {profile.meta.get('method_version')}, not {METHOD_VERSION}")
    if profile.meta.get("bundle_hash") != bundle_hash:
        raise ProfileUnavailable("the profile was fitted against a different model bundle")
    return profile


# ---------------------------------------------------------------------------------------
# Input sensitivity
# ---------------------------------------------------------------------------------------


def sensitivity_scenarios(raw_frame: pd.DataFrame, features: tuple[str, ...] = SENSITIVITY_FEATURES, steps: tuple[float, ...] = SENSITIVITY_STEPS) -> tuple[pd.DataFrame, list[tuple[str, float]]]:
    """The applicant repeated once per (input, change), each with one amount moved. Inputs that are
    missing or not positive are skipped."""
    base = raw_frame.iloc[[0]]
    labels: list[tuple[str, float]] = []
    for feature in features:
        value = pd.to_numeric(base[feature], errors="coerce").iloc[0] if feature in base.columns else np.nan
        if pd.notna(value) and value > 0:
            labels.extend((feature, step) for step in steps)
    if not labels:
        return base.iloc[0:0], []
    frame = pd.concat([base] * len(labels), ignore_index=True)
    for row, (feature, step) in enumerate(labels):
        frame.loc[row, feature] = float(pd.to_numeric(base[feature]).iloc[0]) * (1.0 + step)
    return frame, labels


def raw_probabilities(artifacts: Any, frame: pd.DataFrame) -> np.ndarray:
    """Uncalibrated model scores for many applications in one call (no explanations)."""
    features = build_features_for(artifacts.feature_pipeline_version, frame).loc[:, artifacts.feature_columns]
    return np.asarray(artifacts.model.predict_proba(artifacts.preprocessor.transform(features))[:, 1], dtype=float)


def score_pds(artifacts: Any, frame: pd.DataFrame) -> np.ndarray:
    """Calibrated PDs for many applications in one call (no explanations)."""
    return np.asarray(artifacts.calibrator.predict_proba(raw_probabilities(artifacts, frame)), dtype=float)


# ---------------------------------------------------------------------------------------
# Combining
# ---------------------------------------------------------------------------------------


def thresholds_crossed(low: float, high: float, thresholds: list[float]) -> list[float]:
    """Policy thresholds the range reaches on both sides of: the decision rule is `pd < t`
    for the lower band and `pd >= t` for the upper, so a threshold t is crossed when low < t <= high."""
    return [t for t in thresholds if low < t <= high]


def _percent(step: float) -> str:
    return f"{step * 100:+g}%"


def assess_uncertainty(*, raw_frame: pd.DataFrame, artifacts: Any, raw_probability: float, calibrated_pd: float, policy: DecisionPolicy, profile: VennAbersProfile) -> dict[str, Any]:
    """The PD range and ambiguity flag for one assessment. Raises on any failure; the caller records
    it as unavailable so scoring is never affected."""
    p0, p1 = (float(v[0]) for v in profile.bounds([raw_probability]))

    scenarios, labels = sensitivity_scenarios(raw_frame)
    sens_pds = score_pds(artifacts, scenarios) if len(labels) else np.array([])
    sens_low = float(min(sens_pds.min(), calibrated_pd)) if len(sens_pds) else calibrated_pd
    sens_high = float(max(sens_pds.max(), calibrated_pd)) if len(sens_pds) else calibrated_pd

    baseline_decision = evaluate_decision(calibrated_pd, policy)["decision"]
    flips = []
    for (feature, step), value in zip(labels, sens_pds):
        decision = evaluate_decision(float(value), policy)["decision"]
        if decision != baseline_decision:
            flips.append({"input": feature, "label": FEATURE_LABELS[feature], "change": _percent(step), "pd": round(float(value), 4), "decision": decision})

    low = min(p0, calibrated_pd, sens_low)
    high = max(p1, calibrated_pd, sens_high)
    thresholds = [policy.approve_threshold, policy.review_threshold]
    crossed = thresholds_crossed(low, high, thresholds)
    # Which signal reaches a threshold on its own. The calibration range includes the gap between
    # the served Platt PD and the isotonic estimate, so it can flag a case with no input flipping it.
    drivers = []
    if thresholds_crossed(min(p0, calibrated_pd), max(p1, calibrated_pd), thresholds):
        drivers.append("calibration")
    if thresholds_crossed(sens_low, sens_high, thresholds):
        drivers.append("input_sensitivity")
    reachable = sorted({evaluate_decision(low, policy)["decision"], evaluate_decision(high, policy)["decision"], baseline_decision}, key=("APPROVE", "MANUAL_REVIEW", "REJECT").index)

    return {
        "status": "ok",
        "method_version": METHOD_VERSION,
        "calibration": {"low": round(p0, 4), "high": round(p1, 4)},
        "sensitivity": {
            "low": round(sens_low, 4),
            "high": round(sens_high, 4),
            "inputs": [FEATURE_LABELS[f] for f in dict.fromkeys(f for f, _ in labels)],
            "steps": [_percent(s) for s in SENSITIVITY_STEPS],
            "flips": flips,
        },
        "range": {"low": round(low, 4), "high": round(high, 4), "width": round(high - low, 4)},
        "band_ambiguous": bool(crossed),
        "drivers": drivers,
        "thresholds_crossed": crossed,
        "decisions_reachable": reachable,
    }


def unavailable(reason: str) -> dict[str, Any]:
    return {"status": "unavailable", "method_version": METHOD_VERSION, "reason": reason, "band_ambiguous": False}
