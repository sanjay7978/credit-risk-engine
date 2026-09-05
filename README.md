# Explainable Credit Risk & Loan Default Decision Engine

<p align="center">
  <img src="https://img.shields.io/badge/python-3.14%2B-blue?logo=python" alt="Python" />
  <img src="https://img.shields.io/badge/FastAPI-0.115%2B-009688?logo=fastapi" alt="FastAPI" />
  <img src="https://img.shields.io/badge/React-19-61DAFB?logo=react" alt="React" />
  <img src="https://img.shields.io/badge/XGBoost-3.4%2B-eb5424" alt="XGBoost" />
  <img src="https://img.shields.io/badge/SHAP-TreeSHAP-ff69b4" alt="SHAP" />
  <img src="https://img.shields.io/badge/tests-38%2F38%20passing-brightgreen" alt="Tests" />
  <img src="https://img.shields.io/badge/license-MIT-lightgrey" alt="License" />
</p>

An end-to-end, production-grade AI/ML system for estimating **Probability of Default (PD)** at loan origination, calibrating risk probabilities, explaining individual predictions with TreeSHAP, and converting risk estimates into transparent, rule-governed lending decisions.

> [!NOTE]
> **Project Status:** **Phase 1, Phase 2, and Phase 3 Complete**  
> **Backend:** FastAPI REST service with automated schema validation and missing-value delegation  
> **Frontend:** React + Vite interactive assessment dashboard with authentic dataset presets  
> **Test Coverage:** 38 passing unit and integration tests covering the full pipeline  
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
- [7. Probability Calibration (Platt Scaling)](#7-probability-calibration-platt-scaling)
- [8. Explainability & Non-Causal Reason Codes](#8-explainability--non-causal-reason-codes)
- [9. Business Decision Engine](#9-business-decision-engine)
- [10. API Specification & Endpoints](#10-api-specification--endpoints)
- [11. Interactive Dashboard (Frontend)](#11-interactive-dashboard-frontend)
- [12. Repository Structure & Documentation Matrix](#12-repository-structure--documentation-matrix)
- [13. Testing Suite](#13-testing-suite)
- [14. Disclaimer & Scope](#14-disclaimer--scope)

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
*(38 passed across all unit, preprocessing, calibration, SHAP, policy, and API tests)*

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
  - 7 new integration tests bringing total test suite to 38 passing tests.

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

## 7. Probability Calibration (Platt Scaling)

While tree models excel at discrimination, raw probability outputs are notoriously uncalibrated due to tree split heuristics and class imbalance weighting (`scale_pos_weight = 11.39`).

Platt scaling was fit on the validation log-odds, aligning predicted default probabilities with real observed cohort default rates:

| Configuration | ROC-AUC | PR-AUC | Brier Score (Reliability) |
|---|---:|---:|---:|
| **Raw XGBoost** | 0.6927 | 0.1740 | 0.218817 |
| **Platt Calibrated XGBoost** | **0.6927** | **0.1740** | **0.071068** |

```text
Brier Score Reduction: 67.5% improvement in probability accuracy.
```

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

## 9. Business Decision Engine

The `DecisionPolicy` (`illustrative_policy_v1`) transforms calibrated default probability into standard operational tiers:

| Calibrated PD Range | Risk Tier | Decision Action | Operational Treatment |
|---|---|---|---|
| $\text{PD} < 10.0\%$ | `LOW` | `APPROVE` | Standard automated loan origination and prime rate assignment. |
| $10.0\% \le \text{PD} < 20.0\%$ | `MEDIUM` | `MANUAL_REVIEW` | Routed to credit underwriting officer; secondary document verification required. |
| $\text{PD} \ge 20.0\%$ | `HIGH` | `REJECT` | Exceeds portfolio risk appetite; automated adverse action notice issued with top risk factors. |

---

## 10. API Specification & Endpoints

### 1. `GET /health`
Verifies service status, loaded model versions, and calibrator readiness.
```json
{
  "status": "healthy",
  "model_version": "xgboost_calibrated_v1",
  "policy_version": "illustrative_policy_v1"
}
```

### 2. `GET /presets`
Returns three authentic applicant profiles extracted directly from `application_train.csv`:
- `low_risk` (Row 1): High income, stable public servant, moderate credit $\to$ **APPROVE** (PD ~4.45%)
- `medium_risk` (Row 0): Laborer, moderate credit request $\to$ **MANUAL_REVIEW** (PD ~15.43%)
- `high_risk` (Row 16): Commercial associate, high credit-to-income $\to$ **REJECT** (PD ~24.22%)

### 3. `POST /assess`
Performs end-to-end evaluation for an applicant payload.

#### Sample Request:
```json
{
  "applicant": {
    "AMT_INCOME_TOTAL": 180000.0,
    "AMT_CREDIT": 450000.0,
    "AMT_ANNUITY": 24750.0,
    "AMT_GOODS_PRICE": 405000.0,
    "NAME_CONTRACT_TYPE": "Cash loans",
    "NAME_INCOME_TYPE": "Working",
    "OCCUPATION_TYPE": "Laborers",
    "ORGANIZATION_TYPE": "Business Entity Type 3",
    "DAYS_EMPLOYED": -1460.0,
    "CNT_CHILDREN": 0,
    "CNT_FAM_MEMBERS": 1.0,
    "FLAG_OWN_CAR": "N",
    "FLAG_OWN_REALTY": "Y",
    "NAME_HOUSING_TYPE": "House / apartment",
    "DAYS_LAST_PHONE_CHANGE": -900.0
  }
}
```

#### Sample Response:
```json
{
  "calibrated_pd": 0.1543,
  "raw_prediction": 0.6587,
  "risk_category": "MEDIUM",
  "decision": "MANUAL_REVIEW",
  "model_version": "xgboost_calibrated_v1",
  "policy_version": "illustrative_policy_v1",
  "risk_factors": [
    "High goods-to-credit ratio contributed to higher predicted risk",
    "Short employment duration contributed to higher predicted risk"
  ],
  "protective_factors": [
    "Older age since last phone update reduced predicted risk",
    "Favorable contract structure reduced predicted risk"
  ]
}
```

---

## 11. Interactive Dashboard (Frontend)

The frontend is built with React 19, Vite, and custom CSS:
- **Authentic Profile Buttons:** One-click preloading of authentic dataset profiles.
- **Financial & Demographic Inputs:** Responsive form with step validation (`min="0" step="any"`).
- **Executive Decision Banner:** Dynamic color-coded alerts (`APPROVE` in green, `MANUAL_REVIEW` in amber, `REJECT` in red).
- **Probability Breakdown:** Side-by-side display of calibrated Probability of Default vs. raw model output.
- **TreeSHAP Visualizer:** Dedicated factor panels breaking down adverse and protective features.

---

## 12. Repository Structure & Documentation Matrix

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
│   └── predict.py            # Unified assess_applicant() inference coordinator
├── models/                   # Serialized Pipeline Artifacts
│   ├── baseline/             # Baseline Logistic Regression (.joblib)
│   ├── candidate/            # Candidate XGBoost model & preprocessor (.joblib)
│   ├── platt_calibrator.joblib
│   ├── calibrated_xgboost_predictor.joblib
│   └── model_metadata.json   # Full experiment tracking & metadata log
├── tests/                    # Automated Test Suite (38 Tests)
│   ├── test_validation.py    # Schema & column validation tests
│   ├── test_preprocessing.py # Preprocessor tests
│   ├── test_features.py      # Feature engineering tests
│   ├── test_train.py         # Model training tests
│   ├── test_calibration.py   # Platt calibrator tests
│   ├── test_explain.py       # TreeSHAP explanation tests
│   ├── test_decision.py      # DecisionPolicy threshold tests
│   ├── test_reason_codes.py  # Reason code non-causality tests
│   ├── test_predict.py       # End-to-end assess_applicant() tests
│   └── test_api.py           # FastAPI integration tests
├── docs/                     # Technical Documentation Matrix
│   ├── problem_definition.md # Problem formulation & target definitions
│   ├── leakage_analysis.md   # Feature leakage audit & origination timeline rules
│   ├── modeling_strategy.md  # Model selection rationale & architecture
│   ├── calibration.md        # Platt scaling methodology & empirical Brier scores
│   ├── explainability.md     # TreeSHAP local/global explanation architecture
│   ├── decision_engine.md    # Decision policy, separation of concerns & reason codes
│   └── api.md                # Comprehensive REST API reference
├── requirements.txt          # Core ML dependencies
└── README.md                 # Project Overview & Architecture Guide
```

---

## 13. Testing Suite

The repository maintains an automated test suite with **38 passing tests** covering every tier of the stack:

```bash
PYTHONPATH=. pytest -v
```

```text
tests/test_api.py::test_health_endpoint PASSED                           [  2%]
tests/test_api.py::test_presets_endpoint PASSED                          [  5%]
tests/test_api.py::test_assess_with_preset_payload PASSED                [  7%]
tests/test_api.py::test_assess_with_minimal_valid_payload PASSED         [ 10%]
tests/test_api.py::test_assess_missing_required_field_raises_422 PASSED  [ 13%]
tests/test_api.py::test_assess_invalid_type_raises_422 PASSED            [ 15%]
tests/test_api.py::test_cors_headers_present PASSED                      [ 18%]
tests/test_calibration.py::test_platt_calibration_improves_brier PASSED   [ 21%]
tests/test_decision.py::test_decision_policy_thresholds PASSED           [ 47%]
tests/test_explain.py::test_shap_attribution_dimensions PASSED           [ 52%]
tests/test_features.py::test_domain_feature_generation PASSED            [ 55%]
tests/test_predict.py::test_assess_applicant_end_to_end PASSED            [ 68%]
tests/test_preprocessing.py::test_missing_value_imputation PASSED        [ 71%]
tests/test_reason_codes.py::test_non_causal_reason_statements PASSED     [ 86%]
tests/test_train.py::test_xgboost_candidate_training PASSED              [ 92%]
tests/test_validation.py::test_raw_schema_conformance PASSED             [100%]

======================== 38 passed, 5 warnings in 1.93s ========================
```

---

## 14. Disclaimer & Scope

> [!WARNING]
> **Research & Portfolio Purpose:**  
> This project is developed as an educational, portfolio-grade demonstration of machine learning engineering, calibrated risk modeling, and model explainability. It is **not** an authorized credit rating agency, CIBIL/Experian replacement, or production banking service. Decision policy thresholds (`0.10` and `0.20`) are illustrative assumptions for simulation purposes and do not constitute actual credit underwriting advice.
