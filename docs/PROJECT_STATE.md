# Current State of the Project: Explainable Credit Risk & Loan Default Decision Engine

> **Document Version:** 1.0.0  
> **Repository Commit Reference:** `1833cb5` (main branch)  
> **Status Date:** September 2026  
> **Scope:** Comprehensive audit of actual source code, configurations, model artifacts, backend, frontend, test suites, and documentation.

---

## 1. Project Overview

### Project Name
**Explainable Credit Risk & Loan Default Decision Engine**

### Problem Being Solved
Traditional retail lending scoring systems often suffer from two major deficiencies:
1. **Black-box opacity:** Nonlinear statistical models (such as gradient boosted decision trees) produce risk scores without transparent, auditable attributions for credit underwriters and loan applicants.
2. **Miscalibrated probability outputs:** Machine learning algorithms optimized for discrimination (e.g. log-loss with class weighting or tree-depth constraints) produce raw scores that do not reflect true cohort default frequencies.

This project implements an end-to-end, leakage-safe machine learning system that estimates the **Probability of Default (PD)** at origination, adjusts raw scores via Platt calibration, calculates exact Shapley attributions via TreeSHAP, translates those attributions into human-readable non-causal reason codes, and routes applicants into governed business decision tiers (`APPROVE`, `MANUAL_REVIEW`, `REJECT`).

### Business Use Case
Retail credit risk underwriting for unsecured and cash personal loans at the exact moment of loan origination (application intake).

### Who Would Use the System
1. **Credit Underwriters & Risk Officers:** To review automated risk tiers, inspect calibrated default risk percentages, and examine model-derived contributing factors during manual review.
2. **Compliance & Audit Teams:** To audit lending decisions against frozen business policies and verify non-causal adverse reason codes provided to rejected applicants.
3. **ML Engineers & Model Risk Validators:** To monitor data and prediction drift, inspect Brier calibration reliability, and validate pipeline reproducibility.

### What the System Predicts
- **Primary Target:** `TARGET` (Binary: `1` = Default / loan delinquency event; `0` = Non-default / loan repaid according to contract).
- **Primary Statistical Quantity:** **Calibrated Probability of Default (PD)** $\in [0.0, 1.0]$: The empirical probability that an applicant with the given origination profile will default within the loan repayment window.

### What the Final Output Means
The final output is a structured decision assessment containing:
- **`calibrated_pd`:** The calibrated empirical default probability (e.g., `0.1543` $\to$ 15.43% risk).
- **`raw_probability`:** The uncalibrated candidate XGBoost model probability (e.g., `0.6587`).
- **`risk_category`:** The policy risk band (`LOW`, `MEDIUM`, `HIGH`).
- **`decision`:** The business recommendation (`APPROVE`, `MANUAL_REVIEW`, `REJECT`).
- **`reason_codes`:** Top model-derived positive attributions (Adverse Factors) and negative attributions (Protective Factors).
- **`policy` / `model_version`:** Traceable governance identifiers (`illustrative_policy_v2`, `xgboost_calibrated_v1`).

### What the Project is NOT
- **NOT an official credit bureau:** It does not compute or replace FICO, CIBIL, or Experian scores.
- **NOT an authorized banking production service:** Decision thresholds (`0.10`, `0.20`) and cost assumptions are illustrative simulations for portfolio demonstration.
- **NOT a real-time banking core:** It operates as a portfolio prototype and does not connect to live core banking ledgers or automated payment clearinghouses.

---

## 2. Current Project Workflow

The implemented end-to-end execution pipeline operates in a strictly sequential, leakage-safe flow:

```mermaid
flowchart TD
    A[Raw Applicant Input\nDict, Series, DataFrame, or JSON] --> B[Schema & Range Validation\nsrc/validation.py & backend/schemas.py]
    B --> C[Feature Construction\nsrc/features.py\n6 Ratios + Sentinel Handling]
    C --> D[ColumnTransformer Preprocessor\nMedian/Mode Imputation + Scaling + OneHot]
    D --> E[Candidate XGBoost Model\nmodels/candidate/xgboost_model.joblib]
    E --> F[Raw Probability Score\nRange 0.0 to 1.0]
    F --> G[Platt / Sigmoid Calibrator\nmodels/platt_calibrator.joblib]
    G --> H[Calibrated Probability of Default PD]
    
    H --> I[TreeSHAP Explainer\nsrc/explain.py]
    I --> J[Reason Code Engine\nsrc/reason_codes.py\nNon-Causal Templates]
    
    H --> K[Decision Policy Engine\nsrc/decision.py]
    K --> L{Policy Thresholds\n0.10 & 0.20}
    L -->|PD < 0.10| M[LOW Risk -> APPROVE]
    L -->|0.10 <= PD < 0.20| N[MEDIUM Risk -> MANUAL_REVIEW]
    L -->|PD >= 0.20| O[HIGH Risk -> REJECT]
    
    J --> P[Unified JSON Output\nsrc/predict.py: assess_applicant]
    M --> P
    N --> P
    O --> P
    
    P --> Q[FastAPI REST Layer\nbackend/main.py: POST /assess]
    Q --> R[React 19 Dashboard\nfrontend/src/App.jsx]
    
    H -.-> S[Production Monitoring\nsrc/monitoring.py: calculate_psi]
```

### Stages Implemented:
1. **Intake & Schema Validation:** Checks 50 required applicant fields and enforces numeric bounds (`src/validation.py`).
2. **Feature Engineering:** Computes 6 domain ratios deterministically without dataset-level summary statistics (`src/features.py`).
3. **Preprocessing:** Pre-fitted `ColumnTransformer` executes median numerical imputation, standard scaling, mode categorical imputation, and one-hot encoding (`src/preprocessing.py`).
4. **Machine Learning Inference:** Candidate XGBoost evaluates the preprocessed vector (`models/candidate/xgboost_model.joblib`).
5. **Probability Calibration:** Platt scaling converts raw score to calibrated PD via logistic transformation on log-odds (`models/platt_calibrator.joblib`).
6. **Local Explainability:** `shap.TreeExplainer` computes exact local feature attributions on uncalibrated tree margins (`src/explain.py`).
7. **Reason Code Generation:** Maps top positive and negative SHAP values into non-causal explanatory phrases (`src/reason_codes.py`).
8. **Decision Governance:** Evaluates calibrated PD against policy thresholds to assign risk tier and recommended action (`src/decision.py`).
9. **API Exposure:** FastAPI serves `/health`, `/presets`, and `/assess` (`backend/main.py`).
10. **Interactive Presentation:** React 19 single-page UI renders preset profiles, parameter forms, calibrated gauges, and TreeSHAP waterfalls (`frontend/src/App.jsx`).
11. **Distribution Drift Monitoring:** Population Stability Index (PSI) assesses input covariate and prediction drift (`src/monitoring.py`).

---

## 3. Dataset

### Dataset Identity & Source
- **Name:** Home Credit Default Risk (`application_train.csv` and `application_test.csv`).
- **Source:** Public competition dataset hosted on Kaggle / Home Credit Group.
- **Location in Repo:** `data/raw/application_train.csv` (158 MB).

### Dimensions & Structure
- **Total Labeled Rows:** 307,511 loan applications.
- **Raw Total Columns:** 122 columns in `application_train.csv`.
- **Target Variable:** `TARGET` (binary: `0` = non-default, `1` = default).
- **Unit of Observation:** One row represents exactly **one loan application** submitted by a unique borrower (`SK_ID_CURR`).

### Class Imbalance
- **Non-Defaults (`TARGET = 0`):** 282,686 applications (91.93%).
- **Defaults (`TARGET = 1`):** 24,825 applications (8.07%).
- **Imbalance Ratio:** Approximately **11.39 to 1**.

### Feature Subset Utilized
Out of 122 raw columns, the pipeline selects **50 approved application-time raw features** (`RAW_FEATURES` in `src/features.py`), expanding to **55 modeling features** after feature engineering.
- **Financial Features:** `AMT_INCOME_TOTAL`, `AMT_CREDIT`, `AMT_ANNUITY`, `AMT_GOODS_PRICE`, `NAME_CONTRACT_TYPE`.
- **Employment & Demographics:** `NAME_INCOME_TYPE`, `OCCUPATION_TYPE`, `ORGANIZATION_TYPE`, `DAYS_EMPLOYED`, `CNT_CHILDREN`, `CNT_FAM_MEMBERS`, `FLAG_OWN_CAR`, `OWN_CAR_AGE`, `FLAG_OWN_REALTY`, `NAME_HOUSING_TYPE`, `NAME_TYPE_SUITE`.
- **Application Process Context:** `WEEKDAY_APPR_PROCESS_START`, `HOUR_APPR_PROCESS_START`, `REGION_POPULATION_RELATIVE`.
- **Communication & Verification:** `FLAG_EMP_PHONE`, `FLAG_WORK_PHONE`, `FLAG_PHONE`, `FLAG_EMAIL`, `DAYS_LAST_PHONE_CHANGE`.
- **Document Flags:** `FLAG_DOCUMENT_2` through `FLAG_DOCUMENT_21` (20 binary flags).
- **Credit Bureau Inquiries:** `AMT_REQ_CREDIT_BUREAU_HOUR`, `DAY`, `WEEK`, `MON`, `QRT`, `YEAR`.

### Missing Value Profile & Handling
- `OWN_CAR_AGE`: ~66% missing (borrowers without cars).
- `OCCUPATION_TYPE`: ~31% missing.
- `AMT_REQ_CREDIT_BUREAU_*`: ~13% missing.
- `AMT_ANNUITY`, `AMT_GOODS_PRICE`, `CNT_FAM_MEMBERS`: < 0.1% missing.
- Missing values are imputed using training-split median (numerical) or training-split mode (categorical).

