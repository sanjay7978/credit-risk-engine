"""Train the challenger model: the v1 application features plus credit history.

Same 70/15/15 split and seed as v1 (src/train.make_splits), so the test comparison is
like-for-like on the same 46,127 held-out applications. History comes from the Home Credit
history tables (src/history.py), read from data/raw (gitignored). The champion is unchanged.

- 20% of training rows have their whole history masked, so the model also scores applicants
  whose history is not provided (it learns "not provided" as its own state).
- Monotonic constraints on domain-sound features only (worse repayment history can never
  lower the PD; longer employment can never raise it). A constrained and an unconstrained
  variant are compared on validation; constraints are kept unless they cost > 0.005 AUC.
- A small depth search with early stopping on validation; Platt calibration on validation.
- Writes aggregates only: reports/challenger/{metrics.json,REPORT.md} and the packed bundle
  models/bundles/challenger-v2.0.0. The v2 benchmark (held-out rows + history) used for the
  promotion gates stays in data/processed (gitignored).

    PYTHONPATH=. python scripts/train_challenger.py
"""

from __future__ import annotations

import argparse
import json
import time
import zipfile
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from xgboost import XGBClassifier

from src.calibration import PlattCalibrator
from src.evaluate import evaluate_probabilities
from src.explain import transformed_feature_names
from src.features import FEATURE_PIPELINE_V2, build_features_v2
from src.fairness import compute_binned_ece
from src.history import HISTORY_BY_NAME, HISTORY_COLUMNS, attach_history, load_history_table
from src.mlops.bundle import ModelBundle
from src.preprocessing import build_tree_preprocessor, infer_feature_types
from src.train import RANDOM_SEED, _positive_weight, make_splits
from src.validation import TARGET_COLUMN, validate_application_data

BUNDLE_ID = "challenger-v2.0.0"
MASK_SHARE = 0.20
DEPTHS = (4, 5, 6)
MAX_CONSTRAINT_COST = 0.005
# Application feature with a domain-sound direction (longer employment cannot raise risk).
APPLICATION_DIRECTIONS = {"employment_years": -1}


def load_applications(zip_path: Path) -> pd.DataFrame:
    with zipfile.ZipFile(zip_path) as archive, archive.open("application_train.csv") as handle:
        data = pd.read_csv(handle)
    validate_application_data(data, require_target=True)
    return data


def mask_history(frame: pd.DataFrame, share: float, seed: int) -> pd.DataFrame:
    """Blank the whole history for a random share of rows ("not provided")."""
    out = frame.copy()
    rows = np.random.default_rng(seed).random(len(out)) < share
    out.loc[rows, HISTORY_COLUMNS] = np.nan
    return out


def constraint_vector(names: list[str], use: bool) -> tuple[int, ...]:
    directions = {**APPLICATION_DIRECTIONS, **{f.name: f.direction for f in HISTORY_BY_NAME.values()}}
    return tuple((directions.get(name, 0) if use else 0) for name in names)


def model_for(depth: int, scale_pos_weight: float, constraints: tuple[int, ...]) -> XGBClassifier:
    return XGBClassifier(
        objective="binary:logistic", eval_metric="auc", n_estimators=2000, early_stopping_rounds=60,
        max_depth=depth, learning_rate=0.05, min_child_weight=5, subsample=0.8, colsample_bytree=0.8,
        reg_lambda=1.0, scale_pos_weight=scale_pos_weight, random_state=RANDOM_SEED, n_jobs=-1,
        tree_method="hist", monotone_constraints=constraints,
    )


