"""Fit the Venn-Abers profile behind the advisory PD range (src/uncertainty.py).

Fits on the serving champion's validation scores and outcomes, the same split the Platt
calibrator was fit on, so the untouched test split stays available for the evaluation. Only the
precomputed p0/p1 grids are written (no applicant-level scores or labels), bound to the bundle hash:

    PYTHONPATH=. python scripts/build_uncertainty.py

Needs the competition data in data/raw/ (see the README). Rebuild it whenever the champion changes.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from scripts.build_benchmark import load_applications
from src.features import FEATURE_PIPELINE_V1
from src.predict import load_engine_artifacts
from src.train import make_splits
from src.uncertainty import PROFILE_RELATIVE_PATH, VennAbersProfile, raw_probabilities


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--raw-dir", default="data/raw")
    parser.add_argument("--artifacts-dir", default="models")
    parser.add_argument("--grid-size", type=int, default=1000)
    args = parser.parse_args()

    artifacts = load_engine_artifacts(args.artifacts_dir)
    if artifacts.feature_pipeline_version != FEATURE_PIPELINE_V1 or not artifacts.bundle_hash:
        raise SystemExit("The PD range supports the application-only champion (features_v1.0.0) with a verified bundle.")

    _, validation, _ = make_splits(load_applications(Path(args.raw_dir)))
    scores = raw_probabilities(artifacts, validation)
    profile = VennAbersProfile.fit(
        scores,
        validation["TARGET"].to_numpy(),
        bundle_id=artifacts.bundle_id,
        bundle_hash=artifacts.bundle_hash,
        grid_size=args.grid_size,
    )
    out = Path(args.artifacts_dir) / PROFILE_RELATIVE_PATH
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(profile.to_json())
    meta = profile.meta
    print(f"Wrote {out}: {meta['grid_points']:,} grid points from {meta['calibration_rows']:,} validation rows ({meta['calibration_positives']:,} defaults), bound to {meta['bundle_id']} ({meta['bundle_hash'][:12]}…)")


if __name__ == "__main__":
    main()
