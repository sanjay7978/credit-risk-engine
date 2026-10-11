from __future__ import annotations
import sys
from pathlib import Path

repo_root = Path(__file__).resolve().parent.parent
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))
"""CLI tool for candidate model quality gate evaluation, promotion, and rollback."""


import argparse
import json
import sys
from pathlib import Path

import pandas as pd

from backend.database import SessionLocal, check_database_health
from src.mlops.bundle import ModelBundle, ModelIntegrityError
from src.mlops.gates import PromotionQualityGateEngine
from src.mlops.registry import ModelRegistryManager, RegistryError


def write_gate_summary(bundle: ModelBundle, gate_results: dict, benchmark: str | None, test_df: pd.DataFrame | None) -> Path:
    """Save the gate outcome beside the bundle: pass/fail and reasons only, never benchmark rows.

    The benchmark is built locally from the competition data and is not committed, so CI checks
    this summary (tied to the bundle hash) instead of re-running the gates.
    """
    import hashlib
    from datetime import datetime, timezone

    source = None
    if benchmark:
        digest = hashlib.sha256(Path(benchmark).read_bytes()).hexdigest()
        source = {"path": benchmark, "sha256": digest, "rows": int(len(test_df)) if test_df is not None else None}
    summary = {
        "bundle_id": bundle.bundle_id,
        "bundle_hash": bundle.bundle_hash,
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
        "benchmark": source,
        "all_passed": bool(gate_results["all_passed"]),
        "gates": {name: {"passed": bool(g["passed"]), "reasons": list(g.get("reasons", []))} for name, g in gate_results["gates"].items()},
    }
    out = Path(bundle.bundle_dir) / "gates_summary.json"
    out.write_text(json.dumps(summary, indent=2) + "\n")
    print(f"Wrote {out}")
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Production Model Lifecycle Promotion & Rollback CLI")
    subparsers = parser.add_subparsers(dest="command", help="Commands")

    # 1. Evaluate
    eval_parser = subparsers.add_parser("evaluate", help="Evaluate bundle against 5 promotion quality gates")
    eval_parser.add_argument("--bundle-path", required=True, help="Path to model bundle directory")
    eval_parser.add_argument("--sample-size", type=int, default=None, help="Optional sample size for fast evaluation")
    eval_parser.add_argument("--benchmark", default=None, help="Benchmark CSV to evaluate on (default: data/evaluation/test_benchmark.csv.gz, built locally)")
    eval_parser.add_argument("--write-summary", action="store_true", help="Write <bundle>/gates_summary.json (aggregate results only) for CI to verify")

    # 2. Promote
    promote_parser = subparsers.add_parser("promote", help="Promote a bundle to active champion")
    promote_parser.add_argument("--bundle-path", required=True, help="Path to model bundle directory")
    promote_parser.add_argument("--reason", required=True, help="Governance justification for promotion")
    promote_parser.add_argument("--actor", default="ci_automation", help="Actor initiating promotion")
    promote_parser.add_argument("--skip-gates", action="store_true", help="Bypass promotion quality gates (requires governance sign-off)")
    promote_parser.add_argument("--sample-size", type=int, default=None, help="Sample size for gate evaluation")

    # 3. Rollback
    rollback_parser = subparsers.add_parser("rollback", help="Rollback champion to prior or designated bundle")
    rollback_parser.add_argument("--target-bundle", default=None, help="Designated target bundle ID (default: most recent prior champion)")
    rollback_parser.add_argument("--reason", required=True, help="Reason for emergency or automated rollback")
    rollback_parser.add_argument("--actor", default="ops_engineer", help="Actor initiating rollback")

    # 4. Status
    subparsers.add_parser("status", help="Check active champion and recent lifecycle events")

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(1)

    if args.command in ["evaluate", "promote"]:
        bundle_path = Path(args.bundle_path)
        if not bundle_path.exists():
            print(f"Error: Bundle path '{bundle_path}' does not exist.", file=sys.stderr)
            sys.exit(1)

        try:
            bundle = ModelBundle.load(bundle_path)
        except ModelIntegrityError as e:
            print(f"Integrity Error: {e}", file=sys.stderr)
            sys.exit(1)

        # Gate Evaluation
        gate_results = None
        if args.command == "evaluate" or not getattr(args, "skip_gates", False):
            print(f"Running 5 Production Quality Gates on '{bundle.bundle_id}'...")
            engine = PromotionQualityGateEngine()

            test_df = None
            benchmark_arg = getattr(args, "benchmark", None)
            if benchmark_arg:
                test_df = pd.read_csv(benchmark_arg, nrows=args.sample_size)
                print(f"Using benchmark {benchmark_arg} ({len(test_df):,} rows)...")
            elif args.sample_size:
                print(f"Using test sample of {args.sample_size} rows...")
                benchmark_path = Path("data/evaluation/test_benchmark.csv.gz")
                raw_path = Path("data/raw/application_train.csv")
                if benchmark_path.exists():
                    test_df = pd.read_csv(benchmark_path, nrows=args.sample_size)
                elif raw_path.exists():
                    df = pd.read_csv(raw_path, nrows=args.sample_size * 2)
                    from src.train import make_splits
                    _, _, test_df = make_splits(df, random_seed=42)
                    test_df = test_df.iloc[:args.sample_size]
                else:
                    raise FileNotFoundError(
                        f"Neither promotion benchmark '{benchmark_path}' nor raw dataset '{raw_path}' found."
                    )

            if test_df is None:
                default_benchmark = Path("data/evaluation/test_benchmark.csv.gz")
                if default_benchmark.exists():
                    test_df = pd.read_csv(default_benchmark)
                    benchmark_arg = str(default_benchmark)
            gate_results = engine.evaluate_all_gates(bundle, test_df=test_df)
            print(json.dumps(gate_results, indent=2))
            if getattr(args, "write_summary", False):
                write_gate_summary(bundle, gate_results, benchmark_arg, test_df)

            if not gate_results["all_passed"]:
                print("\nFAILURE: One or more promotion quality gates failed.", file=sys.stderr)
                for name, g in gate_results["gates"].items():
                    if not g["passed"]:
                        print(f"  [FAIL] {name}: {g['reasons']}", file=sys.stderr)
                sys.exit(1)
            print("\nSUCCESS: All 5 promotion quality gates passed.")

        if args.command == "evaluate":
            sys.exit(0)

        # If promote command
        if not check_database_health():
            print("Database is offline. Model promotion requires active PostgreSQL registry.", file=sys.stderr)
            sys.exit(1)

        db = SessionLocal()
        try:
            manager = ModelRegistryManager(db=db)
            manager.register_candidate(bundle, registered_by=args.actor)
            promoted = manager.promote_to_champion(
                bundle_id=bundle.bundle_id,
                reason=args.reason,
                actor=args.actor,
                gate_results=gate_results,
            )
            print(f"\nSUCCESS: Bundle '{promoted.bundle_id}' is now active champion.")
            print(f"  Status: {promoted.status}")
            print(f"  Model Version: {promoted.model_version}")
            print(f"  Calibration Version: {promoted.calibration_version}")
            print(f"  Policy Version: {promoted.policy_version}")
            print(f"  Bundle Hash: {promoted.bundle_hash}")
        except RegistryError as e:
            print(f"Registry Error: {e}", file=sys.stderr)
            sys.exit(1)
        finally:
            db.close()

    elif args.command == "rollback":
        if not check_database_health():
            print("Database is offline. Model rollback requires active PostgreSQL registry.", file=sys.stderr)
            sys.exit(1)

        db = SessionLocal()
        try:
            manager = ModelRegistryManager(db=db)
            restored = manager.rollback_champion(
                target_bundle_id=args.target_bundle,
                reason=args.reason,
                actor=args.actor,
            )
            print(f"\nSUCCESS: Rollback complete. Restored champion: '{restored.bundle_id}'.")
            print(f"  Status: {restored.status}")
            print(f"  Model Version: {restored.model_version}")
            print(f"  Rollback Reason: {args.reason}")
        except RegistryError as e:
            print(f"Rollback Error: {e}", file=sys.stderr)
            sys.exit(1)
        finally:
            db.close()

    elif args.command == "status":
        if not check_database_health():
            print("Database is offline. Reading local filesystem bundle.")
            bundle_dir = Path("models/bundles/champion-v1.0.0")
            if bundle_dir.exists():
                b = ModelBundle.load(bundle_dir)
                print(f"Filesystem Champion Bundle: {b.bundle_id}")
                print(f"  Hash: {b.bundle_hash}")
                print(f"  Manifest: {json.dumps(b.manifest.get('version_metadata', {}), indent=2)}")
            sys.exit(0)

        db = SessionLocal()
        try:
            manager = ModelRegistryManager(db=db)
            champ = manager.get_champion()
            if not champ:
                print("No active champion in registry.")
            else:
                print(f"Active Champion: {champ.bundle_id}")
                print(f"  Status: {champ.status}")
                print(f"  Model Version: {champ.model_version}")
                print(f"  Calibration Version: {champ.calibration_version}")
                print(f"  Policy Version: {champ.policy_version}")
                print(f"  Bundle Hash: {champ.bundle_hash}")
                print(f"  Promoted At: {champ.promoted_at}")
                print(f"  Promotion Reason: {champ.promotion_reason}")

                history = manager.get_lifecycle_history(champ.bundle_id)
                print("\nRecent Lifecycle Events:")
                for ev in history[:5]:
                    print(f"  - [{ev.timestamp}] {ev.event_type} by {ev.actor} (details={ev.details})")
        finally:
            db.close()


if __name__ == "__main__":
    main()