def summary(y, pd_values) -> dict:
    m = evaluate_probabilities(y, pd_values)
    return {
        "roc_auc": round(m["roc_auc"], 4),
        "pr_auc": round(m["pr_auc"], 4),
        "ks": round(m["ks_statistic"], 4),
        "brier": round(m["brier_score"], 4),
        "ece": round(float(compute_binned_ece(np.asarray(y), np.asarray(pd_values))), 4),
        "mean_pd": round(float(np.mean(pd_values)), 4),
        "observed_rate": round(float(np.mean(y)), 4),
        "rows": int(len(y)),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--zip", default="data/raw/home-credit-default-risk.zip")
    parser.add_argument("--champion", default="models/bundles/champion-v1.0.0")
    parser.add_argument("--out-bundle", default=f"models/bundles/{BUNDLE_ID}")
    parser.add_argument("--reports", default="reports/challenger")
    args = parser.parse_args()
    started = time.time()
    reports = Path(args.reports)
    reports.mkdir(parents=True, exist_ok=True)
    work = Path("data/processed/challenger")  # intermediate artifacts, gitignored
    work.mkdir(parents=True, exist_ok=True)

    raw = load_applications(Path(args.zip))
    history = load_history_table(args.zip)
    train_raw, validation_raw, test_raw = make_splits(raw)
    train_h, validation_h, test_h = (attach_history(f, history) for f in (train_raw, validation_raw, test_raw))
    train_h = mask_history(train_h, MASK_SHARE, RANDOM_SEED)
    print(f"splits: train {len(train_h):,} / validation {len(validation_h):,} / test {len(test_h):,}")

    x_train = build_features_v2(train_h)
    x_val = build_features_v2(validation_h).reindex(columns=x_train.columns)
    x_test = build_features_v2(test_h).reindex(columns=x_train.columns)
    y_train, y_val, y_test = (f[TARGET_COLUMN] for f in (train_h, validation_h, test_h))
    numeric, categorical = infer_feature_types(x_train)
    preprocessor = build_tree_preprocessor(numeric, categorical)
    m_train = preprocessor.fit_transform(x_train)
    m_val, m_test = preprocessor.transform(x_val), preprocessor.transform(x_test)
    names = transformed_feature_names(preprocessor)
    weight = _positive_weight(y_train)

    search = []
    fitted = {}
    for constrained in (True, False):
        for depth in DEPTHS:
            t = time.time()
            model = model_for(depth, weight, constraint_vector(names, constrained))
            model.fit(m_train, y_train, eval_set=[(m_val, y_val)], verbose=False)
            auc = float(evaluate_probabilities(y_val, model.predict_proba(m_val)[:, 1])["roc_auc"])
            search.append({"constrained": constrained, "max_depth": depth, "best_iteration": int(model.best_iteration), "validation_roc_auc": round(auc, 4), "seconds": round(time.time() - t, 1)})
            fitted[(constrained, depth)] = (model, auc)
            print(f"  constrained={constrained} depth={depth}: validation AUC {auc:.4f} at {model.best_iteration} trees ({time.time() - t:.0f}s)")

    best_c = max((k for k in fitted if k[0]), key=lambda k: fitted[k][1])
    best_u = max((k for k in fitted if not k[0]), key=lambda k: fitted[k][1])
    cost = fitted[best_u][1] - fitted[best_c][1]
    chosen = best_c if cost <= MAX_CONSTRAINT_COST else best_u
    model = fitted[chosen][0]
    print(f"chosen: constrained={chosen[0]} depth={chosen[1]} (constraint cost on validation AUC: {cost:+.4f})")

    raw_val = model.predict_proba(m_val)[:, 1]
    calibrator = PlattCalibrator.fit(raw_val, y_val)
    raw_test = model.predict_proba(m_test)[:, 1]
    pd_test = calibrator.predict_proba(raw_test)
    x_test_masked = build_features_v2(mask_history(test_h, 1.0, RANDOM_SEED)).reindex(columns=x_train.columns)
    pd_test_masked = calibrator.predict_proba(model.predict_proba(preprocessor.transform(x_test_masked))[:, 1])

    champion = ModelBundle.load(args.champion)
    pd_champion = champion.predict_calibrated_pd(test_raw)
    has_bureau = test_h["bureau_loans"].gt(0).to_numpy()

    metrics = {
        "bundle_id": BUNDLE_ID,
        "feature_pipeline_version": FEATURE_PIPELINE_V2,
        "test_split": "same 46,127 held-out applications as v1 (src/train.make_splits, seed 42)",
        "champion_v1": summary(y_test, pd_champion),
        "challenger_v2_with_history": summary(y_test, pd_test),
        "challenger_v2_history_not_provided": summary(y_test, pd_test_masked),
        "subgroup_with_bureau_history": {
            "champion_v1": summary(y_test[has_bureau], pd_champion[has_bureau]),
            "challenger_v2": summary(y_test[has_bureau], pd_test[has_bureau]),
        },
        "training": {
            "rows": int(len(x_train)), "history_masked_share": MASK_SHARE, "features": int(x_train.shape[1]),
            "history_features": HISTORY_COLUMNS, "constrained": bool(chosen[0]), "max_depth": int(chosen[1]),
            "trees": int(model.best_iteration) + 1, "constraint_cost_validation_auc": round(cost, 4),
            "monotone_constraints": {n: d for n, d in zip(names, constraint_vector(names, chosen[0])) if d},
            "search": search, "seconds": round(time.time() - started, 1),
        },
    }
    (reports / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n")

    # Pack the bundle (champion's OOD detector: it checks the application fields).
    model.set_params(early_stopping_rounds=None)
    joblib.dump(model, work / "model.joblib")
    joblib.dump(preprocessor, work / "preprocessor.joblib")
    joblib.dump(calibrator, work / "calibrator.joblib")
    (work / "training_metadata.json").write_text(json.dumps(metrics["training"], indent=2) + "\n")
    bundle = ModelBundle.pack(
        output_bundle_dir=args.out_bundle,
        model_path=work / "model.joblib",
        preprocessor_path=work / "preprocessor.joblib",
        calibrator_path=work / "calibrator.joblib",
        ood_detector_path=Path(args.champion) / "ood_detector.joblib",
        bundle_id=BUNDLE_ID,
        model_version="xgboost_history_v2",
        calibration_version="platt_v2.0.0",
        feature_pipeline_version=FEATURE_PIPELINE_V2,
        policy_version=champion.policy_version,
        feature_columns=list(x_train.columns),
        training_metadata_path=work / "training_metadata.json",
        evaluation_metrics_path=reports / "metrics.json",
    )
    print(f"packed {bundle.bundle_id} ({bundle.bundle_hash[:12]}…)")

    # The v2 benchmark for the promotion gates: held-out rows plus history, never committed.
    benchmark = Path("data/processed/benchmark_v2.csv.gz")
    test_h.to_csv(benchmark, index=False)
    print(f"v2 benchmark written to {benchmark} (gitignored)")

    c, v, n = metrics["champion_v1"], metrics["challenger_v2_with_history"], metrics["challenger_v2_history_not_provided"]
    (reports / "REPORT.md").write_text(f"""# Challenger model ({BUNDLE_ID})

The v1 application features plus 15 credit-history summaries (`src/history.py`), trained on the same split as the champion and
evaluated on the same {c['rows']:,} untouched held-out applications. Aggregates only.

| Model | ROC-AUC | PR-AUC | KS | Brier | ECE | Mean PD (observed {c['observed_rate']:.2%}) |
|---|---:|---:|---:|---:|---:|---:|
| Champion v1 (application only) | {c['roc_auc']:.4f} | {c['pr_auc']:.4f} | {c['ks']:.4f} | {c['brier']:.4f} | {c['ece']:.4f} | {c['mean_pd']:.2%} |
| **Challenger v2, with history** | **{v['roc_auc']:.4f}** | **{v['pr_auc']:.4f}** | **{v['ks']:.4f}** | **{v['brier']:.4f}** | **{v['ece']:.4f}** | {v['mean_pd']:.2%} |
| Challenger v2, history not provided | {n['roc_auc']:.4f} | {n['pr_auc']:.4f} | {n['ks']:.4f} | {n['brier']:.4f} | {n['ece']:.4f} | {n['mean_pd']:.2%} |

- Monotonic constraints: {'kept' if chosen[0] else 'dropped'} (validation AUC cost {cost:+.4f}; kept unless it exceeds {MAX_CONSTRAINT_COST}).
- Depth {chosen[1]}, {metrics['training']['trees']} trees (early stopping on validation); Platt calibration on validation.
- 20% of training rows had their history masked, so the model also scores applications sent without history.
- `EXT_SOURCE_*` stays excluded (see `docs/leakage_analysis.md`).
""")
    print(json.dumps({k: metrics[k] for k in ("champion_v1", "challenger_v2_with_history", "challenger_v2_history_not_provided")}, indent=1))
    print(f"done in {time.time() - started:.0f}s")


if __name__ == "__main__":
    main()
