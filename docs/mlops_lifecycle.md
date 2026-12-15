# Production MLOps & Model Lifecycle Architecture (Phase 9)

## Executive Summary

Phase 9 establishes an enterprise-grade, lightweight, and auditable MLOps lifecycle framework for the **Explainable Credit Risk & Loan Default Decision Engine**. 

Designed to operate with **zero external heavyweight platform dependencies** (no MLflow, Airflow, Kubernetes, Kafka, Celery, or Redis), Phase 9 leverages PostgreSQL as the sole transactional source of truth, combined with an immutable filesystem bundle store.

---

## 1. Immutable Model Packaging & Integrity Verification

Each production-ready model artifact is packaged as a standalone, self-contained directory containing all serialized objects, configuration dataclasses, and cryptographic manifest metadata:

```text
models/bundles/champion-v1.0.0/
├── model.joblib                  # Serialized XGBoost model
├── preprocessor.joblib           # Fitted scikit-learn ColumnTransformer
├── calibrator.joblib             # Fitted Platt Calibrator (LogisticRegression)
├── ood_detector.joblib           # IsolationForest out-of-distribution safeguard
├── bundle_manifest.json          # Manifest with versioning, feature list, and canonical hash
```

### Non-Circular SHA-256 Checksum Algorithm

To prevent circular dependency errors where computing the bundle hash depends on a file that contains the bundle hash, Phase 9 utilizes a two-tier non-circular hashing mechanism:

```text
[Disk Artifacts] (model, preprocessor, calibrator, ood_detector)
       ↓
SHA-256 per artifact stored in manifest dict
       ↓
Manifest dictionary WITHOUT "bundle_hash" key
       ↓
Canonical JSON serialization (sort_keys=True, separators=(",", ":"))
       ↓
SHA-256 Digest → bundle_hash
       ↓
Final bundle_manifest.json written with "bundle_hash"
```

On loading via `ModelBundle.load(bundle_dir, verify=True)`:
1. Every individual artifact hash is recomputed and compared against the manifest.
2. The canonical manifest is reconstructed without `bundle_hash` and hashed.
3. If any file or metadata field is modified by even 1 bit, a `ModelIntegrityError` is raised immediately.

---

## 2. Decoupled 4-Dimension Version Provenance

In financial risk systems, business policy adjustments must be decoupled from ML model retraining or calibration updates. Phase 9 tracks 4 distinct version dimensions:

| Dimension | Scope | Identifier in Champion |
| :--- | :--- | :--- |
| `model_version` | XGBoost hyperparameter training & weights | `v1.0.0` |
| `calibration_version` | Platt scaling parameters & mapping function | `platt_v1.0.0` |
| `feature_pipeline_version` | Schema, imputation, and feature engineering | `features_v1.0.0` |
| `policy_version` | PD thresholds (`0.05`, `0.12`), risk tiers, rules | `illustrative_policy_v2` |

---

## 3. PostgreSQL Model Registry State Machine

PostgreSQL serves as the authoritative state machine through the `model_registry` table, governed by an immutable `model_lifecycle_events` audit trail.

### Lifecycle States

```text
[ candidate ] ──( 5 Quality Gates Pass )──> [ champion ] ──( Superseded )──> [ archived ]
      │                                            │
      └──( Quality Gate Failure )──> [ rejected ]   └──( Degradation Rollback )──> [ rolled_back ]
```

### Single-Champion Invariant

The registry strictly enforces that **only one model bundle can be active champion at any given time**. This is guaranteed at both the database and application levels:
- **Database**: PostgreSQL partial unique index:
  ```sql
  CREATE UNIQUE INDEX uq_active_champion ON model_registry (is_active_champion) WHERE is_active_champion = true;
  ```
- **Application**: Atomic two-phase promotion:
  1. Set active champion `is_active_champion = False`, `status = "archived"`.
  2. Flush update to database session.
  3. Set candidate `is_active_champion = True`, `status = "champion"`.
  4. Log `promoted_champion` and `demoted` lifecycle events, then commit.

### Emergency Rollback

The rollback mechanism restores a prior verified champion in the registry:
```bash
python scripts/promote_model.py rollback --reason "Realized default rate spike detected in v1.1.0 cohort"
```

Promote and rollback (the CLI and `POST /mlops/promote`, `/mlops/rollback`) are registry bookkeeping: they record which bundle is the registry champion and log the lifecycle event, but they do not change what serves. The serving bundle is set by `CHAMPION_BUNDLE_DIR` and takes effect after a restart. The `/mlops` write routes need the `X-Admin-Token` header (`ADMIN_TOKEN`).

---

## 4. Five Production Promotion Quality Gates

Before any candidate bundle can be promoted to `champion`, it must pass all 5 gates evaluated by `PromotionQualityGateEngine`:

1. **Data / Schema Quality Gate**:
   - 23 numerical feature boundaries tested (minimum positive income, zero annuity, sentinel days, etc.). Zero boundary failures permitted.
   - All 55 expected feature columns must exist.
