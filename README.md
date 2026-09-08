# Explainable Credit Risk & Loan Default Decision Engine

<p align="center">
  <img src="https://img.shields.io/badge/python-3.14%2B-blue?logo=python" alt="Python" />
  <img src="https://img.shields.io/badge/FastAPI-0.115%2B-009688?logo=fastapi" alt="FastAPI" />
  <img src="https://img.shields.io/badge/React-19-61DAFB?logo=react" alt="React" />
  <img src="https://img.shields.io/badge/XGBoost-3.4%2B-eb5424" alt="XGBoost" />
  <img src="https://img.shields.io/badge/SHAP-TreeSHAP-ff69b4" alt="SHAP" />
  <img src="https://img.shields.io/badge/tests-51%2F51%20passing-brightgreen" alt="Tests" />
  <img src="https://img.shields.io/badge/license-MIT-lightgrey" alt="License" />
</p>

An end-to-end, production-grade AI/ML system for estimating **Probability of Default (PD)** at loan origination, calibrating risk probabilities, explaining individual predictions with TreeSHAP, converting risk estimates into transparent lending decisions, and monitoring distribution drift in production.

> [!NOTE]
> **Project Status:** **Phase 1, Phase 2, Phase 3, and Phase 4 Complete**  
> **Backend:** FastAPI REST service with automated schema validation and missing-value delegation  
> **Frontend:** React + Vite interactive assessment dashboard with authentic dataset presets  
> **Validation & Monitoring:** Untouched test calibration, validation threshold analysis, error profiling, and PSI drift monitoring (`src/monitoring.py`)  
> **Test Coverage:** 51 passing unit and integration tests covering the entire pipeline  
> **Dataset:** Home Credit Default Risk (public origination data)  
> **Scope:** High-rigor portfolio MVP demonstrating industrial ML engineering, calibrated risk modeling, and model governance.

---

## Table of Contents

