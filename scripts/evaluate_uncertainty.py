"""Evaluate the advisory PD range on the untouched test split and write the report.

    PYTHONPATH=. python scripts/evaluate_uncertainty.py

Reads the competition data in data/raw/ (not committed), scores the 46,127-application test split
with the serving champion, and writes reports/uncertainty/summary.json and UNCERTAINTY_REPORT.md.
Only aggregates are written. The profile must already exist (scripts/build_uncertainty.py).
"""

from __future__ import annotations

import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from scripts.build_benchmark import load_applications
from src.decision import DecisionPolicy
from src.fairness import compute_binned_ece
from src.predict import assess_applicant, load_engine_artifacts
from src.train import make_splits
from src.uncertainty import SENSITIVITY_FEATURES, SENSITIVITY_STEPS, exact_venn_abers, load_profile, raw_probabilities

CHUNK = 10_000
POLICY = DecisionPolicy()
THRESHOLDS = [POLICY.approve_threshold, POLICY.review_threshold]
DECISIONS = ("APPROVE", "MANUAL_REVIEW", "REJECT")
HELD_OUT_AMOUNT_STEPS = (-0.03, 0.03)  # a bigger step than the flag uses
HELD_OUT_EMPLOYMENT_STEPS = (-0.05, 0.05)  # an input the flag never moves


def decisions_for(pds: np.ndarray) -> np.ndarray:
    return np.where(pds < THRESHOLDS[0], "APPROVE", np.where(pds < THRESHOLDS[1], "MANUAL_REVIEW", "REJECT"))


def straddles(low: np.ndarray, high: np.ndarray) -> np.ndarray:
    return np.any([(low < t) & (t <= high) for t in THRESHOLDS], axis=0)


def perturbed_pds(artifacts, frame: pd.DataFrame, feature: str, step: float) -> tuple[np.ndarray, np.ndarray]:
    """PDs with one input moved by `step`, and which rows had a usable (positive) value to move."""
    values = pd.to_numeric(frame[feature], errors="coerce")
    # Employment length is a negative number of days (365243 marks "not employed"); amounts are positive.
    usable = (values < 0).to_numpy() if feature == "DAYS_EMPLOYED" else (values > 0).to_numpy()
    out = np.empty(len(frame))
    for start in range(0, len(frame), CHUNK):
        part = frame.iloc[start : start + CHUNK].copy()
        part[feature] = values.iloc[start : start + CHUNK] * (1.0 + step)
        out[start : start + CHUNK] = artifacts.calibrator.predict_proba(raw_probabilities(artifacts, part))
    return out, usable


def sensitivity_bounds(artifacts, frame, base_pd, features, steps):
    low, high = base_pd.copy(), base_pd.copy()
    flips = np.zeros(len(frame), dtype=bool)
    base_decision = decisions_for(base_pd)
    for feature in features:
        for step in steps:
            pds, usable = perturbed_pds(artifacts, frame, feature, step)
            low = np.where(usable, np.minimum(low, pds), low)
            high = np.where(usable, np.maximum(high, pds), high)
            flips |= usable & (decisions_for(pds) != base_decision)
    return low, high, flips


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return 0.0, 1.0
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return float(centre - half), float(centre + half)


def quantiles(values: np.ndarray) -> dict[str, float]:
    return {"median": float(np.median(values)), "p95": float(np.percentile(values, 95)), "p99": float(np.percentile(values, 99)), "max": float(values.max())}


