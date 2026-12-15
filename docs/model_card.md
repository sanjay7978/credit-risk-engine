# Model Card — Explainable Credit Risk & Loan Default Decision Engine

This document provides standardized model governance and card documentation for the **Explainable Credit Risk & Loan Default Decision Engine** in compliance with Model Risk Management (MRM / SR 11-7) principles.

---

## 1. Model Overview

- **Model Identifier**: `xgboost_calibrated_v1`
- **Model Type**: Gradient Boosted Decision Trees (`XGBoostClassifier`) coupled with post-hoc parametric sigmoid probability calibration (Platt Scaling via `LogisticRegression`).
- **Feature Pipeline Version**: `phase1_features_v1`
- **Calibration Version**: `platt_scaling_validation_v1`
- **Policy Version**: `illustrative_policy_v2`
- **Audit Persistence**: PostgreSQL Immutable Application Audit Table (`assessment_audit`)
- **Release Phase**: Phase 5 (Governance, Persistence & Audit Logging)

### Primary Intended Use
The decision engine is intended for **origination-time credit risk assessment** of retail loan applicants. It provides:
1. **Calibrated Default Probability ($PD \in [0, 1]$)**: Estimating true default frequency.
2. **Local Interpretability**: TreeSHAP feature attributions mapped to human-readable adverse action and positive attribution reason codes.
3. **Illustrative Decisioning**: Three-tier risk segmentation (`LOW`, `MEDIUM`, `HIGH`) mapped to policy actions (`APPROVE`, `MANUAL_REVIEW`, `REJECT`).

### Out-of-Scope & Prohibited Uses
- **Commercial & Corporate Underwriting**: This model is trained solely on individual consumer loan applicants; it cannot evaluate commercial entities, corporate balance sheets, or syndicated debt.
- **Post-Origination Collection Scoring**: Not calibrated for delinquency workout or recovery prioritization.
- **Sole Autonomous Adverse Action**: Rejections should be accompanied by compliance review and verified adverse action notices; the model's reason codes describe statistical associations, not definitive causal bars.
- **Direct Demographic Decisions**: Direct demographic fields are strictly excluded from the production feature pipeline.

---

## 2. Dataset & Splitting Methodology

- **Source Dataset**: Home Credit Default Risk benchmark dataset (`application_train.csv`, N=307,511).
- **Target Definition (`TARGET`)**:
  - `1`: Applicant experienced default or serious delinquency (e.g., 90+ days past due).
  - `0`: Applicant repaid without default.
- **Base Default Rate**: **8.07%** (reflecting severe real-world credit class imbalance: 282,686 non-defaulters vs. 24,825 defaulters).
- **Partitioning Strategy**:
  - **Stratified Split**: 70% Train (N=215,257), 15% Validation (N=46,127), 15% Test (N=46,127).
  - **Random Seed**: `42`.
  - **Strict Partition Isolation**: Preprocessing medians, categorical encoders, and Platt calibrators were fit exclusively on their designated partitions. The test set was touched strictly once for final model evaluation.

---

## 3. Feature Engineering & Leakage Controls

### Protected & Leakage Exclusions
- **Demographic Exclusions**: `DAYS_BIRTH`, gender, education, and marital status are intentionally excluded from the production input feature matrix to guard against direct disparate treatment and demographic bias.
- **Post-Origination Exclusions**: Credit bureau debt collection records, delinquency days during loan tenure, and recovery balances are excluded to prevent target leakage.

### Engineered Application Ratios
- `credit_to_income`: Total credit amount relative to annual income.
- `annuity_to_income`: Monthly repayment (`AMT_ANNUITY`) relative to annual income (debt-service ratio proxy).
- `goods_to_credit`: Ratio of goods price to financed credit amount.
- `employment_years`: Transformed employment duration, safely handling the `365243` days pensioner/unemployed sentinel value.
- `employment_missing`: Indicator flag for applicants missing employment records.
- `children_to_family`: Dependency ratio within the household.

---

## 4. Benchmark Performance Metrics

Evaluated on the isolated, untouched test set (N=46,127, 3,724 defaults):

| Metric | Candidate XGBoost | Baseline / Notes |
| :--- | :--- | :--- |
| **ROC-AUC** | **0.6813** | Evaluates ranking discrimination across all thresholds |
| **PR-AUC** | **0.1607** | High relevance under severe 8.07% class imbalance |
| **KS Statistic** | **0.2636** | Maximum separation between defaulter and non-defaulter CDFs |
| **Raw Brier Score** | 0.2186 | Pre-calibration mean squared probability error |
| **Calibrated Brier Score** | **0.0716** | **67.2% reduction** in probabilistic error via Platt Scaling |

---

## 5. Probability Calibration (Platt Scaling)

Raw gradient boosting scores represent uncalibrated margin-ranking values that often over-forecast risk in low-density probability regions. 
- **Method**: Logistic calibration (`LogisticRegression`) fit on out-of-fold validation probabilities.
- **Result**: Predicted probabilities accurately track empirical event rates across all deciles.
- **Brier Score Reduction**: From `0.2186` down to `0.0716`.

---

## 6. TreeSHAP Attribution & Non-Causal Reason Codes

