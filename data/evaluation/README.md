# Frozen Evaluation Benchmark Dataset

## 1. Overview & Regulatory Purpose

This directory contains the frozen, versioned held-out evaluation benchmark dataset (`test_benchmark.csv.gz`) used by the **Phase 9 Production MLOps and Model Promotion Lifecycle**.

In accordance with Model Risk Management (MRM) standards (SR 11-7 / OCC 2011-12) and production MLOps best practices, candidate model promotion decisions must be evaluated against an immutable, reproducible, and fully isolated benchmark partition to verify:
1. **Data Schema & Boundary Consistency** (Gate 1)
2. **Discriminative Performance & Rank-Ordering** (Gate 2: ROC-AUC $\ge 0.6800$, PR-AUC $\ge 0.1550$)
3. **Probability Calibration Fidelity** (Gate 3: Brier $\le 0.0730$, Ratio $\in [0.90, 1.10]$, ECE $\le 0.0060$)
4. **Operational Robustness & Reliability** (Gate 4: 8 deterministic edge-case benchmarks, segment CR $< 1.35$)
5. **Fair Lending & Adverse Impact Screening** (Gate 5: Four-Fifths / 80% Rule screening heuristics with minimum sample size guards)

---

## 2. Dataset Provenance & Integrity

| Metadata Field | Value |
|---|---|
| **Benchmark File** | `data/evaluation/test_benchmark.csv.gz` |
| **File Format** | Gzip-compressed CSV (`.csv.gz`) |
| **File Size** | ~1.81 MB (1,899,720 bytes) |
| **SHA-256 Hash** | `bae2622e03e2be8a9d3c438a9b9c632f8e57cf8feed55e928da34f052e5e3dd9` |
| **Source Dataset** | Home Credit Default Risk (`application_train.csv`, 307,511 total records) |
| **Split Function** | `src.train.make_splits(full_df, train_size=0.70, val_size=0.15, test_size=0.15, random_seed=42)` |
| **Stratification** | Target column `TARGET` |
| **Partition** | Exact held-out Test split (15% split) |
| **Total Applicants (N)** | **46,127** |
| **Target Default Count** | **3,701** (Observed Default Rate: 8.0235%) |
| **Total Column Count** | **57** |

---

## 3. Schema & Column Specifications

The benchmark dataset retains only the exact columns required for model evaluation, prediction pipelines, and fairness auditing:

1. **Identifier & Ground Truth (2 columns)**:
   - `SK_ID_CURR`: Unique applicant loan application identifier.
   - `TARGET`: Realized default indicator (`0` = non-default, `1` = default).

2. **Model Feature Inputs (50 columns)**:
   - Full set of raw features required by the production preprocessing and XGBoost champion pipeline (`AMT_INCOME_TOTAL`, `AMT_CREDIT`, `AMT_ANNUITY`, `AMT_GOODS_PRICE`, `EXT_SOURCE_1`, `EXT_SOURCE_2`, `EXT_SOURCE_3`, `DAYS_EMPLOYED`, `NAME_CONTRACT_TYPE`, etc.).

3. **Protected Demographic & Covariate Attributes (5 columns)**:
   - Required by Gate 5 (`FairnessAuditEngine`) for non-causal adverse impact screening across demographic slices:
     - `CODE_GENDER` (Gender cohorts)
     - `DAYS_BIRTH` (Age cohorts / decade bins)
     - `NAME_EDUCATION_TYPE` (Educational attainment cohorts)
     - `NAME_FAMILY_STATUS` (Marital / family status cohorts)
     - `REGION_RATING_CLIENT` (Regional credit ratings)

---

## 4. Leakage Prevention & Reproducibility Guarantee

- **Zero Data Contamination**: The 46,127 applicants in this benchmark were strictly sequestered prior to any feature transformer fitting, model training (`N=215,257`), or probability calibrator training (`N=46,127`).
- **Deterministic Partitioning**: The population is identical to the test split utilized across all Phase 1–8 offline validation experiments. No re-sampling, re-shuffling, or row subsetting has been performed.
- **Self-Contained CI/CD**: Storing the evaluation split in compressed format enables headless continuous integration (CI) runners to execute all 5 production promotion gates without requiring access to the uncommitted 166 MB raw source dataset.\n