2. **Discrimination Performance Gate**:
   - Full Test Set ROC-AUC $\ge 0.6800$ (Observed Champion: `0.6813`).
   - Full Test Set PR-AUC $\ge 0.1550$ (Observed Champion: `0.1607`).
3. **Calibration Quality Gate**:
   - Brier Score $\le 0.0730$ (Observed Champion: `0.0716`).
   - Calibration Ratio (Mean Pred PD / Obs Rate) in $[0.90, 1.10]$ (Observed: `0.9932`).
   - Expected Calibration Error (ECE) $\le 0.0060$ on test set (Observed: `0.0037`).
4. **Robustness & Operational Reliability Gate**:
   - 8 deterministic edge-case benchmarks execute cleanly without crashing (Ultra-Prime, Deep Subprime, Pensioner Sentinel, High-DTI, Thin Bureau, etc.).
   - Max segment concentration ratio (CR) across key segments $< 1.35$ (Observed: `1.1997`).
5. **Fairness & Bias Screening Gate**:
   - Evaluates Adverse Impact Ratio (AIR) across protected demographic cohorts.
   - Cohorts with AIR $< 0.80$ trigger screening review flags.
   - Subgroups with $N < 100$ or $E < 10$ are guarded as `INSUFFICIENT_SAMPLE` and do not fail the gate.

---

## 5. Delayed Outcome Tracking & Credit Mapping Chain

Credit default labels mature over 6, 12, 24, or 36 months. Phase 9 records mature loan performance in `loan_outcomes` and links directly to `assessment_audit.assessment_id`.

### Repayment Mapping Chain

| Performance Status | Days Past Due | Realized Default ($Y$) | Statistical Status |
| :--- | :--- | :---: | :--- |
| `paid_off` | 0 | **0** | Uncensored (Non-Default) |
| `settled` | 0–89 | **0** | Uncensored (Non-Default) |
| `dpd_90_plus` | $\ge 90$ | **1** | Uncensored (Default) |
| `charge_off` | Any | **1** | Uncensored (Default) |
| Any Status | $\ge 90$ DPD | **1** | **90+ DPD Override Rule** |
| `current` | 0 | **None** | Censored / Pending Maturity |
| `dpd_30` | 1–59 | **None** | Censored / Delinquent (<90 DPD) |
| `dpd_60` | 60–89 | **None** | Censored / Delinquent (<90 DPD) |

### Realized Drift & Alerting Policy

The drift monitoring engine computes empirical Brier score, ROC-AUC, and calibration ratio on mature cohorts ($N \ge 30$):

- **CRITICAL ALERT**: Brier score $> 0.1200$, Calibration Ratio $< 0.70$ or $> 1.40$, or ROC-AUC $< 0.6500$.
- **WARNING ALERT**: Brier score $> 0.0850$, Calibration Ratio $< 0.85$ or $> 1.20$, or ROC-AUC $< 0.6800$.
- **INFO**: All metrics within nominal operating parameters.

---

## 6. Operational Probes & Health API

The service exposes separated operational probes:

- **`/liveness`**: Returns `200 {"status": "alive"}` indicating the FastAPI process is responsive.
- **`/readiness`**: Returns `200` only if:
  1. PostgreSQL database connectivity is active (`check_database_health() == True`).
  2. The active champion model bundle exists on disk and passes cryptographic hash verification.
  Returns `503` if either component fails.
- **`/health`**: Backward-compatible alias returning `200 {"status": "ok"}`.

---

## 7. Operator CLI Reference

### Model Promotion & Quality Gates
```bash
# Evaluate quality gates on candidate bundle without promoting
python scripts/promote_model.py evaluate --bundle-path models/bundles/champion-v1.0.0

# Record a candidate bundle as the registry champion (registry bookkeeping; it does not change what serves)
python scripts/promote_model.py promote --bundle-path models/bundles/champion-v1.0.0 --reason "Phase 9 champion signoff"

# Rollback active champion to previous verified model
python scripts/promote_model.py rollback --reason "Automated performance guard rollback"

# Inspect registry champion and recent lifecycle events
python scripts/promote_model.py status
```

### Loan Outcomes & Drift Ingestion
```bash
# Record single mature loan outcome
python scripts/record_loan_outcomes.py record --assessment-id <UUID> --status paid_off --maturity 12

# Batch ingest repayment outcomes from CSV
python scripts/record_loan_outcomes.py batch --file data/mature_outcomes_q3.csv

# Evaluate realized calibration and performance drift
python scripts/record_loan_outcomes.py evaluate --min-samples 30
```

---

## 8. Reproducibility & Environment Control

> **Standard Formulation**:
> Environment-controlled reproducibility is achieved using the same dataset, code commit, configuration, dependency versions, and model artifacts. Cross-platform floating-point bit-level identity across differing CPU architectures (e.g., ARM64 vs. x86_64) is not claimed.
