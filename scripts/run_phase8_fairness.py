"""Direct executive CLI entrypoint for Phase 8 Fairness & Bias Analysis."""

from __future__ import annotations

import argparse
from scripts.run_fairness_analysis import run_phase8_fairness_evaluation


def main():
    parser = argparse.ArgumentParser(description="Phase 8 Fairness & Bias Analysis Executive Runner")
    parser.add_argument("--data-path", default="data/raw/application_train.csv", help="Path to raw dataset")
    parser.add_argument("--output-dir", default="reports/phase8", help="Output directory for reports")
    parser.add_argument("--models-dir", default="models", help="Directory containing trained model artifacts")
    parser.add_argument("--split", default="test", choices=["test", "validation"], help="Dataset split to evaluate")
    parser.add_argument("--bootstraps", default=500, type=int, help="Number of bootstrap iterations for CIs")

    args = parser.parse_args()

    run_phase8_fairness_evaluation(
        data_path=args.data_path,
        output_dir=args.output_dir,
        models_dir=args.models_dir,
        split_name=args.split,
        n_bootstraps=args.bootstraps,
    )


if __name__ == "__main__":
    main()