### Proxy Status & Limitations
- **Public Proxy Dataset:** The data is a public research proxy, not internal bank records.
- **Cross-Sectional Limitation:** Contains no verified origination date timestamp; temporal sequence across applications cannot be verified.
- **Excluded Secondary Tables:** Home Credit secondary tables (`bureau.csv`, `previous_application.csv`, `installments_payments.csv`) were excluded in Phase 1–4 to prevent post-origination leakage and maintain an auditable single-table origination boundary.

---

## 4. Data Leakage Prevention

Documented in [docs/leakage_analysis.md](file:///Users/sanjay/Desktop/credit-risk-engine/docs/leakage_analysis.md) and enforced in [src/features.py](file:///Users/sanjay/Desktop/credit-risk-engine/src/features.py):

### Identified Leakage Risks & Exclusions
1. **Target & Keys:** `TARGET` is strictly isolated as the prediction label; `SK_ID_CURR` is dropped from model features.
2. **Post-Origination Information:** All secondary competition tables containing historical payment behavior or subsequent loan performance were excluded because their record cutoffs relative to the application decision cannot be verified.
3. **Opaque External Scores (`EXT_SOURCE_1`, `2`, `3`):** Excluded from the candidate model. While available in the raw data, their exact provenance, refresh timing, and data leakage potential are unverified in the public data dictionary.
4. **Social Circle Delinquency (`OBS_*_SOCIAL_CIRCLE`, `DEF_*_SOCIAL_CIRCLE`):** Excluded pending compliance review.
5. **High-Missing Building Metadata:** Normalized housing features (`*_AVG`, `*_MODE`, `*_MEDI`) with 47% to 70% missingness were removed to prevent instability.
6. **Fairness / Proxy Exclusions:** `CODE_GENDER`, `NAME_FAMILY_STATUS`, `NAME_EDUCATION_TYPE`, and `DAYS_BIRTH` were excluded from candidate modeling features to prevent proxy bias.

### Split Strategy
- **Partitioning Method:** Stratified random split based on `TARGET` (`src/train.py: make_splits`).
  - **Train Split:** 70% (215,257 rows, 8.073% default rate).
  - **Validation Split:** 15% (46,127 rows, 8.073% default rate).
  - **Test Split:** 15% (46,127 rows, 8.073% default rate).
- **Temporal Splitting Limitation:** A temporal out-of-time split could not be implemented because the public dataset does not disclose application timestamps. Stratified partitioning with fixed random seed (`42`) was enforced.
- **Data Leakage Wall:** Feature transformations, imputation statistics, and scaling parameters are fit **exclusively on the training split** and transformed onto validation and test splits.

---

## 5. Data Validation

Implemented in [src/validation.py](file:///Users/sanjay/Desktop/credit-risk-engine/src/validation.py) and mirrored in [backend/schemas.py](file:///Users/sanjay/Desktop/credit-risk-engine/backend/schemas.py):

### Validation Rules Enforced:
1. **Schema Conformance:** Requires all 50 `RAW_FEATURES` (plus `SK_ID_CURR` and optionally `TARGET`).
2. **Identifier Uniqueness:** `SK_ID_CURR` must contain no nulls and no duplicate values.
3. **Target Binary Integrity:** `TARGET` must be strictly complete and contain only binary values `{0, 1}`.
4. **Positive Currency Constraints:** `AMT_INCOME_TOTAL` and `AMT_CREDIT` must be strictly positive ($> 0$).
5. **Non-Negative Value Constraints:** `AMT_ANNUITY`, `AMT_GOODS_PRICE`, `CNT_CHILDREN`, `CNT_FAM_MEMBERS`, `OWN_CAR_AGE`, `REGION_POPULATION_RELATIVE`, and all `AMT_REQ_CREDIT_BUREAU_*` fields must be $\ge 0$.
6. **Hour of Application:** `HOUR_APPR_PROCESS_START` must be an integer between `0` and `23`.
7. **Employment Duration Sentinel:** `DAYS_EMPLOYED` must be $\le 0$ (negative count of days before application) or equal to the documented Home Credit sentinel value `365243` (indicating retired/unemployed/missing).
8. **Phone Change History:** `DAYS_LAST_PHONE_CHANGE` must be $\le 0$.
9. **Document Flags:** All `FLAG_DOCUMENT_2` through `21` must be binary integers `{0, 1}`.
10. **Binary Flag Strings:** `FLAG_OWN_CAR` and `FLAG_OWN_REALTY` must be `'Y'` or `'N'`.

---

## 6. Feature Engineering

Implemented in [src/features.py](file:///Users/sanjay/Desktop/credit-risk-engine/src/features.py):

### Constructed Features (6 Domain Ratios):
1. **`employment_years`:** Derived as `-DAYS_EMPLOYED / 365.25`. Converts negative day counts into positive decimal years.
2. **`employment_missing`:** Binary indicator (`1` if `DAYS_EMPLOYED == 365243` or NaN, else `0`). Preserves the signal that an applicant lacks verifiable employment tenure.
3. **`credit_to_income`:** `AMT_CREDIT / AMT_INCOME_TOTAL`. Measures credit leverage relative to borrower earnings.
4. **`annuity_to_income`:** `AMT_ANNUITY / AMT_INCOME_TOTAL`. Measures ongoing debt burden relative to annual earnings.
5. **`goods_to_credit`:** `AMT_GOODS_PRICE / AMT_CREDIT`. Captures the proportion of the financed goods price covered by the loan.
6. **`children_to_family`:** `CNT_CHILDREN / CNT_FAM_MEMBERS`. Captures the dependency ratio within the household.

### Transformations & Pipeline Encoding:
- **Numerical Pipeline:** `SimpleImputer(strategy="median")` $\to$ `StandardScaler()`.
- **Categorical Pipeline:** `SimpleImputer(strategy="most_frequent")` $\to$ `OneHotEncoder(handle_unknown="ignore")`.
- **Binning / WOE / IV:** **Not implemented** in feature engineering. (Quantile binning is used exclusively inside calibration curves and drift monitoring).
- **Monotonic Constraints:** **Not implemented** in model training.

---

## 7. Models

Implemented in [src/train.py](file:///Users/sanjay/Desktop/credit-risk-engine/src/train.py) and serialized under [models/](file:///Users/sanjay/Desktop/credit-risk-engine/models/):

| Model | Purpose | Training Status | Validation Performance | Held-Out Test Performance |
|---|---|---|---:|---:|
| **Logistic Regression** (`models/baseline/`) | Interpretable, linear baseline (`class_weight="balanced"`, `solver="lbfgs"`, `max_iter=500`) | Trained on 70% train split | ROC-AUC: `0.6677`<br>PR-AUC: `0.1520`<br>Brier: `0.2313` | ROC-AUC: `0.6570`<br>PR-AUC: `0.1405`<br>Brier: `0.2312` |
| **XGBoost Classifier** (`models/candidate/`) | Non-linear candidate model (`n_estimators=350`, `max_depth=4`, `learning_rate=0.05`, `scale_pos_weight=11.39`) | Trained on 70% train split (Selected Candidate) | ROC-AUC: `0.6927`<br>PR-AUC: `0.1740`<br>Brier: `0.2188` | ROC-AUC: `0.6813`<br>PR-AUC: `0.1607`<br>Brier: `0.2186` |
| **Platt Calibrated XGBoost** (`models/`) | Post-hoc calibrated default risk engine (Validation-fit Platt logistic regression on log-odds) | Calibrator fitted on 15% validation split | ROC-AUC: `0.6927`<br>PR-AUC: `0.1740`<br>Brier: **`0.0711`** | ROC-AUC: `0.6813`<br>PR-AUC: `0.1607`<br>Brier: **`0.0716`** |

*Other Models (LightGBM, CatBoost, Random Forest):* **Not implemented**. XGBoost was selected as the sole candidate model over the Logistic Regression baseline because it achieved higher discrimination on validation ROC-AUC (+0.025) and PR-AUC (+0.022).

---

## 8. Model Evaluation

Implemented in [src/evaluate.py](file:///Users/sanjay/Desktop/credit-risk-engine/src/evaluate.py), [scripts/evaluate_test_calibration.py](file:///Users/sanjay/Desktop/credit-risk-engine/scripts/evaluate_test_calibration.py), and [scripts/analyze_thresholds.py](file:///Users/sanjay/Desktop/credit-risk-engine/scripts/analyze_thresholds.py):

### Evaluated Metrics on Candidate Models:
1. **ROC-AUC:** Area under ROC curve (`0.6813` on held-out test).
2. **PR-AUC:** Average precision score under precision-recall curve (`0.1607` on held-out test).
3. **Brier Score:** Mean squared probability error (`0.2186` raw $\to$ `0.0716` calibrated on test).
4. **KS Statistic:** Maximum separation between cumulative default and non-default distributions ($0.2636$ on test).
5. **Thresholded Metrics (@ 0.50 default reference):** Precision (`0.1346`), Recall (`0.6007`), F1 (`0.2199`).
6. **Confusion Matrix:** Full $2 \times 2$ contingency table computed for all evaluations.
7. **Bad Rate by Threshold:** Granular validation sweep evaluating approval percentage, false negatives, false positives, and empirical default rate for cutoffs $t \in [0.02, 0.40]$.

---

## 9. Probability Calibration

Implemented in [src/calibration.py](file:///Users/sanjay/Desktop/credit-risk-engine/src/calibration.py) and documented in [docs/calibration.md](file:///Users/sanjay/Desktop/credit-risk-engine/docs/calibration.md):

### Method
- **Technique:** **Sigmoid / Platt Scaling** (`PlattCalibrator`).
- **Mathematical Formula:**
  $$\text{logit}(p) = \ln\left(\frac{p}{1 - p}\right), \quad \text{PD}_{\text{calibrated}} = \frac{1}{1 + \exp(-(w \cdot \text{logit}(p) + b))}$$
- **Fitting Data:** Fitted strictly on the **validation split** log-odds to prevent train-set bias.
- **Untouched Test Evaluation:** Evaluated on all 46,127 held-out test rows without refitting.

### Before vs. After Calibration Results:
- **Validation Brier Score:** `0.218817` $\to$ **`0.071068`** (-67.5% error reduction).
- **Test Set Brier Score:** `0.218627` $\to$ **`0.071610`** (-67.2% error reduction on unseen data).
- **Discrimination Impact:** Test ROC-AUC (`0.6813`) and PR-AUC (`0.1607`) remained strictly unchanged, as Platt scaling is a strictly monotonic transformation that preserves applicant rank ordering.

---

## 10. Explainability

Implemented in [src/explain.py](file:///Users/sanjay/Desktop/credit-risk-engine/src/explain.py) and [src/reason_codes.py](file:///Users/sanjay/Desktop/credit-risk-engine/src/reason_codes.py):

### SHAP Implementation
- **Explainer:** `shap.TreeExplainer` applied to the uncalibrated candidate XGBoost tree ensemble.
- **Attribution Additivity:** Explains model margin output as:
  $$f(x) = \phi_0 + \sum_{i=1}^M \phi_i$$
- **Global Explanations:** Deterministic sampling of validation applications computing mean absolute SHAP values (`reports/calibration_shap/xgboost_shap_summary.png`).
- **Individual Explanations:** `local_explanation()` partitions feature contributions into positive (risk-increasing) and negative (risk-decreasing) vectors.

### Model-Derived Risk Reason Codes
- **Non-Causal Conversion:** Translates top $N$ SHAP attributions using curated, audited phrasing ([src/reason_codes.py: FEATURE_REASON_TEMPLATES](file:///Users/sanjay/Desktop/credit-risk-engine/src/reason_codes.py#L9-L54)).
- **Regulatory Clarification:** These reason codes are **model-derived risk factor statements**, NOT certified adverse action notices under US FCRA/ECOA regulations.
- **Strict Non-Causal Language:** All generated templates state *"contributed to higher predicted risk in the model"* or *"contributed to lower predicted risk"*, avoiding unsupported claims of real-world causality.

---

## 11. Decision Engine

Implemented in [src/decision.py](file:///Users/sanjay/Desktop/credit-risk-engine/src/decision.py) and documented in [docs/decision_policy.md](file:///Users/sanjay/Desktop/credit-risk-engine/docs/decision_policy.md):

### Architecture & Separation of Concerns
The decision policy strictly consumes **Calibrated PD**, never raw scores or SHAP values.

```text
Calibrated PD ────────> DecisionPolicy ────────> { Risk Category, Decision Action }
```

### Policy Tiers (`illustrative_policy_v2`; v1 had the same PD tiers and no hard rules):
1. **`LOW` Risk ($\text{PD} < 0.10$):**
   - **Recommended Action:** `APPROVE`
   - **Validation Portfolio Share:** 73.51% (33,910 applicants).
   - **Empirical Default Rate:** **5.39%** (vs 8.07% population average).
2. **`MEDIUM` Risk ($0.10 \le \text{PD} < 0.20$):**
   - **Recommended Action:** `MANUAL_REVIEW`
   - **Validation Portfolio Share:** 21.99% (10,145 applicants).
   - **Empirical Default Rate:** **13.45%** (2.5x higher than approved tier).
3. **`HIGH` Risk ($\text{PD} \ge 0.20$):**
   - **Recommended Action:** `REJECT`
   - **Validation Portfolio Share:** 4.49% (2,072 applicants).
   - **Empirical Default Rate:** **25.63%** (nearly 5x higher than approved tier).

### Cost-Sensitive Analysis:
In [scripts/analyze_thresholds.py](file:///Users/sanjay/Desktop/credit-risk-engine/scripts/analyze_thresholds.py), threshold trade-offs were evaluated under an explicitly illustrative $5:1$ cost penalty for false negatives versus false positives. Thresholds remain illustrative portfolio assumptions, not empirical banking optima.

---

## 12. Fairness / Responsible AI

### Current Implementation Status: **Partially Addressed via Exclusions**
- **Excluded Sensitive Attributes:** Features representing protected demographic categories (`CODE_GENDER`, `NAME_FAMILY_STATUS`, `NAME_EDUCATION_TYPE`, and exact age `DAYS_BIRTH`) were intentionally excluded from the candidate model feature set to mitigate direct proxy discrimination ([docs/leakage_analysis.md](file:///Users/sanjay/Desktop/credit-risk-engine/docs/leakage_analysis.md)).
- **Formal Fairness Metrics (Disparate Impact, Demographic Parity, Equalized Odds):** **Not implemented**.
- **Regulatory Claims:** No claim of fair lending compliance or legal bias audit is made.

---

## 13. Robustness & Error Analysis

Documented in [docs/error_analysis.md](file:///Users/sanjay/Desktop/credit-risk-engine/docs/error_analysis.md) and [reports/validation/error_analysis.json](file:///Users/sanjay/Desktop/credit-risk-engine/reports/validation/error_analysis.json):

### Implemented Robustness Diagnostics:
1. **Untouched Test-Set Evaluation:** Confirmed model discrimination and Brier calibration hold up on completely unseen test data.
2. **Prediction Error Quadrant Profiling:**
   - **False Negatives (Missed Defaults, 3.96% of portfolio):** Borrowers appear financially sound on paper at origination (mean income $171,896, 6.96 yrs employment). Defaults are driven by unobserved post-origination life shocks (unemployment, health events) that cannot be captured by static origination data.
   - **False Positives (False Alarms, 22.38% of portfolio):** Good borrowers with elevated risk markers (shorter job tenure 3.44 yrs, recent phone changes). Routing them to `MANUAL_REVIEW` allows human underwriters to identify unmeasured compensating financial buffers.
3. **Risk Tier Monotonicity:** Confirmed empirical default rate increases monotonically across tiers: **5.39% $\to$ 13.45% $\to$ 25.63%**.
4. **Missing Value Robustness:** Verified that preprocessor and API schemas handle missing optional fields safely.
5. **Out-of-Time / Temporal Validation:** **Not implemented** due to lack of timestamps in public data.
6. **Subgroup Stress Testing:** **Not implemented**.

---

## 14. Backend / API

Implemented in [backend/main.py](file:///Users/sanjay/Desktop/credit-risk-engine/backend/main.py) and [backend/schemas.py](file:///Users/sanjay/Desktop/credit-risk-engine/backend/schemas.py):

### Framework & Execution
- **Framework:** FastAPI (Python 3.14 compatible, Pydantic v2).
- **Server:** Uvicorn ASGI server running on `http://127.0.0.1:8000`.
- **CORS:** Enabled for local browser ports (`5173`, `3000`).

### Endpoints Table:

| Endpoint | Method | Purpose | Input | Output |
|---|---|---|---|---|
| `/health` | `GET` | Service liveness health check | None | `{"status": "ok"}` |
| `/presets` | `GET` | Returns three synthetic sample applicants | None | JSON object containing `low_risk`, `medium_risk`, `high_risk` applicant dictionaries |
| `/assess` | `POST` | Executes end-to-end applicant credit risk assessment | JSON matching `ApplicantRequest` (50 raw features, optional fields accepted) | JSON matching `AssessmentResponse` (`model_version`, `raw_probability`, `pd`, `risk_category`, `decision`, `reason_codes`, `policy`) |

### Error Handling
- **422 Unprocessable Entity:** Returned when required fields are missing or numeric bounds are violated.
- **500 Internal Server Error:** Managed catch-all with sanitized diagnostic message.

---

## 15. Frontend

Implemented in [frontend/](file:///Users/sanjay/Desktop/credit-risk-engine/frontend/):

### Framework & Styling
- **Core:** React 19 + Vite 8.
- **Styling:** Custom Vanilla CSS ([frontend/src/index.css](file:///Users/sanjay/Desktop/credit-risk-engine/frontend/src/index.css)) featuring responsive grid layouts, dark mode palette, and micro-interactions.

### UI Components & User Flow:
1. **Sample Profile Buttons:** One-click preloading of three synthetic applicants (invented values; dataset rows are not redistributed):
   - *Sample A:* Low Risk $\to$ `APPROVE` (PD ~8.11%).
   - *Sample B:* Medium Risk $\to$ `MANUAL_REVIEW` (PD ~13.74%).
   - *Sample C:* High Risk $\to$ `REJECT` (PD ~23.26%).
2. **Applicant Form:** Responsive input form organized into 3 logical panels:
   - Financial Information (Income, Credit, Annuity, Goods Price, Contract Type).
   - Employment & Occupation (Income Type, Occupation, Days Employed, Organization).
   - Demographics & Housing (Family count, Children, Car, Realty, Housing, Phone Age).
   - Uses `min="0" step="any"` for step-validation safety.
3. **Executive Decision Banner:** Dynamic color-coded alert (`APPROVE` in emerald green, `MANUAL_REVIEW` in amber, `REJECT` in crimson).
4. **Probability Dashboard:** Calibrated PD % and raw model score display.
5. **TreeSHAP Visualizer:** Factor cards rendering top adverse (red) and protective (green) feature attributions.

---

## 16. Database

### Current Status: **NOT IMPLEMENTED / NO DATABASE**
- The system currently operates **stateless in-memory**.
- Incoming applicant requests are evaluated on-the-fly; neither applicant inputs nor model prediction results are persisted to a SQL/NoSQL database.
- Pre-trained models and calibration objects are loaded from static `.joblib` files on disk.

---

## 17. Model Versioning

Implemented in [models/model_metadata.json](file:///Users/sanjay/Desktop/credit-risk-engine/models/model_metadata.json) and exposed via [src/predict.py](file:///Users/sanjay/Desktop/credit-risk-engine/src/predict.py):

### Active Version Identifiers:
- **`model_version`:** `"xgboost_calibrated_v1"` (Frozen pipeline: feature engineering + candidate XGBoost + Platt calibrator).
- **`calibration_version`:** `"platt_scaling_validation_v1"` (Validation-fit Platt logistic regression).
- **`calibration_method`:** `"sigmoid_platt_scaling"`.
- **`feature_pipeline_version`:** `"phase1_features_v1"`.
- **`policy_version`:** `"illustrative_policy_v2"` (`approve_threshold=0.10`, `review_threshold=0.20`).

### Champion / Challenger:
- Baseline Logistic Regression and Candidate XGBoost were evaluated in Phase 1; XGBoost was selected as champion.
- Dynamic automated champion/challenger traffic routing: **Not implemented**.

---

## 18. Monitoring

Implemented in [src/monitoring.py](file:///Users/sanjay/Desktop/credit-risk-engine/src/monitoring.py) and benchmarked in [scripts/run_monitoring_demo.py](file:///Users/sanjay/Desktop/credit-risk-engine/scripts/run_monitoring_demo.py):

### Implemented Monitoring Utilities:
1. **Population Stability Index (PSI):**
   $$\text{PSI} = \sum_{i=1}^k (A_i - E_i) \times \ln\left(\frac{A_i}{E_i}\right)$$
   - Evaluates quantile binning with Laplace/epsilon smoothing for zero frequencies.
   - Documented industry heuristics: $\text{PSI} < 0.10$ (`stable`), $0.10 \le \text{PSI} < 0.20$ (`moderate_shift`), $\text{PSI} \ge 0.20$ (`significant_shift`).
2. **Prediction Drift:** `monitor_prediction_drift()` computes output score PSI, mean PD shift, and median PD shift.
   - *Baseline Test vs. Validation:* $\text{PSI} = \mathbf{0.0002}$ (`stable`).
   - *Simulated Economic Stress Batch:* $\text{PSI} = \mathbf{0.5904}$ (`significant_shift`).
3. **Feature Distribution Drift:** `monitor_feature_drift()` scans key numerical variables (`AMT_INCOME_TOTAL`, `AMT_CREDIT`, `credit_to_income`, `DAYS_EMPLOYED`).

### Critical Conceptual Distinction:
- **Data & Prediction Drift:** Can be monitored on unlabeled inference traffic.
- **Performance Drift:** **CANNOT be monitored on unlabeled data**; strictly requires observing future ground-truth loan repayment outcomes.
- **Prometheus / Grafana / Real-time Dashboards:** **Not implemented**.

---

## 19. Project Architecture

```mermaid
flowchart TD
    subgraph Client_Layer [Frontend - React 19 + Vite]
        UI[Interactive UI Form & Presets]
        RES[Decision Banner, Gauges & TreeSHAP Cards]
    end

    subgraph API_Layer [Backend - FastAPI]
        API[POST /assess]
        PRE[GET /presets]
        HLT[GET /health]
        SCH[Pydantic Schema Validation]
    end

    subgraph ML_Core [Python ML & Decision Core]
        VAL[src/validation.py]
        FE[src/features.py: 6 Domain Ratios]
        PREP[src/preprocessing.py: ColumnTransformer]
        XGB[models/candidate/xgboost_model.joblib]
        CAL[models/platt_calibrator.joblib: Platt Scaling]
        SHAP_MOD[src/explain.py: TreeSHAP]
        RC[src/reason_codes.py: Non-Causal Templates]
        DEC[src/decision.py: DecisionPolicy]
    end

    subgraph Monitoring_Layer [Production Readiness]
        MON[src/monitoring.py: PSI Engine]
    end

    UI -->|JSON Request| API
    PRE -->|Preload Synthetic Samples| UI
    API --> SCH --> VAL
    VAL --> FE --> PREP --> XGB
    XGB -->|Raw Score| CAL
    CAL -->|Calibrated PD| DEC
    CAL -->|Calibrated PD| SHAP_MOD
    SHAP_MOD --> RC
    DEC -->|Action & Tier| RES
    RC -->|Reason Codes| RES
    CAL -->|Probability Distribution| MON
```

---

## 20. Folder Structure

```text
credit-risk-engine/
├── backend/                      # FastAPI Application Layer
│   ├── main.py                   # REST endpoints (/health, /presets, /assess)
│   ├── schemas.py                # Pydantic v2 request/response validation
│   ├── presets.json              # 3 synthetic sample profiles (not dataset rows)
│   └── requirements.txt          # Backend dependencies (fastapi, uvicorn, httpx)
├── frontend/                     # Interactive React Dashboard
│   ├── src/
│   │   ├── App.jsx               # Main SPA assessment dashboard & results layout
│   │   ├── presets.js            # Client-side copy of the synthetic presets
│   │   ├── index.css             # Vanilla CSS design system
│   │   └── main.jsx              # React DOM entrypoint
│   ├── index.html                # HTML entrypoint
│   └── package.json              # React 19 + Vite dependencies
├── src/                          # Core Machine Learning & Decision Engine
│   ├── validation.py             # Schema, bounds, and identifier validation
│   ├── features.py               # Feature construction (6 domain ratios)
│   ├── preprocessing.py          # Imputation, scaling, one-hot encoding
│   ├── train.py                  # Stratified split, Logistic Regression & XGBoost training
│   ├── evaluate.py               # Evaluation metrics (ROC, PR, Brier, KS, Confusion Matrix)
│   ├── calibration.py            # Platt scaling probability calibration
│   ├── explain.py                # TreeSHAP explainer & attribution extraction
│   ├── reason_codes.py           # Non-causal reason code templates
│   ├── decision.py               # DecisionPolicy governance & tier thresholds
│   ├── predict.py                # Unified assess_applicant() inference pipeline
│   ├── monitoring.py             # PSI calculation, prediction & feature drift utilities
│   ├── fairness.py               # Subgroup metrics, disparate impact & 80% rule evaluation
│   ├── counterfactual.py         # What-if simulation & deterministic counterfactual search
│   ├── ood.py                    # Dual-layer out-of-distribution & anomaly detection engine
│   └── robustness.py             # Input boundaries, sensitivity, edge cases & guarded segment analysis
├── scripts/                      # Execution & Evaluation Scripts
│   ├── evaluate_test_calibration.py # Evaluates calibrator on untouched test set
│   ├── analyze_thresholds.py        # Validation threshold & operational tradeoff sweep
│   ├── analyze_errors.py            # Robustness & error quadrant profiling
│   ├── run_monitoring_demo.py       # Baseline vs stressed drift monitoring execution
│   ├── run_fairness_analysis.py     # Age-cohort fairness & disparate impact evaluation
│   └── run_robustness_evaluation.py # Comprehensive Phase 7 robustness governance execution
├── models/                       # Serialized Models & Versioned Metadata
│   ├── baseline/                 # Baseline Logistic Regression (.joblib)
│   ├── candidate/                # Candidate XGBoost model & preprocessor (.joblib)
│   ├── platt_calibrator.joblib   # Validation-fitted Platt scaling calibrator
│   ├── calibrated_xgboost_predictor.joblib # Unified predictor wrapper
│   ├── ood_detector.joblib       # Persisted dual-layer OODDetector artifact
│   └── model_metadata.json       # Versioned experiment and configuration log
├── reports/                      # Visual Artifacts & Diagnostic Results
│   ├── phase1/                   # Train/val/test ROC, PR, and probability curves
│   ├── phase2a/                  # Calibration curve and SHAP summary plots
│   ├── phase4/                   # Test calibration curve, threshold tradeoffs, error plots
│   ├── phase5/                   # Fairness analysis JSON and Markdown report
│   └── phase7/                   # Robustness metrics JSON and comprehensive governance report
├── tests/                        # Automated Test Suite (96 Tests)
│   ├── test_validation.py        # Schema & column validation tests
│   ├── test_preprocessing.py     # Preprocessor tests
│   ├── test_features.py          # Feature engineering tests
│   ├── test_train.py             # Model training tests
│   ├── test_calibration.py       # Platt calibrator tests
│   ├── test_explain.py           # TreeSHAP explanation tests
│   ├── test_decision.py          # DecisionPolicy threshold tests
│   ├── test_reason_codes.py      # Reason code non-causality tests
│   ├── test_predict.py           # End-to-end assess_applicant() tests
│   ├── test_api.py               # FastAPI integration tests
│   ├── test_monitoring.py        # PSI & drift monitoring unit tests
│   ├── test_phase4.py            # Phase 4 integration & governance tests
│   ├── test_database.py          # PostgreSQL connection & AssessmentAudit tests
│   ├── test_history_api.py       # GET /history and GET /history/{id} tests
│   ├── test_batch_api.py         # POST /assess/batch integration tests
│   ├── test_fairness.py          # Demographic fairness & 80% rule unit tests
│   ├── test_whatif.py            # What-if simulation unit & isolation tests
│   ├── test_counterfactual.py    # Counterfactual search & non-causal wording tests
│   ├── test_phase6_api.py        # Phase 6 REST endpoints integration tests
│   └── test_robustness.py        # Phase 7 input boundaries, sensitivity, edge cases & OOD tests
├── docs/                         # Technical Documentation Matrix
│   ├── problem_definition.md     # Problem formulation & prediction boundaries
│   ├── leakage_analysis.md       # Leakage audit & origination timeline rules
│   ├── modeling_strategy.md      # Model selection rationale & architecture
│   ├── calibration.md            # Platt scaling methodology & untouched test Brier scores
│   ├── explainability.md         # TreeSHAP local/global explanation architecture
│   ├── decision_engine.md        # Decision policy, separation of concerns & reason codes
│   ├── decision_policy.md        # Threshold sweep tradeoffs & cost-sensitive analysis
│   ├── error_analysis.md         # False positive/negative profiling & robustness findings
│   ├── model_card.md             # Standardized Model Card adhering to MRM principles
│   ├── robustness.md             # Robustness, sensitivity, guarded segments & OOD governance
│   ├── api.md                    # Comprehensive REST API reference
│   └── PROJECT_STATE.md          # Comprehensive current state audit (this file)
├── requirements.txt              # Core ML dependencies
└── README.md                     # Project overview & quickstart guide
```

---

## 21. Current Technical Stack

| Layer | Technology | Purpose |
|---|---|---|
| **Language** | Python 3.14.6 | Core machine learning, calibration, backend, and testing |
| **Tabular ML** | XGBoost 3.4.1 | Candidate gradient boosted decision tree classifier |
| **Linear Baseline** | Scikit-Learn 1.9.0 | Baseline logistic regression, imputers, scalers, encoders |
| **Probability Calibration**| Scikit-Learn `LogisticRegression` | Platt scaling on validation log-odds |
| **Explainability** | SHAP 0.46.0 (`TreeExplainer`) | Local and global Shapley feature attribution |
| **Backend Framework** | FastAPI 0.115.11 | High-performance asynchronous REST API |
| **Data Validation** | Pydantic 2.10.6 | Strict request/response schema validation |
| **ASGI Server** | Uvicorn 0.34.0 | Local development and testing server |
| **Frontend Framework** | React 19.0.0 | Component-based dashboard interface |
| **Frontend Tooling** | Vite 8.2.2 | Fast client-side bundler and dev server |
| **Styling** | Vanilla CSS (CSS3) | Modern responsive layout, dark theme, animations |
| **Testing** | Pytest 9.1.1 | Unit and integration test execution (96 tests + 17 frontend tests) |
| **Serialization** | Joblib 1.4.2 | Model and transformer persistence |
| **Plotting** | Matplotlib 3.10.1 | Generation of ROC, PR, calibration, and tradeoff curves |

---

## 22. Current Project Status

### Phase Completion Status:

| Phase | Status | What Was Completed |
|---|---|---|
| **Phase 1: Core ML Engine** | **COMPLETE** | Problem definition, leakage audit, stratified 70/15/15 split, baseline Logistic Regression, candidate XGBoost training, full discrimination evaluation. |
| **Phase 2A: Calibration & SHAP** | **COMPLETE** | Platt scaling on validation log-odds, TreeSHAP explainer, global summary plots, local explanations. |
| **Phase 2B: Decision Engine** | **COMPLETE** | Non-causal reason code engine, configurable `DecisionPolicy`, separation of concerns, `assess_applicant()` unified pipeline. |
| **Phase 3: Productization** | **COMPLETE** | FastAPI REST endpoints (`/health`, `/presets`, `/assess`), synthetic sample presets, React 19 dashboard, automated API tests. |
| **Phase 4: Validation & Monitoring**| **COMPLETE** | Untouched test calibration evaluation (-67.2% Brier score), validation threshold analysis, error analysis (FN vs FP), PSI drift monitoring (`src/monitoring.py`), test suite expanded to 51 tests. |
| **Phase 5: Governance & Persistence**| **COMPLETE** | PostgreSQL 16 audit ledger, SQLAlchemy 2.0 ORM, Alembic migrations, demographic fairness analysis across age cohorts under EEOC 80% rule, standardized Model Card, test suite expanded to 67 tests. |
| **Phase 6: Counterfactual & What-If**| **COMPLETE** | What-if simulation pipeline, deterministic actionable counterfactual search, policy boundary visualizer, in-memory execution without DB audit pollution, non-causal scenario framing, benchmarked ~11-15ms warm search latency, test suite expanded to 85 tests. |
| **Phase 7: Robustness & Reliability**| **COMPLETE** | Input boundary rejection testing, local prediction sensitivity distributions, decision boundary flip analysis, 8-profile edge-case benchmark suite, guarded segment analysis (N >= 100, E >= 10), dual-layer OOD anomaly safeguard (quantile envelopes + Isolation Forest), test suite expanded to 96 tests. |
| **Phase 8: Fairness & Bias Governance**| **COMPLETE** | Production-grade multi-attribute fairness framework, held-out test evaluation (N=46,127), statistical sample/event guards (N>=100, E>=20), stratified 95% bootstrap CIs, calibration fidelity & ratio analysis, error-rate parity (FPR/FNR), EEOC 80% rule screening heuristic, observational contributing factor analysis, automated PASS/WARNING/INVESTIGATE triage, test suite expanded to 111 backend tests. |
| **Phase 9: Production MLOps & Model Lifecycle** | **COMPLETE** | Non-circular SHA-256 model bundling, 4-dimension version provenance, PostgreSQL model registry with single-champion invariant, zero-downtime rollback, 5-gate quality engine, delayed outcome tracking (90+ DPD override), realized calibration drift monitoring, /liveness and /readiness operational probes, GitHub Actions CI workflow, test suite expanded to 133 tests. |

### Operational State Breakdown:
- **Fully Working:** ML training, evaluation, calibration, TreeSHAP attributions, non-causal reason codes, decision policy, unified inference, FastAPI backend, React dashboard, drift monitoring (PSI), PostgreSQL audit ledger, What-If simulation (`/assess/simulate`), Counterfactual search (`/assess/counterfactual`), input robustness validation, local prediction sensitivity analysis, edge-case benchmarking, guarded segment disparity evaluation, dual-layer OOD anomaly detection, production-grade multi-attribute demographic fairness & bias audit engine (`src/fairness.py`), 111 automated backend tests + 17 frontend tests (128 total passing tests).
- **Partially Working:** None (all planned core engine modules 100% operational).
- **Missing / Not Implemented:** MLflow tracking, dynamic champion/challenger traffic routing, asynchronous job queues.

---

## 23. Known Limitations

1. **Dataset Nature:** Home Credit is a public competition dataset; it acts as a proxy and does not reflect live proprietary bank data.
2. **Absence of Timestamps:** The dataset lacks explicit calendar dates; true out-of-time (OOT) temporal validation could not be performed.
3. **Origination Horizon Ceiling:** Static origination data cannot predict sudden post-disbursement life shocks (unemployment, health emergencies), setting an empirical ceiling on model discrimination (test ROC-AUC ~0.68).
4. **Stateless Backend:** Because no database exists, applicant evaluations are not logged for compliance audits or historical tracking.
5. **Heuristic Thresholds:** Decision thresholds (`0.10`, `0.20`) are illustrative demonstration assumptions, not bank-approved underwriting policies.
6. **Ground Truth Dependency for Performance Drift:** True performance drift cannot be detected at inference time without waiting for 12–24 months of loan repayment data.

---

## 24. What Shou3. **Leakage Boundary:** Never re-introduce `TARGET`, `SK_ID_CURR`, post-origination tables, or high-missing housing blocks into model features.
4. **Non-Causal Language:** Maintain non-causal framing (*"contributed to higher predicted risk"*) in reason codes; never assert real-world causality.
5. **Decoupled Architecture:** ML engine operates independently of PostgreSQL database; audit persistence runs post-decision with HTTP 503 fail-safe protection.

---

## 25. Phase 5 Implementation Summary (Complete)

### Phase 5 Name
**Phase 5: Governance, Persistence & Application Audit Logging**

### Completed Deliverables:
1. **Containerized PostgreSQL 16 & Docker Compose**:
   - Deployed `postgres:16-alpine` on mapped host port `5433` (resolving conflict with native macOS PostgreSQL).
   - Configured named persistent Docker volume (`postgres_data`) and connection management in `docker-compose.yml`.
   - Tracked `.env.example` template with production-grade credential isolation.
2. **SQLAlchemy 2.0 ORM & Alembic Migration Engine**:
   - Implemented connection pooling with pre-ping validation in `backend/database.py`.
   - Created `assessment_audit` schema in `backend/models.py` tracking UUID `assessment_id`, UTC `created_at`, JSONB `applicant_data` snapshot, `calibrated_pd`, `risk_category`, `decision`, JSONB `reason_codes`, and pipeline version identifiers.
   - Initialized and applied database migrations via `alembic` (`0001_create_assessment_audit_table`).
3. **Audit History & Batch Processing Endpoints**:
   - `POST /assess`: Augmented with transaction-safe audit logging. In accordance with banking compliance requirements, if database persistence fails, an HTTP 503 is returned to prevent untracked credit decisions.
   - `GET /history`: Paginated ledger retrieval with optional filtering by decision and risk category.
   - `GET /history/{assessment_id}`: Full snapshot inspection endpoint including raw applicant inputs and TreeSHAP feature attributions.
   - `POST /assess/batch`: High-throughput batch assessment endpoint (up to 100 applicants) with itemized audit records and cohort summary metrics.
4. **Demographic Fairness & Disparate Impact Evaluation**:
   - Implemented `src/fairness.py` computing subgroup approval rates, default rates, FPR, FNR, and EEOC 4/5ths (80%) selection ratios across age cohorts (`< 25`, `25–34`, `35–49`, `50–64`, `65+` derived from `DAYS_BIRTH`).
   - Generated `reports/fairness_screen/fairness_analysis.json` and `reports/fairness_screen/fairness_analysis.md`.
5. **Standardized Model Card**:
   - Authored `docs/model_card.md` covering model architecture, intended uses, limitations, Platt calibration metrics, TreeSHAP non-causal reason codes, and fair lending disclaimers.
6. **React 19 Audit History Dashboard**:
   - Added interactive navigation tabs ("New Assessment" vs "Audit History Ledger") in `frontend/src/App.jsx`.
   - Integrated full-record audit inspection modal and filter controls.

---

## 26. Phase 6 Implementation Summary: Counterfactual & What-If Credit Decision Intelligence

### Phase 6 Name
**Phase 6: Counterfactual & What-If Credit Decision Intelligence**

### Completed Deliverables:
1. **Core Counterfactual Engine (`src/counterfactual.py`)**:
   - **Actionable Feature Scope:** Restricted strictly to borrower- and contract-actionable variables: `AMT_CREDIT`, `AMT_INCOME_TOTAL`, `AMT_ANNUITY`, `DAYS_EMPLOYED`, and `AMT_GOODS_PRICE`. Protected attributes (`DAYS_BIRTH`, gender, family status) and external bureau scores are immutable.
   - **`DAYS_EMPLOYED` Conversion Pipeline:** Employment duration is manipulated in real-world Employment Years and converted via `DAYS_EMPLOYED = -years * 365.25` before being passed through the existing production `build_features()` function. Derived ratios (`credit_to_income`, `annuity_to_income`, `goods_to_credit`, `employment_years`, `employment_missing`) are recalculated dynamically without logic duplication.
   - **Efficient Batched Inference:** Pre-generates candidate parameter grids and evaluates candidates in vectorized batches through the exact production inference pipeline: `validation -> build_features() -> ColumnTransformer -> XGBoost -> Platt calibrator -> DecisionPolicy`. Avoids redundant per-candidate transformer re-runs.
   - **Normalized Relative Distance Metric ($D$):**
     $$D(x, x') = \sum_{j \in \text{modified}} \frac{|x_j' - x_j|}{x_j}$$
     Candidate solutions are ranked deterministically by minimal total relative change, breaking ties by lowest simulated calibrated PD.
   - **Deterministic Grid Search:** Explores 1-variable variations (±5% to ±35%) and 2-variable coordinate combinations (credit reduction + income expansion, credit reduction + annuity reduction).
   - **Strict Non-Causal Framing & Mandatory Disclaimer:**
     - Counterfactual outputs are strictly termed **"potential model-based scenario changes"** (never presented as causal advice, instructions, or approval guarantees).
     - Mandatory disclaimer rendered across all responses and UI displays:
       *"Model-based scenario only; not a causal recommendation or guarantee of approval."*
   - **Benchmarked Empirical Latency:**
     - Warm cache / in-memory candidate evaluation over 41 candidates executes in **~11–15 ms** on standard workstation hardware (overall 10-run mean of ~103 ms including initial unpickling and warm-up). No unverified latency promises are asserted.

2. **Audit Isolation Architecture**:
   - What-If simulations (`POST /assess/simulate`) and Counterfactual searches (`POST /assess/counterfactual`) operate purely in-memory.
   - Verified that neither simulation nor counterfactual calls write records to the PostgreSQL `assessment_audit` ledger. Audit logging is strictly reserved for permanent `/assess` decisions.

3. **REST API Exposure (`backend/main.py` & `backend/schemas.py`)**:
   - `POST /assess/simulate`: Accepts `base_applicant` and `modifications` dict, returning original PD, simulated PD, PD delta ($\Delta \text{PD}$), decision shift flags, threshold-crossing descriptions, and derived financial ratio deltas.
   - `POST /assess/counterfactual`: Accepts `base_applicant`, `target_decision` (`APPROVE` or `MANUAL_REVIEW`), `step_pct`, and `max_pct`. Returns feasibility status, scenario PD, normalized distance $D$, candidates evaluated count, itemized potential scenario changes, and mandatory non-causal disclaimer.

4. **Interactive React 19 Frontend Enhancements (`frontend/src/App.jsx` & `frontend/src/index.css`)**:
   - **Policy Boundary Visualizer:** Segmented horizontal gauge rendering Approve (<10%), Manual Review (10%–20%), and Adverse (>20%) policy zones with synchronized pins for Current Calibrated PD, Simulated PD, and Counterfactual Target PD.
   - **What-If Scenario Simulator:** Interactive input sliders/fields for Credit, Income, Annuity, Employment Years, and Goods Price, featuring live comparison badges, ratio deltas, and glowing policy threshold-crossing notifications.
   - **Model-Based Counterfactual Analysis Panel:** Target tier selector, grid search execution, itemized table of "potential model-based scenario changes", one-click "Apply Scenario to What-If Simulator" action, and prominent mandatory disclaimer banner.

5. **Automated Testing Suite (Expanded to 85 Tests)**:
   - Added `tests/test_whatif.py` (7 tests): Validates ratio re-computation, employment conversion, threshold crossing detection, non-actionable feature rejection, negative monetary value validation, and audit database non-pollution.
   - Added `tests/test_counterfactual.py` (6 tests): Tests feasible candidate generation, distance ranking, target tier achievement, already-in-tier handling, non-causal phrasing compliance, and mandatory disclaimer inclusion.
   - Added `tests/test_phase6_api.py` (5 tests): End-to-end FastAPI endpoint integration testing for simulate and counterfactual routes.
   - **100% test pass rate across all 85 tests.**

## 26. Phase 7 Implementation Summary (Complete)

### Phase 7 Name
**Phase 7: Robustness, Reliability & Distributional Anomaly Governance**

### Completed Deliverables:
1. **Input Robustness & Fail-Closed Validation (`src/validation.py` & `src/robustness.py`)**:
   - **Extreme Valid Boundaries (11/11 Passed):** Verifies pipeline acceptance of edge boundaries ($1 income, $1 credit, 0 annuity, 0 employment days, 0 phone vintage, large families, unseen categorical occupations/income sources).
   - **Invalid Input Rejection (9/9 Passed):** Strictly rejects negative/zero financial terms, negative child counts, future dates, non-sentinel positive employment, and invalid binary flags with typed `DataValidationError`.
   - **Pipeline Failure Containment (3/3 Passed):** Confirms fail-closed behavior on missing required schemas, inverted policy thresholds, and out-of-bounds threshold configurations.

2. **Local Prediction Sensitivity Analysis (`src/robustness.py`)**:
   - **Methodology:** Evaluates continuous $\pm 1\%$ perturbations on actionable financial features (`AMT_INCOME_TOTAL`, `AMT_CREDIT`, `AMT_ANNUITY`) across 250 test applicants (1,500 evaluations). Avoids unfounded mathematical Lipschitz claims, framing results empirically.
   - **Empirical Sensitivity Distribution:**
     - Median $\Delta$PD: `0.00000`
     - Mean $\Delta$PD: `0.00117` (~12 basis points)
     - 75th Percentile (P75): `0.00079`
     - 90th Percentile (P90): `0.00355`
     - 95th Percentile (P95): `0.00714`
     - Maximum $\Delta$PD: `0.03650`
   - **Decision-Boundary Vulnerability:** Isolated metric quantifying threshold-adjacent flips within $\pm 1.0\%$ PD window:
     - 10% Cutoff: 18 candidates in window $\to$ 3 flips (2.78% flip rate).
     - 20% Cutoff: 4 candidates in window $\to$ 1 flip (4.17% flip rate).

3. **Canonical Edge-Case Benchmark Suite (`src/robustness.py`)**:
   - Evaluated 8 realistic stress profiles (Ultra-Prime, Deep-Subprime, State Pensioner with `365243` sentinel, High-Income/Extreme-Debt, Zero-Asset Low-Wage, Thin-Bureau Young Pro, Borderline 10% Approval, Borderline 20% Review).
   - **Results:** 8/8 profiles evaluated with 100% pipeline success, bounded PD $[0, 1]$, valid TreeSHAP local attributions, non-causal reason codes, and consistent policy decisions without forcing expected outcomes.

4. **Guarded Segment Robustness & Disparity Analysis (`src/robustness.py`)**:
   - Evaluated subgroup discrimination and calibration on the full untouched test split ($N = 46,127$, Overall Test AUC-ROC = `0.6813`).
   - **Guardrails:** Explicitly enforces $N \ge 100$ and $E \ge 10$ minimums. Niche sub-populations failing guards (`Maternity leave` $N=2$, `Student` $N=4$, `Unemployed` $N=2$, `Co-op apartment` $E=7$) are diagnostic-guarded as `N/A`.
   - **5 Dimensions Analyzed:** Income Quartiles, Contract Types, Income / Employment Types, Housing Situations, and Leverage Tiers (DTI). Identified 1 advisory disparity warning on `Office apartment` subgroup (AUC = 0.5684).

5. **Dual-Layer Out-of-Distribution (OOD) Safeguard (`src/ood.py`)**:
   - **Dual-Layer Architecture:** Empirical Quantile Envelopes (0.05% to 99.95% on 9 continuous features) + Multivariate Isolation Forest ($P_{99}$ and $P_{99.9}$ thresholds).
   - **Persisted Artifact:** Fitted strictly on training split and saved to `models/ood_detector.joblib` without test leakage.
   - **Performance:** In-distribution False Positive Rate of **1.35%** on 2,000 held-out test cases (target $\le 5.0\%$); Outlier Detection Recall of **100.0%** across extreme synthetic outliers (hyper-wealth, 666x leverage, impossible tenure, extreme phone vintage, large families).
   - **Advisory Governance:** Operates as an underwriter advisory safeguard without modifying calibrated default probabilities.

6. **Comprehensive Governance Artifacts & Test Suite**:
   - Generated `reports/robustness/robustness_metrics.json` and `reports/robustness/ROBUSTNESS_REPORT.md`.
   - Added `tests/test_robustness.py` (9 tests), expanding backend suite to **96/96 passing tests** (100% pass rate) and **113 total passing automated tests** across the project.
   - Authored `docs/robustness.md` covering architecture, findings, and underwriter guidelines.

## 27. Phase 8 Implementation Summary: Fairness & Bias Governance Audit Engine (Complete)

### Phase 8 Name
**Phase 8: Fairness, Disparate Impact & Bias Governance Framework**

### Completed Deliverables:
1. **Production Pipeline Freeze Preserved**:
   - The champion XGBoost model, Platt calibrator, and decision policy thresholds (`APPROVE <= 0.10`, `REVIEW <= 0.20`, `REJECT > 0.20`) remained 100% frozen.
   - Demographic attributes (`DAYS_BIRTH`, `CODE_GENDER`, `NAME_FAMILY_STATUS`) remain strictly excluded from model feature inputs to prevent direct disparate treatment.

2. **Multi-Attribute Demographic & Economic Slicing (`src/fairness.py`)**:
   - Evaluated 8 authentic dimensions on the held-out test split ($N = 46,127$):
     - **Age Cohort** (`DAYS_BIRTH`): `< 25`, `25-34`, `35-49` (Ref), `50-64`, `65+`
     - **Gender** (`CODE_GENDER`): `F` (Ref, $N=30,429$), `M` ($N=15,698$)
     - **Marital Status** (`NAME_FAMILY_STATUS`): `Married` (Ref), `Single / not married`, `Civil marriage`, `Separated`, `Widow`
     - **Income Source / Pensioner Status** (`NAME_INCOME_TYPE`): `Working` (Ref), `Commercial associate`, `Pensioner`, `State servant`
     - **Education Level** (`NAME_EDUCATION_TYPE`): `Higher education` (Ref), `Secondary / secondary special`, `Incomplete higher`, `Lower secondary`
     - **Housing Tenure** (`NAME_HOUSING_TYPE`): `House / apartment` (Ref), `With parents`, `Municipal apartment`, `Rented apartment`, `Office apartment`
     - **Regional Distress** (`REGION_RATING_CLIENT`): `Region Rating 1` (Ref), `Region Rating 2`, `Region Rating 3`
     - **Intersectional Cohorts**: Age $\times$ Gender (e.g., `< 25 - M`, `< 25 - F`, `35-49 - F`)

3. **Statistical Sample & Event Guards**:
   - Strictly enforces $N \ge 100$ and $E \ge 20$ (events and non-events) sample guards to prevent noise-driven conclusions.
   - Gated sparse cohorts: `Other / Special` income ($N=8$), `Academic degree` ($N=27$), `Co-op apartment` ($E < 20$), `65+ - M` ($E < 20$).

4. **Multi-Metric Evaluation with 95% Stratified Bootstrap CIs**:
   - **Discrimination Parity:** Subgroup ROC-AUC and PR-AUC.
   - **Calibration Fidelity:** Group Brier scores, quantile-binned ECE, Calibration Gap ($\bar{p} - \bar{y}$), and Calibration Ratio ($\bar{p} / \bar{y}$).
   - **Decision Disparities:** Approval, Review, and Rejection rates; Adverse Impact Ratio (AIR) under the EEOC 80% rule screening heuristic.
   - **Error Rate Parity:** Non-defaulter false denial rate ($\text{FPR}_{\text{rejected}}$) and defaulter false approval rate ($\text{FNR}_{\text{approved}}$).

5. **Observational Disparity Attribution (Non-Causal Potential Contributing Factors)**:
   - Evaluated empirical base-rate differences, noting an observed association where lower approval rates in younger cohorts (`< 25`, AIR = 0.655) and high-debt renters reflect higher underlying historical delinquency rates ($\bar{y} \approx 11\text{--}12\%$ vs $8.07\%$ average) rather than model-attributed probability distortion ($\text{Calibration Ratio} \approx 0.98\text{--}1.00$).
   - For cohorts where metrics met the screening benchmark, the observed metrics did not trigger the defined adverse-impact screening threshold for this cohort. AIR and 80% rule results serve as screening indicators for further review, not proof of unlawful discrimination or unfairness.
   - TreeSHAP attributions and observational analyses identify potential contributing factors and model-attributed contributions; they do not establish causality, root causes, or algorithmic bias.
   - Compared key covariate distributions as potential contributing factors: shorter employment tenures (`employment_years`), higher debt burdens (`credit_to_income`), and collateral asset ownership variations.

6. **Deterministic Governance Triage Rubric**:
   - Classified cohorts using project-defined monitoring thresholds: **13 `PASS`**, **3 `WARNING`**, **21 `INVESTIGATE`**, **4 `INSUFFICIENT_DATA`**.

7. **Artifacts, Runner Scripts & Expanded Test Suite**:
   - Automated test suite expanded to **111/111 passing tests** via `tests/test_phase8_fairness.py` (15 new tests covering guards, CIs, ECE, error parity, triage).
   - Generated `reports/fairness/fairness_metrics.json` and `reports/fairness/FAIRNESS_REPORT.md`.
   - Executable via `scripts/run_fairness_analysis.py --split test` and dedicated runner `scripts/run_fairness_report.py`.

---

## 28. Phase 9 Implementation Summary: Production MLOps & Model Lifecycle (Complete)

### Phase 9 Name
**Production MLOps, Model Packaging, Lifecycle Governance & Realized Drift Monitoring**

### Completed Deliverables:
1. **Model Packaging & Non-Circular SHA-256 Hashing (`src/mlops/bundle.py`)**:
   - Packaged production champion into `models/bundles/champion-v1.0.0/` containing model, preprocessor, calibrator, OOD detector, and `bundle_manifest.json`.
   - Built a two-tier non-circular manifest hashing algorithm eliminating hash circularity: artifact hashes -> canonical manifest without hash -> SHA-256 digest -> stored in final manifest.
   - Built tamper detection raising `ModelIntegrityError` upon any single-bit modification of model weights or manifest metadata.
   - Implemented `dry_run_self_test()` verifying end-to-end execution on synthetic applicant profiles.

2. **Decoupled 4-Dimension Version Provenance (`src/mlops/config.py`)**:
   - Separated model semantic versioning (`model_version = v1.0.0`), calibration versioning (`calibration_version = platt_v1.0.0`), feature pipeline versioning (`feature_pipeline_version = features_v1.0.0`), and policy versioning (`policy_version = illustrative_policy_v1`).

3. **PostgreSQL Model Registry & State Machine (`backend/models.py`, `src/mlops/registry.py`, `alembic/`)**:
   - Implemented `model_registry` and `model_lifecycle_events` tables with Alembic migration `e8a1d2c3b4a5_phase9_mlops_tables.py`.
   - Enforced single-active-champion constraint via database partial unique index and atomic two-phase application demotion.
   - Built emergency rollback mechanism (`manager.rollback_champion()`) restoring prior verified champion with zero downtime.

4. **Production Promotion Quality Gates Engine (`src/mlops/gates.py`)**:
   - Gate 1: Data/Schema (23 numerical boundaries validated, 0 failures).
   - Gate 2: Discrimination Performance (Test ROC-AUC = 0.6813 >= 0.6800, PR-AUC = 0.1607 >= 0.1550).
   - Gate 3: Calibration Quality (Test Brier = 0.0716 <= 0.0730, Ratio = 0.9932 in [0.90, 1.10], ECE = 0.0037 <= 0.0060).
   - Gate 4: Robustness & Reliability (8/8 deterministic edge cases pass without crashing, segment CR = 1.1997 < 1.35).
   - Gate 5: Fairness & Bias Screening (AIR screening heuristic under EEOC 80% rule with sample size guards).

5. **Delayed Outcome Tracking & Realized Drift (`src/mlops/outcomes.py`, `scripts/record_loan_outcomes.py`)**:
   - Established explicit repayment mapping chain: 90+ DPD / charge-off -> Y=1, paid off / settled -> Y=0, active <90 DPD -> censored / pending.
   - Implemented realized Brier score, ROC-AUC, and calibration ratio monitoring on mature cohorts with qualified alert tiers (CRITICAL, WARNING, INFO).

6. **Operational Probes & API Traceability (`backend/main.py`)**:
   - Added `/liveness` (process alive) and `/readiness` (database alive + champion bundle verified).
   - Preserved `/health` as 100% backward-compatible alias.
   - Updated `/assess` and `AssessmentAudit` to persist `bundle_id` and `bundle_hash` for complete audit traceability.
   - Added `/mlops/champion`, `/mlops/models`, `/mlops/promote`, `/mlops/rollback`, `/mlops/outcomes`.

7. **Automated CI Workflow & Comprehensive Test Suite (`.github/workflows/ci.yml`, `tests/test_phase9_mlops.py`)**:
   - GitHub Actions CI workflow executing migrations, bundle verification, gate evaluation, and backend/frontend tests.
   - 17/17 Phase 9 tests passing cleanly.

---

## 29. Future Roadmap

### P0 — High Value / Core Priorities
- Credit Scorecard representation (scaling calibrated PD to classic FICO-style 300–850 scores with Points to Double Odds).
- Weight of Evidence (WOE) and Information Value (IV) logistic scorecard baseline comparison.

### P1 — Medium Value / Industrial Polish
- Automated CI/CD pipeline running test suite and Alembic migrations on pull request.
- Prometheus / Grafana metrics exporter for real-time PSI, CSI, and OOD anomaly alert tracking.

### P2 — Optional / Advanced Explorations
- Champion/Challenger automated traffic routing.
- MLflow model registry and artifact versioning integration.

---

## 29. Interview Understanding

### The 2-Minute Elevator Pitch
> *"I built an explainable credit risk decision engine for retail loan origination using the Home Credit dataset. Rather than treating credit risk as a generic classification problem, my architecture strictly enforces the separation of concerns: Prediction is not Calibration, which is not Explanation, which is not Decision, which is not Persistence, which is not Counterfactual Simulation, which is not Distributional Anomaly Safeguards, which is not Fairness Governance.*  
> *I built a leakage-safe feature pipeline with domain ratios, trained an XGBoost model, and applied Platt scaling on validation log-odds to convert raw ranking scores into true probabilities of default, achieving a 67.2% reduction in Brier score on the untouched test set. I integrated TreeSHAP to generate mathematically exact attributions, translating them into regulatory-compliant, non-causal reason codes. A cost-sensitive decision policy categorizes loans into Low, Medium, and High risk tiers, routing borderline applicants to manual underwriting. To empower underwriters and applicants with scenario intelligence, I built an actionable what-if simulator and a deterministic counterfactual search engine running in ~11-15ms on warm cache without polluting audit records. To ensure production reliability, I engineered a Phase 7 robustness suite evaluating input boundaries, empirical prediction sensitivity distributions, decision boundary flips, 8 canonical edge-case stress benchmarks, guarded segment calibration ($N \ge 100, E \ge 10$), and a dual-layer out-of-distribution anomaly safeguard (quantile envelopes + Isolation Forest) achieving 1.35% test FPR and 100% outlier recall. In Phase 8, I engineered a production-grade fairness and bias audit engine evaluating model performance, calibration fidelity, decision distributions, and error-rate parity across 8 demographic and socioeconomic slices on 46,127 test applicants, with statistical sample/event guards ($N \ge 100, E \ge 20$), 95% stratified bootstrap confidence intervals, EEOC 80% rule screening heuristics, observational contributing factor analysis, and automated PASS/WARNING/INVESTIGATE triage. The entire system is productized with FastAPI, React 19, PostgreSQL audit persistence with Alembic migrations, and an automated test suite of 111 backend + 17 frontend tests (128 total passing tests)."*

### 12 Critical Technical Decisions & Rationale
1. **Decision Policy Separated from SHAP:** SHAP explains model internals; lending decisions must be governed by calibrated default probability and auditable policy thresholds.
2. **Platt Calibration on Validation Split:** Tree models with scale_pos_weight distort probabilities; calibration aligns outputs with empirical default rates without test-set leakage.
3. **67.2% Test Brier Score Reduction:** Validated calibrator generalization on 46,127 untouched test rows without refitting.
4. **Stratified 70/15/15 Splitting:** Ensured consistent 8.07% default representation across train, validation, and test partitions.
5. **Non-Causal Phrasing Everywhere:** Avoided false causal claims; reason codes, counterfactuals, and disparity findings describe statistical model attribution and "potential contributing factors" with mandatory disclaimers.
6. **In-Memory What-If & Counterfactual Isolation:** Simulation requests never create PostgreSQL audit records; audit ledgers are reserved strictly for binding `/assess` decisions.
7. **Vectorized Batched Candidate Inference:** Evaluates counterfactual candidate grids in unified matrix batches through the full feature pipeline in ~11–15ms.
8. **Normalized Relative Distance Metric ($D$):** Normalizes changes across disparate scales (e.g. $10,000 credit change vs 2-year employment shift) to ensure minimal real-world burden.
9. **Exclusion of Protected Demographics from Features & Actionable Search:** Sensitive attributes (age, gender, family status) are strictly excluded from model inputs and are immutable in scenario planning.
10. **Dual-Layer OOD Anomaly Safeguard Fitted Strictly on Training Data:** Combines non-parametric quantile envelopes and Isolation Forest anomaly scoring to protect against extreme outliers (100% recall) with a low 1.35% in-distribution false-positive rate, acting as an advisory underwriter guard without fabricating PDs.
11. **Empirical Fairness Discovery with Statistical Guards ($N \ge 100, E \ge 20$):** Suppresses noisy point estimates in small cohorts, uses 95% stratified bootstrap CIs, and evaluates the EEOC 80% rule as an exploratory screening heuristic rather than legal proof of non-compliance.
12. **Comprehensive Test Suite (111 Backend Tests):** 100% passing test coverage across database, API, ML inference, calibration, SHAP, fairness, what-if simulation, counterfactual search, input boundaries, sensitivity, and OOD detection.

---

## 30. Resume Claims

The following bullet points are empirically verified and ready for professional use:

- *Architected an explainable credit risk decision engine predicting loan default probability (PD) using XGBoost, Platt calibration, and TreeSHAP across 307,000+ loan applications.*
- *Implemented Platt probability calibration on validation log-odds, achieving a **67.2% reduction in Brier score** (from 0.2186 to 0.0716) on a completely untouched test set of 46,127 applications while maintaining 0.6813 ROC-AUC.*
- *Designed an auditable business decision policy establishing risk bands (Low < 10%, Medium 10–20%, High >= 20%) with monotonic empirical default escalation (5.39% $\to$ 13.45% $\to$ 25.63%).*
- *Integrated TreeSHAP local attributions to generate regulatory-compliant, non-causal reason codes for adverse action and protective disclosures.*
- *Engineered a deterministic counterfactual search engine and what-if simulation pipeline evaluating actionable applicant scenarios under a normalized distance metric in ~11–15ms on warm cache, enforcing non-causal disclaimers and database audit isolation.*
- *Constructed a Dual-Layer Out-of-Distribution (OOD) anomaly safeguard combining empirical quantile envelopes and multivariate Isolation Forests, achieving **1.35% test false-positive rate** and **100% synthetic outlier recall** as an advisory underwriting safeguard.*
- *Evaluated local prediction sensitivity distributions (median $\Delta$PD: 0.00000, P95 $\Delta$PD: 0.00714) and quantified decision boundary flips (2.78% near 10% cutoff, 4.17% near 20% cutoff) to verify model stability.*
- *Engineered a production-grade fairness and bias audit engine (`src/fairness.py`) evaluating discrimination parity, probability calibration, decision distributions, and error-rate parity across 8 demographic and socioeconomic dimensions on 46,127 held-out test applications.*
- *Enforced statistical sample ($N \ge 100$) and default event ($E \ge 20$) guardrails with 95% stratified bootstrap confidence intervals, evaluating the EEOC 80% rule as an exploratory screening heuristic and diagnosing observational contributing factors (tenure and debt-burden shifts).*
- *Productized an asynchronous FastAPI REST service and interactive React 19 dashboard featuring synthetic sample presets, dynamic policy boundary gauges, and interactive scenario simulators.*
- *Engineered an immutable PostgreSQL audit ledger managed via Alembic and Docker Compose, recording applicant snapshots, decision outcomes, and model versioning with 503 fail-safe enforcement.*
- *Authored a comprehensive test suite of **111 automated unit and integration tests** (128 total with frontend) covering preprocessing, calibration, SHAP, policy rules, database persistence, history APIs, demographic fairness, counterfactual intelligence, input boundaries, and OOD detection.*

---

## 31. Exact Current State Summary

## CURRENT STATE SNAPSHOT

- **Dataset:** Home Credit Default Risk (`application_train.csv`, 307,511 rows, 50 selected raw features, public proxy data).
- **Target:** `TARGET` (Binary: `0` = non-default, `1` = default; 8.07% positive class rate).
- **Best Model:** Candidate XGBoost (`n_estimators=350`, `max_depth=4`, `learning_rate=0.05`, `scale_pos_weight=11.39`).
- **Best Discrimination Metric:** Held-out Test ROC-AUC: **0.6813** | Test PR-AUC: **0.1607** | KS Statistic: **0.2636**.
- **Calibration:** Sigmoid / Platt scaling fit on validation split; Test Brier Score: **0.071610** (67.2% error reduction).
- **SHAP:** TreeSHAP (`shap.TreeExplainer`) generating exact local attributions and non-causal reason codes.
- **Risk Policy:** 3-Tier Policy (`illustrative_policy_v2`, with hard rules ahead of the PD bands): `PD < 0.10` $\to$ APPROVE (5.39% default rate); `0.10 <= PD < 0.20` $\to$ MANUAL_REVIEW (13.45% default rate); `PD >= 0.20` $\to$ REJECT (25.63% default rate).
- **Scenario Intelligence:** What-If Simulator and Deterministic Counterfactual Search (`src/counterfactual.py`) with batched inference (~11–15ms warm), normalized relative distance ranking, in-memory execution, and strict non-causal disclaimers.
- **Fairness & Bias Governance:** Production-grade `FairnessAuditEngine` (`src/fairness.py`, `scripts/run_fairness_analysis.py`, `scripts/run_fairness_report.py`); evaluated across 8 dimensions (Age, Gender, Marital Status, Income/Pensioner, Education, Housing, Region Distress, Intersectional); documented in `reports/fairness/FAIRNESS_REPORT.md` and `reports/fairness/fairness_metrics.json`.
- **Governance:** Comprehensive Model Card published in `docs/model_card.md` covering MRM principles; Robustness report in `reports/robustness/ROBUSTNESS_REPORT.md` and `docs/robustness.md`; Fairness audit report in `reports/fairness/FAIRNESS_REPORT.md`.
- **Robustness & OOD:** Input boundary validation (23/23 passed), local prediction sensitivity analysis (median $\Delta$PD = 0.00000), 8-profile edge-case benchmark suite (100% valid), guarded segment disparity analysis ($N \ge 100, E \ge 10$), and dual-layer OOD anomaly detection (`models/ood_detector.joblib`, 1.35% test FPR, 100% outlier recall).
- **Backend:** FastAPI 0.115+ (`GET /health`, `GET /presets`, `POST /assess`, `GET /history`, `GET /history/{id}`, `POST /assess/batch`, `POST /assess/simulate`, `POST /assess/counterfactual`) with Pydantic v2 validation and optional `enable_ood` advisory assessment.
- **Frontend:** React 19 + Vite 8 interactive single-page application with synthetic sample presets, TreeSHAP charts, Audit History Ledger, Policy Boundary Visualizer, What-If Simulator, and Counterfactual Panel.
- **Database:** PostgreSQL 16 Alpine via Docker Compose (host port 5433) with persistent volume; SQLAlchemy 2.0 ORM; Alembic migration tracking.
- **Monitoring:** Implemented in `src/monitoring.py` via Population Stability Index (PSI); baseline validation vs test PSI: `0.0002` (stable); stressed batch PSI: `0.5904`.
- **Test Suite:** **111/111 automated backend tests + 17 frontend contract tests passing** (100% pass rate, 128 total passing tests).
- **Current Phase:** **Phase 9 COMPLETE**.

---

## 32. Source of Truth

> **This document describes the repository as it exists at the time of generation (Phase 9 Complete, September 2026). When future changes are made, this document should be updated.**



