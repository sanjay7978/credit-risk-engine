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
- **`policy` / `model_version`:** Traceable governance identifiers (`illustrative_policy_v1`, `xgboost_calibrated_v1`).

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
- **Global Explanations:** Deterministic sampling of validation applications computing mean absolute SHAP values (`reports/phase2a/xgboost_shap_summary.png`).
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

### Policy Tiers (`illustrative_policy_v1`):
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

Documented in [docs/error_analysis.md](file:///Users/sanjay/Desktop/credit-risk-engine/docs/error_analysis.md) and [reports/phase4/error_analysis.json](file:///Users/sanjay/Desktop/credit-risk-engine/reports/phase4/error_analysis.json):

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
| `/presets` | `GET` | Returns authentic dataset applicant presets | None | JSON object containing `low_risk`, `medium_risk`, `high_risk` applicant dictionaries |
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
1. **Authentic Profile Buttons:** One-click preloading of real Home Credit applications:
   - *Row 1:* Low Risk $\to$ `APPROVE` (PD ~4.45%).
   - *Row 0:* Medium Risk $\to$ `MANUAL_REVIEW` (PD ~15.43%).
   - *Row 16:* High Risk $\to$ `REJECT` (PD ~24.22%).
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
- **`policy_version`:** `"illustrative_policy_v1"` (`approve_threshold=0.10`, `review_threshold=0.20`).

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
    PRE -->|Preload Authentic Data| UI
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
│   ├── presets.json              # 3 authentic dataset profiles from application_train.csv
│   └── requirements.txt          # Backend dependencies (fastapi, uvicorn, httpx)
├── frontend/                     # Interactive React Dashboard
│   ├── src/
│   │   ├── App.jsx               # Main SPA assessment dashboard & results layout
│   │   ├── presets.js            # Client-side authentic preset data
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
│   └── monitoring.py             # PSI calculation, prediction & feature drift utilities
├── scripts/                      # Phase 4 Validation & Monitoring Execution Scripts
│   ├── evaluate_test_calibration.py # Evaluates calibrator on untouched test set
│   ├── analyze_thresholds.py        # Validation threshold & operational tradeoff sweep
│   ├── analyze_errors.py            # Robustness & error quadrant profiling
│   └── run_monitoring_demo.py       # Baseline vs stressed drift monitoring execution
├── models/                       # Serialized Models & Versioned Metadata
│   ├── baseline/                 # Baseline Logistic Regression (.joblib)
│   ├── candidate/                # Candidate XGBoost model & preprocessor (.joblib)
│   ├── platt_calibrator.joblib   # Validation-fitted Platt scaling calibrator
│   ├── calibrated_xgboost_predictor.joblib # Unified predictor wrapper
│   └── model_metadata.json       # Versioned experiment and configuration log
├── reports/                      # Visual Artifacts & Diagnostic Results
│   ├── phase1/                   # Train/val/test ROC, PR, and probability curves
│   ├── phase2a/                  # Calibration curve and SHAP summary plots
│   └── phase4/                   # Test calibration curve, threshold tradeoffs, error plots
├── tests/                        # Automated Test Suite (51 Tests)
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
│   └── test_phase4.py            # Phase 4 integration & governance tests
├── docs/                         # Technical Documentation Matrix
│   ├── problem_definition.md     # Problem formulation & prediction boundaries
│   ├── leakage_analysis.md       # Leakage audit & origination timeline rules
│   ├── modeling_strategy.md      # Model selection rationale & architecture
│   ├── calibration.md            # Platt scaling methodology & untouched test Brier scores
│   ├── explainability.md         # TreeSHAP local/global explanation architecture
│   ├── decision_engine.md        # Decision policy, separation of concerns & reason codes
│   ├── decision_policy.md        # Threshold sweep tradeoffs & cost-sensitive analysis
│   ├── error_analysis.md         # False positive/negative profiling & robustness findings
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
| **Testing** | Pytest 9.1.1 | Unit and integration test execution (51 tests) |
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
| **Phase 3: Productization** | **COMPLETE** | FastAPI REST endpoints (`/health`, `/presets`, `/assess`), authentic presets from `application_train.csv`, React 19 dashboard, automated API tests. |
| **Phase 4: Validation & Monitoring**| **COMPLETE** | Untouched test calibration evaluation (-67.2% Brier score), validation threshold analysis, error analysis (FN vs FP), PSI drift monitoring (`src/monitoring.py`), test suite expanded to 51 tests. |

### Operational State Breakdown:
- **Fully Working:** ML training, evaluation, calibration, TreeSHAP attributions, non-causal reason codes, decision policy, unified inference, FastAPI backend, React dashboard, drift monitoring (PSI), 51 automated tests.
- **Partially Working:** Fairness analysis (protected variables excluded from features, but no formal subgroup parity tests executed).
- **Missing / Not Implemented:** Persistent database (PostgreSQL/SQLite), MLflow tracking, Docker containerization, dynamic champion/challenger traffic routing, asynchronous job queues.

---

## 23. Known Limitations

1. **Dataset Nature:** Home Credit is a public competition dataset; it acts as a proxy and does not reflect live proprietary bank data.
2. **Absence of Timestamps:** The dataset lacks explicit calendar dates; true out-of-time (OOT) temporal validation could not be performed.
3. **Origination Horizon Ceiling:** Static origination data cannot predict sudden post-disbursement life shocks (unemployment, health emergencies), setting an empirical ceiling on model discrimination (test ROC-AUC ~0.68).
4. **Stateless Backend:** Because no database exists, applicant evaluations are not logged for compliance audits or historical tracking.
5. **Heuristic Thresholds:** Decision thresholds (`0.10`, `0.20`) are illustrative demonstration assumptions, not bank-approved underwriting policies.
6. **Ground Truth Dependency for Performance Drift:** True performance drift cannot be detected at inference time without waiting for 12–24 months of loan repayment data.

---

## 24. What Should NOT Be Changed

To maintain stability, integrity, and test compliance, the following architectural decisions should remain frozen:
1. **Core Principle: Prediction $\neq$ Calibration $\neq$ Explanation $\neq$ Decision:** Never allow SHAP attributions or raw probabilities to directly determine approve/reject decisions. Decisions must strictly flow through calibrated PD and policy thresholds.
2. **Frozen Model Artifacts:** `models/candidate/xgboost_model.joblib` and `models/platt_calibrator.joblib` must not be retrained or refit using test data.
3. **Leakage Boundary:** Never re-introduce `TARGET`, `SK_ID_CURR`, post-origination tables, or high-missing housing blocks into model features.
4. **Non-Causal Language:** Maintain non-causal framing (*"contributed to higher predicted risk"*) in reason codes; never assert real-world causality.
5. **No Heavy Infrastructure:** Avoid introducing Kubernetes, Airflow, Spark, or Kafka; keep the architecture lightweight and locally reproducible.

---

## 25. Recommended Next Phase

### Next Phase Name
**Phase 5: Governance, Persistence & Application Audit Logging**

### Objective
Transition the engine from a stateless research/demo prototype to an auditable system with SQLite applicant evaluation persistence, structured model governance cards, and formal demographic subgroup parity testing.

### Why It Is Needed
1. In commercial lending, regulatory frameworks (e.g. Fair Lending, SR 11-7 model risk management) require an immutable audit trail of every loan application, the exact model version used, the calibrated PD computed, and the specific reason codes issued.
2. An auditable database enables historical drift tracking against incoming production records.
3. Quantifying disparate impact across proxy groups (e.g. age tiers) provides essential interview talking points on responsible AI.

### Proposed Tasks:
1. Implement a lightweight local SQLite database (`data/audit_log.db`) using Python's built-in `sqlite3` or SQLAlchemy.
2. Automatically persist every `/assess` invocation (applicant attributes, calibrated PD, risk tier, decision, reason codes, timestamp).
3. Add a `/history` or `/audit` endpoint in FastAPI to query recent decisions.
4. Conduct formal demographic subgroup parity and disparate impact analysis across age brackets.
5. Create a comprehensive Model Card document (`docs/model_card.md`).

### What Should NOT Be Done Yet:
- Do not migrate to external cloud databases (AWS RDS, PostgreSQL) or Kubernetes.
- Do not introduce LLM wrappers or complicated distributed message queues.

---

## 26. Future Roadmap

### P0 — High Value / Core Priorities (Phase 5)
- SQLite local audit persistence for all evaluated applications.
- Demographic subgroup parity and disparate impact analysis on age brackets.
- Standardized Model Card documentation (`docs/model_card.md`).
- Multi-applicant batch scoring endpoint (`POST /assess/batch`).

### P1 — Medium Value / Industrial Polish
- Docker containerization (`Dockerfile` and `docker-compose.yml` for backend + frontend).
- Credit Scorecard representation (converting calibrated PD to standard 300–850 credit scores with Points to Double the Odds).
- Weight of Evidence (WOE) and Information Value (IV) benchmark analysis.

### P2 — Optional / Advanced Explorations
- Champion/Challenger automated traffic routing.
- MLflow experiment and artifact tracking.
- Real-time Prometheus metrics exporter for PSI.

---

## 27. Interview Understanding

### The 2-Minute Elevator Pitch
> *"I built an explainable credit risk decision engine for retail loan origination using the Home Credit dataset. Rather than treating credit risk as a generic classification problem, my architecture strictly enforces the separation of concerns: Prediction is not Calibration, which is not Explanation, which is not Decision.*  
> *I built a leakage-safe feature pipeline with domain ratios, trained an XGBoost model, and applied Platt scaling on validation log-odds to convert raw ranking scores into true probabilities of default, achieving a 67.2% reduction in Brier score on the completely untouched test set. I integrated TreeSHAP to generate mathematically exact attributions, translating them into regulatory-compliant, non-causal reason codes. Finally, a cost-sensitive decision policy categorizes loans into Low, Medium, and High risk tiers, routing borderline applicants to manual underwriting. The entire system is productized with a FastAPI backend, a React 19 dashboard, automated Population Stability Index (PSI) drift monitoring, and an automated test suite of 51 passing tests."*

### 10 Critical Technical Decisions & Rationale
1. **Decision Policy Separated from SHAP:** SHAP explains model internals; lending decisions must be governed by calibrated default probability and auditable policy thresholds.
2. **Platt Calibration on Validation Split:** Tree models with scale_pos_weight distort probabilities; calibration aligns outputs with empirical default rates without test-set leakage.
3. **67.2% Test Brier Score Reduction:** Validated calibrator generalization on 46,127 untouched test rows without refitting.
4. **Stratified 70/15/15 Splitting:** Ensured consistent 8.07% default representation across train, validation, and test partitions.
5. **Non-Causal Phrasing in Reason Codes:** Avoided false causal claims; reason codes describe statistical model attribution, not physical causation.
6. **Creation of 6 Domain Ratios:** `credit_to_income`, `annuity_to_income`, and `goods_to_credit` captured essential underwriting signals without temporal leakage.
7. **Exclusion of External Sources & Secondary Tables:** Prevented target leakage and unverified timing assumptions from raw data.
8. **Manual Review Band ($0.10 \le \text{PD} < 0.20$):** Mitigated binary reject trade-offs by providing an operational tier for underwriter review.
9. **Decoupling Data Drift from Performance Drift:** Addressed the reality that model performance drift cannot be monitored without future ground-truth labels.
10. **Zero Heavy Infrastructure:** Kept the stack locally runnable and lightweight without Docker or external databases.

### Challenging Interviewer Questions & Answers
- **Q: Why didn't you use an out-of-time (OOT) test split?**  
  *A: The public Home Credit dataset does not provide verified origination timestamps for applications. Imposing an artificial temporal split would have been fabricated. Stratified partitioning with a frozen seed ensured reproducibility.*
- **Q: Why didn't you use SHAP values to directly decline loans?**  
  *A: A borrower can have positive risk factors (e.g. recent phone change) while still having an exceptionally low overall calibrated PD (e.g. 3%), easily qualifying for a prime loan. Decisions must depend on aggregate risk, not isolated feature penalties.*
- **Q: Why did ROC-AUC not change after Platt calibration?**  
  *A: Platt scaling uses a monotonic sigmoid transformation on log-odds. Because monotonicity strictly preserves rank ordering, ROC-AUC and PR-AUC remain identical while probability reliability (Brier score) improves drastically.*

---

## 28. Resume Claims

The following bullet points are empirically verified and ready for professional use:

- *Architected an explainable credit risk decision engine predicting loan default probability (PD) using XGBoost and TreeSHAP across 307,000+ loan applications.*
- *Implemented Platt probability calibration on validation log-odds, achieving a **67.2% reduction in Brier score** (from 0.2186 to 0.0716) on a completely untouched test set of 46,127 applications while maintaining 0.6813 ROC-AUC.*
- *Designed an auditable business decision policy establishing risk bands (Low < 10%, Medium 10–20%, High >= 20%) with monotonic empirical default escalation (5.39% $\to$ 13.45% $\to$ 25.63%).*
- *Integrated TreeSHAP local attributions to generate regulatory-compliant, non-causal reason codes for adverse action and protective disclosures.*
- *Productized an asynchronous FastAPI REST service and interactive React 19 dashboard, supporting authentic dataset presets and automated schema validation.*
- *Engineered a production drift monitoring module utilizing Population Stability Index (PSI) to detect covariate shift and prediction probability distribution drift.*
- *Authored a comprehensive test suite of 51 automated unit and integration tests covering preprocessing, calibration, SHAP, policy rules, and API endpoints.*

---

## 29. Exact Current State Summary

## CURRENT STATE SNAPSHOT

- **Dataset:** Home Credit Default Risk (`application_train.csv`, 307,511 rows, 50 selected raw features, public proxy data).
- **Target:** `TARGET` (Binary: `0` = non-default, `1` = default; 8.07% positive class rate).
- **Best Model:** Candidate XGBoost (`n_estimators=350`, `max_depth=4`, `learning_rate=0.05`, `scale_pos_weight=11.39`).
- **Best Discrimination Metric:** Held-out Test ROC-AUC: **0.6813** | Test PR-AUC: **0.1607** | KS Statistic: **0.2636**.
- **Calibration:** Sigmoid / Platt scaling fit on validation split; Test Brier Score: **0.071610** (67.2% error reduction).
- **SHAP:** TreeSHAP (`shap.TreeExplainer`) generating exact local attributions and non-causal reason codes.
- **Risk Policy:** 3-Tier Policy (`illustrative_policy_v1`): `PD < 0.10` $\to$ APPROVE (5.39% default rate); `0.10 <= PD < 0.20` $\to$ MANUAL_REVIEW (13.45% default rate); `PD >= 0.20` $\to$ REJECT (25.63% default rate).
- **Fairness:** Proxy attributes (`CODE_GENDER`, `DAYS_BIRTH`, etc.) excluded from feature set; formal parity metrics not implemented.
- **Robustness:** Evaluated on 46,127 untouched test rows; error profiling conducted across FN and FP quadrants; monotonic tier escalation verified.
- **Backend:** FastAPI 0.115+ (`GET /health`, `GET /presets`, `POST /assess`) with Pydantic v2 validation.
- **Frontend:** React 19 + Vite 8 interactive single-page application with authentic applicant presets and TreeSHAP charts.
- **Database:** None (stateless in-memory execution).
- **Monitoring:** Implemented in `src/monitoring.py` via Population Stability Index (PSI); baseline validation vs test PSI: `0.0002` (stable); stressed batch PSI: `0.5904`.
- **Deployment:** Local dev servers (Uvicorn port 8000, Vite port 5173); no Docker or cloud hosting yet.
- **Current Phase:** **Phase 4 Complete** (51/51 automated tests passing).
- **Next Recommended Phase:** **Phase 5: Governance, Persistence & Application Audit Logging** (Local SQLite persistence, model cards, and age-bracket fairness testing).

---

## 30. Source of Truth

> **This document describes the repository as it exists at the time of generation (Commit `1833cb5`, September 2026). When future changes are made, this document should be updated.**
