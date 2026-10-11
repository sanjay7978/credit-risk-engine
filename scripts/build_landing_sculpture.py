"""Build the data behind the landing page's crystal sculpture.

Scores every held-out application in the local benchmark
(data/evaluation/test_benchmark.csv.gz, built by scripts/build_benchmark.py and not committed) with the champion bundle and writes a small polar
2-D histogram: ring = calibrated-PD bin, sector = credit-to-income percentile, value = the
number of applications in that cell. Each crystal on the landing page is one cell.

    PYTHONPATH=. python scripts/build_landing_sculpture.py
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from src.decision import DecisionPolicy
from src.features import build_features
from src.mlops.bundle import ModelBundle
from src.predict import _ensure_unpickling_compatibility

RING_WIDTH = 0.02  # 2 percentage points of calibrated PD per ring; 10% and 20% fall on ring edges
RINGS = 20  # 0-40%; the last ring also holds anything above 38%
SECTORS = 24  # credit-to-income percentile, ~4.2 points per sector


def build_sculpture(benchmark_path: Path, bundle_path: Path) -> dict:
    _ensure_unpickling_compatibility()
    bundle = ModelBundle.load(bundle_path)
    data = pd.read_csv(benchmark_path)
    features = build_features(data)
    pds = np.asarray(bundle.predict_calibrated_pd(data), dtype=float)

    credit_to_income = features["credit_to_income"]
    valid = credit_to_income.notna().to_numpy()
    percentile = credit_to_income[valid].rank(pct=True, method="average").to_numpy()
    sectors = np.minimum((percentile * SECTORS).astype(int), SECTORS - 1)
    rings = np.minimum((pds[valid] / RING_WIDTH).astype(int), RINGS - 1)
    counts = Counter(zip(rings.tolist(), sectors.tolist()))

    policy = DecisionPolicy()
    scored = pds[valid]
    shares = {
        "APPROVE": float(np.mean(scored < policy.approve_threshold)),
        "MANUAL_REVIEW": float(np.mean((scored >= policy.approve_threshold) & (scored < policy.review_threshold))),
        "REJECT": float(np.mean(scored >= policy.review_threshold)),
    }
    cells = sorted([ring, sector, count] for (ring, sector), count in counts.items())
    return {
        "meta": {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "source": str(benchmark_path),
            "rows": int(valid.sum()),
            "bundle_id": bundle.bundle_id,
            "policy_version": policy.policy_version,
            "thresholds": {"approve_threshold": policy.approve_threshold, "review_threshold": policy.review_threshold},
            "ring_width": RING_WIDTH,
            "rings": RINGS,
            "sectors": SECTORS,
            "max_count": int(max(counts.values())),
            "mean_pd": round(float(scored.mean()), 4),
            "decision_shares": {k: round(v, 4) for k, v in shares.items()},
            "columns": ["pd_ring", "credit_to_income_sector", "applications"],
        },
        "cells": cells,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--benchmark", default="data/evaluation/test_benchmark.csv.gz")
    parser.add_argument("--bundle", default="models/bundles/champion-v1.0.0")
    parser.add_argument("--output", default="frontend/src/studio/sculpture.json")
    args = parser.parse_args()

    sculpture = build_sculpture(Path(args.benchmark), Path(args.bundle))
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    Path(args.output).write_text(json.dumps(sculpture, separators=(",", ":")) + "\n")
    meta = sculpture["meta"]
    print(f"Wrote {args.output}: {meta['rows']} applications in {len(sculpture['cells'])} cells, "
          f"max {meta['max_count']} per cell, shares {meta['decision_shares']}")


if __name__ == "__main__":
    main()
