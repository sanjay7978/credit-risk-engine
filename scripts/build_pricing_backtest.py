"""Build the data behind the Pricing & profit page's cutoff backtest.

Scores every held-out application in the local benchmark
(data/evaluation/test_benchmark.csv.gz, built by scripts/build_benchmark.py and not committed) with the champion bundle and writes per-PD-bin sums:
how many applications fall in each bin, how many had payment difficulties (the dataset's
TARGET), their total loan amount, the amount of those with difficulties, and the PD-weighted
amount. Profit is linear in the loan amount, so the page can backtest any approval cutoff and
any pricing assumptions in the browser from these sums.

    PYTHONPATH=. python scripts/build_pricing_backtest.py
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from src.decision import DecisionPolicy
from src.mlops.bundle import ModelBundle
from src.predict import _ensure_unpickling_compatibility

BIN_WIDTH = 0.0025  # 0.25 percentage points of calibrated PD per bin
MAX_PD = 0.60  # the last bin also holds anything above


def build_backtest(benchmark_path: Path, bundle_path: Path) -> dict:
    _ensure_unpickling_compatibility()
    bundle = ModelBundle.load(bundle_path)
    data = pd.read_csv(benchmark_path)
    pds = np.asarray(bundle.predict_calibrated_pd(data), dtype=float)
    amount = data["AMT_CREDIT"].to_numpy(dtype=float)
    target = data["TARGET"].to_numpy(dtype=int)

    bins = int(round(MAX_PD / BIN_WIDTH))
    index = np.minimum((pds / BIN_WIDTH).astype(int), bins - 1)
    rows = []
    for b in range(bins):
        mask = index == b
        if not mask.any():
            continue
        rows.append([
            b,
            int(mask.sum()),
            int(target[mask].sum()),
            round(float(amount[mask].sum()), 2),
            round(float(amount[mask & (target == 1)].sum()), 2),
            round(float((amount[mask] * pds[mask]).sum()), 2),
        ])

    policy = DecisionPolicy()
    return {
        "meta": {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "source": str(benchmark_path),
            "rows": int(len(data)),
            "default_rate": round(float(target.mean()), 4),
            "mean_pd": round(float(pds.mean()), 4),
            "bundle_id": bundle.bundle_id,
            "policy_version": policy.policy_version,
            "thresholds": {"approve_threshold": policy.approve_threshold, "review_threshold": policy.review_threshold},
            "bin_width": BIN_WIDTH,
            "bins": bins,
            "median_amount": round(float(np.median(amount)), 2),
            "outcome": "TARGET: payment difficulties as defined by the Home Credit dataset",
            "columns": ["pd_bin", "applications", "difficulties", "amount", "amount_with_difficulties", "pd_weighted_amount"],
        },
        "bins": rows,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--benchmark", default="data/evaluation/test_benchmark.csv.gz")
    parser.add_argument("--bundle", default="models/bundles/champion-v1.0.0")
    parser.add_argument("--output", default="frontend/src/pricing/backtest.json")
    args = parser.parse_args()
    result = build_backtest(Path(args.benchmark), Path(args.bundle))
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, separators=(",", ":")) + "\n")
    meta = result["meta"]
    print(f"Wrote {out} ({out.stat().st_size / 1024:.1f} KB): {meta['rows']} applications, {len(result['bins'])} PD bins, "
          f"default rate {meta['default_rate']:.2%}, mean PD {meta['mean_pd']:.2%}")


if __name__ == "__main__":
    main()