def evaluate(raw_dir: Path, artifacts_dir: str) -> dict:
    artifacts = load_engine_artifacts(artifacts_dir)
    profile = load_profile(artifacts_dir, artifacts.bundle_hash)
    _, validation, test = make_splits(load_applications(raw_dir))
    test = test.reset_index(drop=True)
    y = test["TARGET"].to_numpy()
    scores = raw_probabilities(artifacts, test)
    platt = artifacts.calibrator.predict_proba(scores)
    p0, p1 = profile.bounds(scores)
    va = p1 / (1.0 - p0 + p1)

    # 1. Is the calibration interval valid on data it never saw?
    edges = np.quantile(scores, np.linspace(0, 1, 11))
    bins = np.clip(np.digitize(scores, edges[1:-1]), 0, 9)
    deciles = []
    for b in range(10):
        m = bins == b
        n, k = int(m.sum()), int(y[m].sum())
        lo, hi = wilson(k, n)
        deciles.append({
            "decile": b + 1, "n": n, "observed": k / n, "ci_low": lo, "ci_high": hi,
            "platt": float(platt[m].mean()), "venn_abers": float(va[m].mean()), "p0": float(p0[m].mean()), "p1": float(p1[m].mean()),
            "platt_in_ci": bool(lo <= platt[m].mean() <= hi), "venn_abers_in_ci": bool(lo <= va[m].mean() <= hi),
        })
    validity = {
        "ece_platt": float(compute_binned_ece(y, platt)),
        "ece_venn_abers": float(compute_binned_ece(y, va)),
        "brier_platt": float(np.mean((platt - y) ** 2)),
        "brier_venn_abers": float(np.mean((va - y) ** 2)),
        "deciles": deciles,
        "deciles_platt_in_ci": sum(d["platt_in_ci"] for d in deciles),
        "deciles_venn_abers_in_ci": sum(d["venn_abers_in_ci"] for d in deciles),
    }
    agreement = {
        "mean_abs_diff_platt_vs_venn_abers": float(np.mean(np.abs(platt - va))),
        "p95_abs_diff": float(np.percentile(np.abs(platt - va), 95)),
        "platt_inside_interval_share": float(np.mean((platt >= p0 - 1e-9) & (platt <= p1 + 1e-9))),
    }

    # 2. Does the precomputed lookup match the reference method?
    rng = np.random.default_rng(0)
    ordered = np.sort(scores)
    probe = np.concatenate([rng.choice(scores, 400, replace=False), ordered[-100:], ordered[:50]])
    val_scores = raw_probabilities(artifacts, validation)
    val_y = validation["TARGET"].to_numpy()
    exact = np.array([exact_venn_abers(val_scores, val_y, float(s)) for s in probe])
    lo_probe, hi_probe = profile.bounds(probe)
    error = np.maximum(np.abs(lo_probe - exact[:, 0]), np.abs(hi_probe - exact[:, 1]))
    probe_pd = artifacts.calibrator.predict_proba(probe)
    relevant = (probe_pd >= 0.05) & (probe_pd <= 0.25)
    lookup = {
        "probes": int(len(probe)), "median_error": float(np.median(error)), "p99_error": float(np.percentile(error, 99)), "max_error": float(error.max()),
        "share_within_1e-3": float(np.mean(error <= 1e-3)),
        "decision_relevant_probes": int(relevant.sum()), "decision_relevant_max_error": float(error[relevant].max()) if relevant.any() else None,
    }

    # 3. Input sensitivity and the combined range, with the production settings.
    s_low, s_high, _ = sensitivity_bounds(artifacts, test, platt, SENSITIVITY_FEATURES, SENSITIVITY_STEPS)
    c_low, c_high = np.minimum(platt, p0), np.maximum(platt, p1)
    low, high = np.minimum.reduce([platt, p0, s_low]), np.maximum.reduce([platt, p1, s_high])
    flagged = straddles(low, high)
    by_calibration, by_sensitivity = straddles(c_low, c_high), straddles(s_low, s_high)
    base_decision = decisions_for(platt)
    ranges = {
        "calibration_width": quantiles(p1 - p0),
        "calibration_incl_platt_width": quantiles(c_high - c_low),
        "sensitivity_width": quantiles(s_high - s_low),
        "combined_width": quantiles(high - low),
        "flagged_share": float(flagged.mean()),
        "flagged_by_calibration_share": float(by_calibration.mean()),
        "flagged_by_sensitivity_share": float(by_sensitivity.mean()),
        "flagged_by_both_share": float((by_calibration & by_sensitivity).mean()),
        "by_decision": {d: {"n": int((base_decision == d).sum()), "flagged_share": float(flagged[base_decision == d].mean())} for d in DECISIONS},
        "observed_default_rate_flagged": float(y[flagged].mean()) if flagged.any() else None,
        "observed_default_rate_unflagged": float(y[~flagged].mean()),
        "flagged_n": int(flagged.sum()),
    }

    # 4. Does the flag predict fragility to changes it did not use?
    amounts = sensitivity_bounds(artifacts, test, platt, SENSITIVITY_FEATURES, HELD_OUT_AMOUNT_STEPS)[2]
    employment = sensitivity_bounds(artifacts, test, platt, ("DAYS_EMPLOYED",), HELD_OUT_EMPLOYMENT_STEPS)[2]

    def predicts(fragile: np.ndarray) -> dict:
        tp = int((flagged & fragile).sum())
        return {
            "fragile_share": float(fragile.mean()),
            "fragile_given_flagged": float(fragile[flagged].mean()) if flagged.any() else None,
            "fragile_given_unflagged": float(fragile[~flagged].mean()),
            "precision": tp / max(1, int(flagged.sum())),
            "recall": tp / max(1, int(fragile.sum())),
        }

    fragility = {"amounts_3pct": predicts(amounts), "employment_length_5pct": predicts(employment), "either": predicts(amounts | employment)}

    # 5. What does it cost to serve?
    sample = test.sample(60, random_state=3).to_dict("records")
    for row in sample[:5]:  # warm-up
        assess_applicant(row, artifacts_dir=artifacts_dir)
    timings = {False: [], True: []}
    for row in sample:
        for flag in (False, True):
            t = time.perf_counter()
            assess_applicant(row, artifacts_dir=artifacts_dir, enable_uncertainty=flag)
            timings[flag].append((time.perf_counter() - t) * 1000)
    latency = {
        "applications": len(sample),
        "p50_ms_without": float(np.percentile(timings[False], 50)), "p50_ms_with": float(np.percentile(timings[True], 50)),
        "p95_ms_without": float(np.percentile(timings[False], 95)), "p95_ms_with": float(np.percentile(timings[True], 95)),
    }
    latency["p50_added_ms"] = latency["p50_ms_with"] - latency["p50_ms_without"]

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "bundle_id": artifacts.bundle_id, "bundle_hash": artifacts.bundle_hash, "profile": profile.meta,
        "test_rows": int(len(test)), "test_default_rate": float(y.mean()),
        "sensitivity_setting": {"inputs": list(SENSITIVITY_FEATURES), "steps": list(SENSITIVITY_STEPS)},
        "validity": validity, "agreement": agreement, "lookup": lookup, "ranges": ranges, "fragility": fragility, "latency": latency,
    }


