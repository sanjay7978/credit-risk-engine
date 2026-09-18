from __future__ import annotations
import sys
from pathlib import Path

repo_root = Path(__file__).resolve().parent.parent
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))
"""CLI script for ingesting realized loan outcomes and running drift reports."""


import argparse
import json
import sys
from pathlib import Path

import pandas as pd

from backend.database import SessionLocal, check_database_health
from src.mlops.outcomes import compute_realized_drift, record_loan_outcome


def main() -> None:
    parser = argparse.ArgumentParser(description="Manage and evaluate realized loan outcomes.")
    subparsers = parser.add_subparsers(dest="command", help="Subcommands")

    # Record single
    rec_parser = subparsers.add_parser("record", help="Record an outcome for a single assessment")
    rec_parser.add_argument("--assessment-id", required=True, help="UUID of the assessment")
    rec_parser.add_argument("--status", required=True, help="Performance status (paid_off, current, dpd_30, dpd_60, dpd_90_plus, charge_off, settled)")
    rec_parser.add_argument("--maturity", type=int, default=12, help="Maturity in months")
    rec_parser.add_argument("--dpd", type=int, default=0, help="Days past due")
    rec_parser.add_argument("--lgd", type=float, default=None, help="Loss given default")

    # Batch ingest
    batch_parser = subparsers.add_parser("batch", help="Batch ingest outcomes from CSV or JSON")
    batch_parser.add_argument("--file", required=True, help="Path to CSV or JSON file containing outcomes")

    # Evaluate drift
    eval_parser = subparsers.add_parser("evaluate", help="Evaluate realized performance drift against mature cohorts")
    eval_parser.add_argument("--bundle-id", default=None, help="Optional bundle ID filter")
    eval_parser.add_argument("--min-samples", type=int, default=30, help="Minimum sample size required")

    args = parser.parse_args()

    if not check_database_health():
        print("Database is not accessible. Please ensure PostgreSQL is running.", file=sys.stderr)
        sys.exit(1)

    db = SessionLocal()
    try:
        if args.command == "record":
            outcome = record_loan_outcome(
                db=db,
                assessment_id=args.assessment_id,
                maturity_months=args.maturity,
                performance_status=args.status,
                days_past_due=args.dpd,
                loss_given_default=args.lgd,
            )
            print(f"Successfully recorded outcome for {args.assessment_id} (default={outcome.realized_default})")

        elif args.command == "batch":
            path = Path(args.file)
            if not path.exists():
                print(f"File {path} not found.", file=sys.stderr)
                sys.exit(1)

            if path.suffix == ".json":
                data = json.loads(path.read_text())
                df = pd.DataFrame(data)
            else:
                df = pd.read_csv(path)

            success_count = 0
            for _, row in df.iterrows():
                try:
                    record_loan_outcome(
                        db=db,
                        assessment_id=str(row["assessment_id"]),
                        maturity_months=int(row.get("maturity_months", 12)),
                        performance_status=str(row["performance_status"]),
                        days_past_due=int(row.get("days_past_due", 0)),
                        loss_given_default=float(row["loss_given_default"]) if pd.notna(row.get("loss_given_default")) else None,
                    )
                    success_count += 1
                except Exception as e:
                    print(f"Skipping row for {row.get('assessment_id')}: {e}", file=sys.stderr)

            print(f"Successfully ingested {success_count} / {len(df)} outcomes.")

        elif args.command == "evaluate":
            drift = compute_realized_drift(
                db=db,
                min_sample_size=args.min_samples,
                bundle_id=args.bundle_id,
            )
            print(json.dumps(drift, indent=2))

        else:
            parser.print_help()
    finally:
        db.close()


if __name__ == "__main__":
    main()