- **Attribution Method**: TreeSHAP (`shap.TreeExplainer`) computed in probability/margin space.
- **Top Attributions**: Sorted by absolute SHAP magnitude. Features are tagged with direction (`increases_risk` or `decreases_risk`) and mapped to regulatory-compliant reason codes.
- **Causal Disclaimer**: TreeSHAP quantifies how feature values shift the model's prediction relative to the population baseline across decision tree splits. These attributions describe **observational statistical associations** and do **not** imply that intervening or modifying that specific attribute will causally guarantee an improved credit outcome.

---

## 7. Decision Policy & Governance Thresholds

The engine deploys an illustrative three-tier policy framework:

| Calibrated PD Range | Risk Tier | Action | Operational Protocol |
| :--- | :--- | :--- | :--- |
| **$PD \le 0.10$** | `LOW` | **`APPROVE`** | Straight-through automated loan origination |
| **$0.10 < PD \le 0.20$** | `MEDIUM` | **`MANUAL_REVIEW`** | Second-look underwriter inspection & income verification |
| **$PD > 0.20$** | `HIGH` | **`REJECT`** | Automated decline with top TreeSHAP adverse action reason codes |

> [!NOTE]
> Policy thresholds ($0.10$ and $0.20$) are illustrative settings established for framework demonstration and cost-tradeoff evaluation. Lenders deploying this engine must calibrate thresholds against their institutional loss provisions, capital requirements, and risk appetite.

---

## 8. Demographic Fairness & Disparate Impact (Phase 5)

An empirical fairness analysis was conducted on the validation split across age cohorts derived from `DAYS_BIRTH` under the EEOC 80% (Four-Fifths) selection rule:

| Age Cohort | Share | Mean PD | Default Rate | Approval Rate | 80% Rule Selection Ratio | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **< 25** | 4.1% | 11.71% | 11.88% | 47.9% | **0.660** | ⚠️ Adverse Impact (< 0.80) |
| **25–34** | 23.5% | 10.01% | 10.65% | 59.7% | **0.823** |  PASS |
| **35–49** *(Ref)* | 38.8% | 8.12% | 8.23% | 72.5% | **1.000** |  Reference Cohort |
| **50–64** | 31.1% | 6.35% | 5.82% | 86.5% | **1.193** |  PASS |
| **65+** | 2.6% | 4.65% | 3.36% | 98.2% | **1.355** |  PASS |

### Governance Recommendations
- The disparity in selection rates for applicants under 25 mirrors the higher base-rate historical default risk in this demographic segment (11.88% vs. 8.07% population average).
- **Mitigation Protocol**: Lenders should route borderline under-25 applicants to a specialized second-look underwriter queue rather than outright automated decline.

---

## 9. Data Drift & Production Monitoring

Production scoring utilizes Population Stability Index (PSI) to detect data and feature distribution shift:
- **`PSI < 0.10`**: Stable; no action required.
- **`0.10 ≤ PSI < 0.25`**: Moderate drift; log warning and schedule model inspection.
- **`PSI ≥ 0.25`**: Significant distribution shift; trigger emergency governance review and recalibration.

---

## 10. Audit Logging & System Persistence (Phase 5)

- **Storage Engine**: PostgreSQL (Docker container `credit_risk_postgres`, mapped port `5433`).
- **Schema**: `assessment_audit` table tracking:
  - `assessment_id` (UUID4)
  - `created_at` (UTC timestamp)
  - `applicant_data` (JSONB input snapshot)
  - `raw_probability`, `calibrated_pd`, `risk_category`, `decision`
  - `reason_codes` (JSONB TreeSHAP attributions)
  - `model_version`, `calibration_version`, `feature_pipeline_version`, `policy_version`
- **Immutability**: a database trigger rejects any `UPDATE` or `DELETE` of an `assessment_audit` row, and the foreign keys from reviews, counteroffers, letters and shadow scores are `ON DELETE RESTRICT`. Guided-tour cases are stored with `source='tour'` and excluded from aggregates.
- **Fail-Safe Integrity Policy**: If PostgreSQL audit persistence fails, the API raises an HTTP 503 error, preventing untracked credit decisions from being issued.

### Advisory PD range

Each recorded assessment also stores a plausible PD range and a band-ambiguity flag (`src/uncertainty.py`, evidence in `reports/uncertainty/UNCERTAINTY_REPORT.md`). The range combines a Venn-Abers calibration interval, fitted on the validation split, with a re-score at ±1% on income, credit amount, annuity and goods price. It never changes the PD, the risk category or the decision. On the test split 12.1% of applications are flagged, and the flag is far more common in the manual-review (35.7%) and reject (52.1%) bands than for approvals (2.8%). The range covers the calibration and small errors in those four amounts; it does not cover risk the model cannot see, errors in other inputs, or a changed population.

---

## 11. Known Limitations & Regulatory Disclaimers

1. **Stationarity Assumption**: Model assumes economic conditions reflect the historical training dataset. Macroeconomic shocks (inflation spikes, interest rate changes) may alter default rates without immediately shifting applicant input features.
2. **Synthetic / Public Data Source**: Model was developed on the public Kaggle Home Credit dataset; results should not be treated as production-ready for a regulated depositary institution without domain adaptation.
3. **Decision stability**: the PD is a point estimate. The advisory range shows it moves by more than a point for many cases near a threshold under a 1% change in reported amounts; treat a decision near a threshold as less certain than its band suggests.
4. **Legal Notice**: This Model Card and the accompanying fairness evaluations are engineering diagnostics and do not constitute formal legal counsel or certification under ECOA, FCRA, or CFPB fair lending regulations.