def pct(x: float | None, digits: int = 1) -> str:
    return "n/a" if x is None else f"{100 * x:.{digits}f}%"


def render(r: dict) -> str:
    v, a, lk, rg, fr, lat = r["validity"], r["agreement"], r["lookup"], r["ranges"], r["fragility"], r["latency"]
    rows = "\n".join(
        f"| {d['decile']} | {d['n']:,} | {pct(d['observed'], 2)} | {pct(d['ci_low'], 2)}–{pct(d['ci_high'], 2)} | {pct(d['platt'], 2)} | {pct(d['venn_abers'], 2)} | {pct(d['p0'], 2)}–{pct(d['p1'], 2)} |"
        for d in v["deciles"]
    )
    by_decision = "\n".join(f"| {d} | {x['n']:,} | {pct(x['flagged_share'])} |" for d, x in rg["by_decision"].items())

    def frag(name: str, f: dict) -> str:
        return f"| {name} | {pct(f['fragile_share'])} | {pct(f['fragile_given_flagged'])} | {pct(f['fragile_given_unflagged'], 2)} | {pct(f['precision'])} | {pct(f['recall'])} |"

    w = lambda q: f"{pct(q['median'], 2)} / {pct(q['p95'], 2)} / {pct(q['p99'], 2)}"  # noqa: E731
    return f"""# Uncertainty: PD range and band-ambiguity flag

**Generated:** {r['generated_at']} · **Bundle:** `{r['bundle_id']}` (`{r['bundle_hash'][:12]}…`) · **Test split:** {r['test_rows']:,} applications, {pct(r['test_default_rate'], 2)} default rate

The range is advisory. It never changes the calibrated PD, the risk category or the decision. It combines two signals, each answering a different question:

1. **Calibration interval**: inductive Venn-Abers on the champion's validation scores ({r['profile']['calibration_rows']:,} rows, {r['profile']['calibration_positives']:,} defaults). How well is the calibration map known at this score?
2. **Input sensitivity**: the same applicant re-scored with {', '.join(r['sensitivity_setting']['inputs'])} each moved by {' and '.join(f'{s * 100:+g}%' for s in r['sensitivity_setting']['steps'])}. What if the reported figures are slightly off?

A case is **band-ambiguous** when the combined range (always including the served PD) reaches both sides of a policy threshold.

## Headline

- **{pct(rg['flagged_share'])}** of test applications are band-ambiguous; the share depends strongly on the band: {', '.join(f"{d.lower().replace('_', ' ')} {pct(x['flagged_share'])}" for d, x in rg['by_decision'].items())}.
- The flag **predicts fragility to changes it did not use**: {pct(fr['employment_length_5pct']['fragile_given_flagged'])} of flagged cases change decision under a ±5% change to employment length, against {pct(fr['employment_length_5pct']['fragile_given_unflagged'], 2)} of unflagged cases.
- The calibration interval alone is **very narrow** (median width {pct(rg['calibration_width']['median'], 3)}), so most of the range comes from input sensitivity.
- Added cost: **{lat['p50_added_ms']:.1f} ms** at p50 per `/assess` ({lat['p50_ms_without']:.1f} ms to {lat['p50_ms_with']:.1f} ms).

## 1. Is the calibration interval valid on unseen data?

Observed default rate per score decile of the test split, with a 95% Wilson interval, against the Platt PD that is served and the Venn-Abers estimate.

| Decile | n | Observed | 95% CI | Platt (served) | Venn-Abers | [p0, p1] |
|---:|---:|---:|---|---:|---:|---|
{rows}

- Platt mean inside the observed CI in **{v['deciles_platt_in_ci']} of 10** deciles; Venn-Abers in **{v['deciles_venn_abers_in_ci']} of 10**.
- ECE: Platt {v['ece_platt']:.4f}, Venn-Abers {v['ece_venn_abers']:.4f}. Brier: Platt {v['brier_platt']:.4f}, Venn-Abers {v['brier_venn_abers']:.4f}.

**The served Platt PD and the isotonic estimate differ.** Mean absolute difference {pct(a['mean_abs_diff_platt_vs_venn_abers'], 2)} (95th percentile {pct(a['p95_abs_diff'], 2)}), and Platt falls inside the narrow [p0, p1] for only {pct(a['platt_inside_interval_share'])} of applicants. This is why the combined range is built as a hull that always contains the served PD, and why the calibration signal can flag a case on its own (see below). Platt is a smooth two-parameter curve; isotonic follows the data more closely, and on this split neither is clearly miscalibrated.

## 2. Does the lookup match the reference method?

The profile stores a grid, not the validation rows. Against the exact two-isotonic-fit method on {lk['probes']} probe scores (random test scores plus the highest and lowest):

- median error {lk['median_error']:.6f}, 99th percentile {lk['p99_error']:.5f}, maximum {lk['max_error']:.4f}; {pct(lk['share_within_1e-3'])} of probes within 0.001.
- In the decision-relevant region (served PD 5–25%, {lk['decision_relevant_probes']} probes) the maximum error is {lk['decision_relevant_max_error']:.5f}; over all probes, including the extreme score tails, it is {lk['max_error']:.5f}.

## 3. Range widths and who gets flagged

Median / 95th / 99th percentile width:

| Signal | Width |
|---|---|
| Calibration interval [p0, p1] | {w(rg['calibration_width'])} |
| Calibration including the served Platt PD | {w(rg['calibration_incl_platt_width'])} |
| Input sensitivity | {w(rg['sensitivity_width'])} |
| Combined range | {w(rg['combined_width'])} |

| Band (by served decision) | Applications | Band-ambiguous |
|---|---:|---:|
{by_decision}

- Flagged by the input-sensitivity signal: {pct(rg['flagged_by_sensitivity_share'])}; by the calibration signal: {pct(rg['flagged_by_calibration_share'])}; by both: {pct(rg['flagged_by_both_share'])}.
- Observed default rate: **{pct(rg['observed_default_rate_flagged'])}** for flagged cases ({rg['flagged_n']:,}) and {pct(rg['observed_default_rate_unflagged'])} for the rest. {pct(sum(x['n'] * x['flagged_share'] for d, x in rg['by_decision'].items() if d != 'APPROVE') / rg['flagged_n'], 0)} of flagged cases are manual-review or reject cases, which have higher PDs, so this is not evidence that the flag finds bad applicants.
- At ±1% on the reported amounts, {pct(rg['by_decision']['MANUAL_REVIEW']['flagged_share'], 0)} of manual-review cases and {pct(rg['by_decision']['REJECT']['flagged_share'], 0)} of rejects are within reach of a neighbouring band, against {pct(rg['by_decision']['APPROVE']['flagged_share'], 1)} of approvals. A flagged approval is the unusual case a reviewer may want to look at; a flagged manual-review case is common.

## 4. Does the flag predict fragility to changes it did not use?

The flag is built from ±1% on the four amounts. This checks it against decision changes under *other* perturbations of the same applications:

The ±3% row contains the ±1% moves the flag is built from, so a high number there is expected and is not an independent check. The employment-length row is: the flag never moves that input.

| Held-out change | Cases that change decision | …among flagged | …among unflagged | Precision | Recall |
|---|---:|---:|---:|---:|---:|
{frag('±3% on the four amounts', fr['amounts_3pct'])}
{frag('±5% on employment length (never moved by the flag)', fr['employment_length_5pct'])}
{frag('either', fr['either'])}

## 5. Cost

{lat['applications']} test applications through `assess_applicant`: p50 {lat['p50_ms_without']:.1f} ms without and {lat['p50_ms_with']:.1f} ms with the range (p95 {lat['p95_ms_without']:.1f} / {lat['p95_ms_with']:.1f} ms), measured on this machine. The range scores {len(r['sensitivity_setting']['inputs']) * len(r['sensitivity_setting']['steps'])} extra rows in one batched call and runs no explanations.

## What this does not tell you

- It covers the calibration map and small errors in four reported amounts. It does **not** cover risk the model cannot see, errors in other inputs, or a changed population (use the monitoring page for that).
- The perturbation size (±1%) is a convention taken from the robustness report, not a measured error rate for real application data.
- The profile is bound to the champion's bundle hash and must be rebuilt (`scripts/build_uncertainty.py`) whenever the champion changes. The challenger has no range yet.
"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--raw-dir", default="data/raw")
    parser.add_argument("--artifacts-dir", default="models")
    parser.add_argument("--output-dir", default="reports/uncertainty")
    args = parser.parse_args()

    result = evaluate(Path(args.raw_dir), args.artifacts_dir)
    out = Path(args.output_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    (out / "UNCERTAINTY_REPORT.md").write_text(render(result))
    print(f"Wrote {out / 'UNCERTAINTY_REPORT.md'} and summary.json")


if __name__ == "__main__":
    main()