- [1. Executive Summary](#1-executive-summary)
- [2. Architectural Principle: Separation of Concerns](#2-architectural-principle-separation-of-concerns)
- [3. System Architecture](#3-system-architecture)
- [4. Quickstart & Local Setup](#4-quickstart--local-setup)
- [5. Project Phases & Status](#5-project-phases--status)
- [6. Empirical Benchmark & Model Evaluation](#6-empirical-benchmark--model-evaluation)
- [7. Final Untouched Test-Set Calibration](#7-final-untouched-test-set-calibration)
- [8. Explainability & Non-Causal Reason Codes](#8-explainability--non-causal-reason-codes)
- [9. Business Decision Policy & Threshold Analysis](#9-business-decision-policy--threshold-analysis)
- [10. Model Robustness & Error Analysis](#10-model-robustness--error-analysis)
- [11. Production Drift Monitoring (PSI)](#11-production-drift-monitoring-psi)
- [12. API Specification & Endpoints](#12-api-specification--endpoints)
- [13. Interactive Dashboard (Frontend)](#13-interactive-dashboard-frontend)
- [14. Repository Structure & Documentation Matrix](#14-repository-structure--documentation-matrix)
- [15. Testing Suite](#15-testing-suite)
- [16. Disclaimers & Limitations](#16-disclaimers--limitations)

---

## 1. Executive Summary

Traditional credit scoring often suffers from two major flaws: black-box opacity and miscalibrated probability estimates. This project solves both by delivering a leakage-safe decision pipeline that answers four critical origination questions:

1. **Prediction:** Given information legitimately available at loan origination, what is the applicant's raw risk score?
2. **Calibration:** What is the statistically reliable Probability of Default (PD) matching empirical default rates?
3. **Explainability:** Which specific borrower factors drove the risk score higher or lower according to TreeSHAP?
4. **Governance & Decisioning:** What action should the underwriting policy recommend (`APPROVE`, `MANUAL_REVIEW`, `REJECT`) based on audited risk appetite thresholds?

---

## 2. Architectural Principle: Separation of Concerns

A cornerstone of this system is the strict architectural separation between statistical prediction, probability calibration, model explanation, and business policy execution:

$$\text{Prediction} \neq \text{Calibration} \neq \text{Explanation} \neq \text{Decision}$$

| Concern | Engine Component | Core Question Answered | Output Type |
|---|---|---|---|
| **Prediction** | Candidate XGBoost Model | How does this applicant rank relative to historical defaults? | Raw probability score `[0, 1]` |
| **Calibration** | Platt Scaling (Validation-fit) | What is the statistically reliable default probability? | Calibrated PD `[0, 1]` |
| **Explanation** | TreeSHAP Explainer | Which feature weights moved the score away from baseline? | Numeric SHAP attributions |
| **Interpretation** | Reason Code Engine | How can we articulate top model factors for humans without claiming causality? | Non-causal reason statements |
| **Risk Tiering** | Decision Policy | Which risk tier does this calibrated PD fall into? | `LOW`, `MEDIUM`, `HIGH` |
| **Decision** | Decision Policy | What action should the business take under current risk tolerances? | `APPROVE`, `MANUAL_REVIEW`, `REJECT` |

> [!IMPORTANT]
> **Why SHAP does not decide loans:**  
> SHAP values explain *internal model behavior* relative to the population mean. A borrower may have positive risk factors (e.g. recent phone change) while maintaining an exceptionally low overall calibrated default risk (e.g. 3.2% PD), which easily warrants approval. Policy decisions must be governed strictly by calibrated PD and auditable business thresholds, never ad-hoc attribution heuristics.

---

## 3. System Architecture

```mermaid
flowchart TD
    A[Applicant Data] --> B[FastAPI /assess Schema Validation]
    B --> C[Leakage-Safe Preprocessing & Imputation]
    C --> D[Candidate XGBoost Model]
    D --> E[Raw Probability Score]
    E --> F[Validation-Fit Platt Calibrator]
    F --> G[Calibrated Probability of Default PD]
    
    G --> H[TreeSHAP Explainer]
    H --> I[Non-Causal Reason Code Engine]
    I --> J[Adverse & Protective Factors]
    
    G --> K[Cost-Sensitive Decision Policy]
    K --> L{Policy Thresholds}
    L -->|PD < 10%| M[APPROVE - Low Risk]
    L -->|10% <= PD < 20%| N[MANUAL REVIEW - Medium Risk]
    L -->|PD >= 20%| O[REJECT - High Risk]
    
    J --> P[React 19 Interactive Dashboard]
    M --> P
    N --> P
    O --> P

    G -.-> Q[src/monitoring.py]
    Q -.-> R[Population Stability Index PSI]
    Q -.-> S[Prediction Drift Alerts]
```

---

## 4. Quickstart & Local Setup

### Prerequisites
- Python 3.10+ (tested on Python 3.14)
- Node.js 18+ and npm

### 1. Clone & Setup Python Virtual Environment
```bash
git clone https://github.com/sanjay7978/credit-risk-engine.git
cd credit-risk-engine

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -r backend/requirements.txt
```

### 2. Start FastAPI Backend
```bash
PYTHONPATH=. uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```
* Interactive Swagger Docs: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
* Health Check: [http://127.0.0.1:8000/health](http://127.0.0.1:8000/health)

### 3. Start React Frontend Dashboard
```bash
cd frontend
npm install
npm run dev
```
* Dashboard Application: [http://127.0.0.1:5173](http://127.0.0.1:5173)

### 4. Run Full Automated Test Suite
```bash
PYTHONPATH=. pytest -v
```
*(51 passed across all unit, preprocessing, calibration, SHAP, policy, API, and monitoring tests)*

---

## 5. Project Phases & Status

- [x] **Phase 1: Core Credit Risk ML Engine**
  - Leakage analysis & feature availability verification at loan origination.
  - Stratified train (70%) / validation (15%) / test (15%) split across 307,511 applicants.
  - Leakage-safe preprocessing pipeline with median/most-frequent imputation and domain feature engineering.
  - Logistic Regression baseline vs. tuned Candidate XGBoost classifier.
  - Held-out test evaluation: XGBoost achieved **0.6813 ROC-AUC** and **0.1607 PR-AUC** (vs. 0.6570 / 0.1405 for baseline).
- [x] **Phase 2A: Probability Calibration**
  - Reliability curve analysis on held-out validation split.
  - Sigmoid/Platt scaling fit on raw log-odds.
  - Brier score reduced drastically from **0.2188 to 0.0711** (-67.5% reduction) while perfectly preserving ROC-AUC discrimination.
- [x] **Phase 2B: Explainability & Decision Engine**
  - TreeSHAP attribution layer generating exact feature contributions.
  - Regulatory-compliant, non-causal reason code generator (distinguishing adverse vs. protective factors).
  - Configurable `DecisionPolicy` with versioned policy metadata (`illustrative_policy_v1`).
  - Unified `assess_applicant()` inference pipeline.
- [x] **Phase 3: Productization & Interactive Application**
  - High-performance FastAPI REST API (`/health`, `/presets`, `/assess`).
  - Strict Pydantic input schemas delegating optional missing fields to Phase 1 imputers.
  - Three authentic presets directly sourced from `application_train.csv` (Row 1 $\to$ Low Risk, Row 0 $\to$ Medium Risk, Row 16 $\to$ High Risk).
  - Premium React 19 + Vite dashboard featuring dynamic TreeSHAP waterfalls, risk callout banners, and calibrated gauge displays.
- [x] **Phase 4: Model Validation, Monitoring & Production Readiness**
  - **Untouched Test-Set Calibration:** Evaluated frozen Platt calibrator on 46,127 untouched test applications, demonstrating a genuine **67.2% reduction in Brier score** (`0.0716` vs `0.2186`) without refitting.
  - **Threshold & Decision Policy Analysis:** Granular threshold sweep exclusively on validation data assessing precision, recall, and portfolio approval trade-offs under illustrative cost assumptions.
  - **Model Robustness & Error Profiling:** In-depth diagnosis of False Negatives (unobserved shocks) vs. False Positives (high statistical risk with unmeasured mitigants); confirmed strict default rate monotonicity across policy tiers (5.39% $\to$ 13.45% $\to$ 25.63%).
  - **Lightweight Drift Monitoring (`src/monitoring.py`):** Implemented Population Stability Index (PSI) with documented industry heuristics, tracking prediction drift and covariate shift.
  - **Test Suite Expansion:** Added unit and integration tests bringing total test coverage to **51/51 passing tests**.

---

## 6. Empirical Benchmark & Model Evaluation

Models were evaluated on a held-out test split of 46,127 real applications with an empirical default rate of 8.07%.

| Model | Evaluation Split | ROC-AUC ↑ | PR-AUC ↑ | Brier Score ↓ | KS Statistic ↑ | Precision (@0.5) | Recall (@0.5) |
|---|---|---:|---:|---:|---:|---:|---:|
| **Logistic Regression (Baseline)** | Validation | 0.6677 | 0.1520 | 0.2313 | 0.2482 | 0.1248 | 0.6407 |
| **XGBoost (Candidate)** | Validation | **0.6927** | **0.1740** | **0.2188** | **0.2775** | **0.1364** | **0.6187** |
| Logistic Regression (Baseline) | Held-Out Test | 0.6570 | 0.1405 | 0.2312 | 0.2364 | 0.1228 | 0.6214 |
| **XGBoost (Candidate)** | Held-Out Test | **0.6813** | **0.1607** | **0.2186** | **0.2636** | **0.1346** | **0.6007** |

---

## 7. Final Untouched Test-Set Calibration

While Phase 2A fit Platt scaling on validation log-odds, Phase 4 evaluated the **frozen calibrator on the completely untouched test set** (46,127 applications, 3,724 defaults) without refitting or tuning.

```bash
PYTHONPATH=. python -m scripts.evaluate_test_calibration
```

| Evaluation Split | Model Configuration | ROC-AUC | PR-AUC | Brier Score (Reliability) | Brier Improvement |
|---|---|---:|---:|---:|---:|
| **Validation (Phase 2A Fit)** | Raw XGBoost | 0.6927 | 0.1740 | 0.218817 | Baseline |
| **Validation (Phase 2A Fit)** | Calibrated XGBoost | **0.6927** | **0.1740** | **0.071068** | -67.5% |
| **Untouched Test (Phase 4)** | Raw XGBoost | 0.6813 | 0.1607 | 0.218627 | Baseline |
| **Untouched Test (Phase 4)** | Calibrated XGBoost | **0.6813** | **0.1607** | **0.071610** | **-67.2%** |

*Key Findings:*
1. **Genuine Generalizability:** The calibrated Brier score on the untouched test set (`0.071610`) closely matches the validation split (`0.071068`), proving that Platt scaling generalizes without overfitting.
2. **Discrimination Preserved:** ROC-AUC and PR-AUC are identical before and after calibration because sigmoid transformation is strictly monotonic.
3. **Artifacts:** Detailed results in `reports/phase4/test_calibration_results.json` and reliability plot in `reports/phase4/test_calibration_curve.png`.

---

## 8. Explainability & Non-Causal Reason Codes

The system uses `shap.TreeExplainer` on the uncalibrated tree ensemble to calculate exact Shapley values $\phi_i$ for each applicant:

$$f(x) = \phi_0 + \sum_{i=1}^M \phi_i$$

### Strict Non-Causal Framing
Adverse action notices require explaining model factors to applicants without misleading them about causality:
- **Correct Non-Causal Language:** *"A higher credit-to-income ratio contributed to higher predicted risk in the model."*
- **Prohibited Causal Language:** *"Your credit-to-income ratio caused your loan to default."*

The reason code engine parses top positive SHAP attributions into **Adverse Factors** and negative attributions into **Protective Factors**.

---

## 9. Business Decision Policy & Threshold Analysis

The `DecisionPolicy` ([DecisionPolicy](file:///Users/sanjay/Desktop/credit-risk-engine/src/decision.py)) converts calibrated default probability into standard operational tiers using illustrative thresholds:

| Calibrated PD Range | Risk Tier | Decision Action | Operational Treatment | Portfolio Share (Val) | Empirical Default Rate |
|---|---|---|---|---:|---:|
| $\text{PD} < 10.0\%$ | `LOW` | `APPROVE` | Standard automated loan origination. | **73.51%** | **5.39%** |
| $10.0\% \le \text{PD} < 20.0\%$ | `MEDIUM` | `MANUAL_REVIEW` | Routed to underwriter; secondary document check. | **21.99%** | **13.45%** |
| $\text{PD} \ge 20.0\%$ | `HIGH` | `REJECT` | Exceeds risk appetite; automated adverse action notice. | **4.49%** | **25.63%** |

```bash
PYTHONPATH=. python -m scripts.analyze_thresholds
```

*Trade-Off Analysis (Evaluated on Validation Split):*
- **Strict Default Monotonicity:** Observed cohort default rates scale monotonically across tiers (5.39% $\to$ 13.45% $\to$ 25.63%).
- **Operational Value of Manual Review:** The 21.99% band isolates borderline applicants where underwriting intervention can prevent false rejections.
- **Artifacts:** Full sweep data in `reports/phase4/threshold_analysis.json` and tradeoff visualization in `reports/phase4/threshold_tradeoffs.png`. Full documentation in [docs/decision_policy.md](file:///Users/sanjay/Desktop/credit-risk-engine/docs/decision_policy.md).

---

## 10. Model Robustness & Error Analysis

A comprehensive diagnostic on the validation data answered: *"Where does the model make mistakes?"*

```bash
PYTHONPATH=. python -m scripts.analyze_errors
```

| Quadrant | Applicants | Share | Primary Characteristics & Diagnostic Drivers |
|---|---:|---:|---|
| **True Negatives (TN)** | 32,082 | 69.55% | Performing loans; stable employment (7.94 yrs), established contacts (-1,084 days). |
| **False Negatives (FN)** | 1,828 | 3.96% | Missed defaults; origination profiles appear stable on paper (mean employment 6.96 yrs). Defaults driven by **unobserved post-origination life shocks** (unemployment, health crises). |
| **False Positives (FP)** | 10,321 | 22.38% | False alarms; elevated statistical risk markers (short employment 3.44 yrs, recent phone changes). Good borrowers with unmeasured compensating buffers. Routed to `MANUAL_REVIEW`. |
| **True Positives (TP)** | 1,896 | 4.11% | Correctly identified defaults; high debt burden, short tenure (3.32 yrs). |

*Artifacts:* Detailed diagnostics in `reports/phase4/error_analysis.json` and density distributions in `reports/phase4/error_analysis_distributions.png`. Full writeup in [docs/error_analysis.md](file:///Users/sanjay/Desktop/credit-risk-engine/docs/error_analysis.md).

---

## 11. Production Drift Monitoring (PSI)

The `src/monitoring.py` module implements lightweight distribution drift detection using the **Population Stability Index (PSI)**:

$$\text{PSI} = \sum_{i=1}^k (A_i - E_i) \times \ln\left(\frac{A_i}{E_i}\right)$$

### Documented Industry Heuristics:
- $\text{PSI} < 0.10 \to$ `"stable"` (minimal or no distribution shift)
- $0.10 \le \text{PSI} < 0.20 \to$ `"moderate_shift"` (moderate shift; monitoring recommended)
- $\text{PSI} \ge 0.20 \to$ `"significant_shift"` (substantial shift; investigation recommended)

> [!NOTE]
> **Drift Taxonomy Decoupling:**
> 1. **Data Drift ($P(X)$):** Input covariate shifts; measurable on unlabeled incoming batches.
> 2. **Prediction Drift ($P(\hat{Y}|X)$):** Output score shifts; measurable on unlabeled incoming batches.
> 3. **Performance Drift ($P(Y|\hat{Y})$):** Deterioration in accuracy/AUC; **strictly requires future observed loan performance**.

```bash
PYTHONPATH=. python -m scripts.run_monitoring_demo
```
- **Validation vs Untouched Test Baseline:** Prediction Drift $\text{PSI} = \mathbf{0.0002}$ (`stable`).
- **Simulated Economic Stress Batch (-25% income, +30% credit):** Prediction Drift $\text{PSI} = \mathbf{0.5904}$ (`significant_shift`, successfully alerting operators).
- *Artifacts:* `reports/phase4/drift_monitoring_summary.json`.

---

## 12. API Specification & Endpoints

### 1. `GET /health`
Liveness check.
```json
{
  "status": "ok"
}
```

### 2. `GET /presets`
Returns three authentic applicant profiles extracted directly from `application_train.csv`:
- `low_risk` (Row 1): High income, stable public servant, moderate credit $\to$ **APPROVE** (PD ~4.45%)
- `medium_risk` (Row 0): Laborer, moderate credit request $\to$ **MANUAL_REVIEW** (PD ~15.43%)
- `high_risk` (Row 16): Commercial associate, high credit-to-income $\to$ **REJECT** (PD ~24.22%)

### 3. `POST /assess`
Performs end-to-end risk evaluation, returning calibrated PD, risk tier, decision, reason codes, and model/policy versions.

#### Sample Request:
```json
{
  "AMT_INCOME_TOTAL": 202500.0,
  "AMT_CREDIT": 406597.5,
  "AMT_ANNUITY": 24700.5,
  "AMT_GOODS_PRICE": 351000.0,
  "NAME_CONTRACT_TYPE": "Cash loans",
  "NAME_INCOME_TYPE": "Working",
  "OCCUPATION_TYPE": "Laborers",
  "ORGANIZATION_TYPE": "Business Entity Type 3",
  "DAYS_EMPLOYED": -637.0,
  "CNT_CHILDREN": 0,
  "CNT_FAM_MEMBERS": 1.0,
  "FLAG_OWN_CAR": "N",
  "FLAG_OWN_REALTY": "Y",
  "NAME_HOUSING_TYPE": "House / apartment",
  "DAYS_LAST_PHONE_CHANGE": -1134.0
}
```

#### Sample Response:
```json
{
  "model_version": "xgboost_calibrated_v1",
  "raw_probability": 0.6587,
  "pd": 0.1543,
  "risk_category": "MEDIUM",
  "decision": "MANUAL_REVIEW",
  "reason_codes": [
    {
      "feature": "goods_to_credit",
      "direction": "increases_risk",
      "shap_value": 0.184,
      "reason": "High goods-to-credit ratio contributed to higher predicted risk"
    }
  ],
  "policy": {
    "policy_version": "illustrative_policy_v1",
    "thresholds": {
      "approve_threshold": 0.10,
      "review_threshold": 0.20
    }
  }
}
```

---

## 13. Interactive Dashboard (Frontend)

The frontend is built with React 19, Vite, and custom CSS:
- **Authentic Profile Buttons:** One-click preloading of authentic dataset profiles.
- **Financial & Demographic Inputs:** Responsive form with step validation (`min="0" step="any"`).
- **Executive Decision Banner:** Dynamic color-coded alerts (`APPROVE` in green, `MANUAL_REVIEW` in amber, `REJECT` in red).
- **Probability Breakdown:** Side-by-side display of calibrated Probability of Default vs. raw model output.
- **TreeSHAP Visualizer:** Dedicated factor panels breaking down adverse and protective features.

---

## 14. Repository Structure & Documentation Matrix

```text
credit-risk-engine/
├── backend/                  # FastAPI Application Layer
│   ├── main.py               # REST API endpoints (/health, /presets, /assess)
│   ├── schemas.py            # Pydantic input/output schemas & missing-value delegation
│   ├── presets.json          # Authentic dataset profiles from application_train.csv
│   └── requirements.txt      # Backend dependencies (fastapi, uvicorn, httpx)
├── frontend/                 # Interactive Dashboard
│   ├── src/
│   │   ├── App.jsx           # Main assessment application & results dashboard
│   │   ├── presets.js        # Authentic profiles client configuration
│   │   └── index.css         # Modern styling & responsive grid design
│   ├── index.html            # Single-page application entrypoint
│   └── package.json          # Vite + React 19 dependencies
├── src/                      # Core Machine Learning & Decision Engine
│   ├── validation.py         # Schema checking & data integrity validation
│   ├── features.py           # Feature engineering & leakage prevention
│   ├── preprocessing.py      # Imputation, categorical encoding, scikit-learn transformers
│   ├── train.py              # Stratified split, Logistic Regression & XGBoost training
│   ├── evaluate.py           # Comprehensive metric calculation (ROC, PR, KS, Brier)
│   ├── calibration.py        # Platt scaling probability calibration
│   ├── explain.py            # TreeSHAP explainer & attribution generation
│   ├── reason_codes.py       # Non-causal reason code generator
│   ├── decision.py           # DecisionPolicy governance & risk band categorization
│   ├── predict.py            # Unified assess_applicant() inference coordinator
│   └── monitoring.py         # PSI calculation, prediction drift, and feature drift utilities
├── scripts/                  # Phase 4 Validation & Monitoring Scripts
│   ├── evaluate_test_calibration.py # Untouched test-set calibration evaluation
│   ├── analyze_thresholds.py        # Validation threshold & operational tradeoff sweep
│   ├── analyze_errors.py            # Robustness & error quadrant analysis
│   └── run_monitoring_demo.py       # Baseline vs stressed drift monitoring execution
├── models/                   # Serialized Pipeline Artifacts & Metadata
│   ├── baseline/             # Baseline Logistic Regression (.joblib)
│   ├── candidate/            # Candidate XGBoost model & preprocessor (.joblib)
│   ├── platt_calibrator.joblib
│   ├── calibrated_xgboost_predictor.joblib
│   └── model_metadata.json   # Full experiment tracking & versioned metadata log
├── reports/                  # Evaluation Artifacts & Visualization Curves
│   ├── phase1/               # Train/val/test ROC, PR, and probability plots
│   ├── phase2a/              # Calibration curve and SHAP summary plots
│   └── phase4/               # Test calibration curve, threshold tradeoffs, error plots
├── tests/                    # Automated Test Suite (51 Tests)
│   ├── test_validation.py    # Schema & column validation tests
│   ├── test_preprocessing.py # Preprocessor tests
│   ├── test_features.py      # Feature engineering tests
│   ├── test_train.py         # Model training tests
│   ├── test_calibration.py   # Platt calibrator tests
│   ├── test_explain.py       # TreeSHAP explanation tests
│   ├── test_decision.py      # DecisionPolicy threshold tests
│   ├── test_reason_codes.py  # Reason code non-causality tests
│   ├── test_predict.py       # End-to-end assess_applicant() tests
│   ├── test_api.py           # FastAPI integration tests
│   ├── test_monitoring.py    # PSI & drift monitoring unit tests
│   └── test_phase4.py        # Phase 4 integration & governance tests
├── docs/                     # Technical Documentation Matrix
│   ├── problem_definition.md # Problem formulation & target definitions
│   ├── leakage_analysis.md   # Feature leakage audit & origination timeline rules
│   ├── modeling_strategy.md  # Model selection rationale & architecture
│   ├── calibration.md        # Platt scaling methodology & untouched test Brier scores
│   ├── explainability.md     # TreeSHAP local/global explanation architecture
│   ├── decision_engine.md    # Decision policy, separation of concerns & reason codes
│   ├── decision_policy.md    # Threshold sweep tradeoffs & cost-sensitive analysis
│   ├── error_analysis.md     # False positive/negative profiling & robustness findings
│   └── api.md                # Comprehensive REST API reference
├── requirements.txt          # Core ML dependencies
└── README.md                 # Project Overview & Architecture Guide
```

---

## 15. Testing Suite

The repository maintains an automated test suite with **51 passing tests** covering every layer of the architecture:

```bash
PYTHONPATH=. pytest -v
```

```text
tests/test_api.py (7 passed)
tests/test_calibration.py (1 passed)
tests/test_decision.py (10 passed)
tests/test_explain.py (2 passed)
tests/test_features.py (1 passed)
tests/test_monitoring.py (8 passed)
tests/test_phase4.py (5 passed)
tests/test_predict.py (5 passed)
tests/test_preprocessing.py (1 passed)
tests/test_reason_codes.py (6 passed)
tests/test_train.py (2 passed)
tests/test_validation.py (3 passed)

======================== 51 passed, 5 warnings in 3.42s ========================
```

---

## 16. Disclaimers & Limitations

> [!WARNING]
> 1. **Public Proxy Dataset:** The Home Credit Default Risk dataset is a public proxy for loan origination data and does not represent real bank, CIBIL, or proprietary lender customer records.
> 2. **Illustrative Decision Thresholds:** The decision thresholds (`0.10` and `0.20`) and cost ratios are illustrative project assumptions for demonstration. They do not constitute authorized underwriting rules or credit policy advice.
> 3. **Methodological Calibration Scope:** Probability calibration generalizes effectively across static held-out data from the same period, but does not guarantee immunity against macroeconomic regime shifts.
> 4. **Data Drift vs. Performance Drift:** Tracking Population Stability Index (PSI) flags input or output distribution shifts, but does not prove whether model accuracy has degraded.
> 5. **Requirement for Ground Truth:** True performance drift monitoring strictly requires observing actual future loan outcomes (e.g. 12–24 month repayment history).
> 6. **Portfolio / Research Prototype:** This repository is an educational demonstration of explainable credit risk modeling, calibrated probability estimation, and model governance, not a certified banking microservice.


BY R.SANJAY