"""Build the reference profile that live monitoring compares recorded traffic against.

The reference population is the held-out benchmark (data/evaluation/test_benchmark.csv.gz, built locally by
scripts/build_benchmark.py and not committed;
committed, so this runs without the raw dataset), scored by the champion bundle. Only decile
cut points and bin proportions are stored, never the rows themselves.

    PYTHONPATH=. python scripts/build_monitoring_reference.py
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from src.decision import DecisionPolicy
from src.features import build_features
from src.mlops.bundle import ModelBundle, compute_file_sha256
from src.monitoring import MONITORED_FEATURES, build_reference_profile
from src.predict import _ensure_unpickling_compatibility

REFERENCE_VERSION = "monitoring_reference_v1"


def build_reference(benchmark_path: Path, bundle_path: Path, num_bins: int = 10) -> dict:
    _ensure_unpickling_compatibility()
    bundle = ModelBundle.load(bundle_path)
    data = pd.read_csv(benchmark_path)
    engineered = build_features(data)
    pds = bundle.predict_calibrated_pd(data)

    policy = DecisionPolicy()
    decisions = np.where(pds < policy.approve_threshold, "APPROVE", np.where(pds < policy.review_threshold, "MANUAL_REVIEW", "REJECT"))
    sha256, _ = compute_file_sha256(benchmark_path)

    features = {}
    for name in MONITORED_FEATURES:
        column = engineered[name] if name in engineered.columns else data[name]
        features[name] = build_reference_profile(column, num_bins=num_bins)

    return {
        "version": REFERENCE_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source": {"path": str(benchmark_path), "sha256": sha256, "rows": int(len(data))},
        "bundle_id": bundle.bundle_id,
        "bundle_hash": bundle.bundle_hash,
        "policy_version": policy.policy_version,
        "num_bins": num_bins,
        "features": features,
        "prediction": build_reference_profile(pds, num_bins=num_bins),
        "decision_mix": {d: round(float(np.mean(decisions == d)), 4) for d in ("APPROVE", "MANUAL_REVIEW", "REJECT")},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--benchmark", default="data/evaluation/test_benchmark.csv.gz")
    parser.add_argument("--bundle", default="models/bundles/champion-v1.0.0")
    parser.add_argument("--output", default="models/monitoring_reference.json")
    args = parser.parse_args()

    reference = build_reference(Path(args.benchmark), Path(args.bundle))
    Path(args.output).write_text(json.dumps(reference, indent=2) + "\n")
    print(f"Wrote {args.output}: {reference['source']['rows']} reference rows, bundle {reference['bundle_id']}, "
          f"mean PD {reference['prediction']['mean']:.4f}, decision mix {reference['decision_mix']}")


if __name__ == "__main__":
    main()
