# Explainable Credit Risk & Loan Default Decision Engine

<p align="center">
  <img src="https://img.shields.io/badge/python-3.14%2B-blue?logo=python" alt="Python" />
  <img src="https://img.shields.io/badge/FastAPI-0.115%2B-009688?logo=fastapi" alt="FastAPI" />
  <img src="https://img.shields.io/badge/PostgreSQL-16-336791?logo=postgresql" alt="PostgreSQL" />
  <img src="https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker" alt="Docker" />
  <img src="https://img.shields.io/badge/React-19-61DAFB?logo=react" alt="React" />
  <img src="https://img.shields.io/badge/XGBoost-3.4%2B-eb5424" alt="XGBoost" />
  <img src="https://img.shields.io/badge/SHAP-TreeSHAP-ff69b4" alt="SHAP" />
  <img src="https://img.shields.io/badge/tests-145%2F145%20passing-brightgreen" alt="Tests" />
  <img src="https://img.shields.io/badge/license-MIT-lightgrey" alt="License" />
</p>

An end-to-end, production-grade AI/ML system for estimating **Probability of Default (PD)** at loan origination, calibrating risk probabilities, explaining individual predictions with TreeSHAP, converting risk estimates into transparent lending decisions, logging immutable application audits to PostgreSQL, simulating candidate scenarios, searching actionable counterfactuals, safeguarding against out-of-distribution anomalies, and evaluating multi-attribute fairness and bias across borrower cohorts.

> [!NOTE]
> **Project Status:** **Phases 1 through 9 Complete**  
> **Backend:** FastAPI REST service with automated schema validation, audit persistence, history APIs, batch processing, What-If simulation, Counterfactual search, and advisory OOD detection  
> **Database:** PostgreSQL 16 Alpine containerized via Docker Compose with SQLAlchemy 2.0 ORM and Alembic migrations  
> **Frontend:** React + Vite interactive dashboard with authentic presets, Audit Ledger, Policy Boundary Visualizer, What-If Simulator, and Counterfactual Panel  
> **Robustness & Safeguards:** Dual-layer out-of-distribution safeguard (Quantile envelopes + Isolation Forest), empirical sensitivity distributions, and edge-case benchmarking  
> **Fairness & Bias Governance:** Production-grade `FairnessAuditEngine` evaluating 8 demographic and socioeconomic dimensions on 46,127 test rows, enforcing sample guards ($N \ge 100, E \ge 20$), 95% bootstrap CIs, calibration ratios, error-rate parity, and EEOC 80% rule screening heuristics  
> **Test Coverage:** **128/128 passing tests** (111 backend + 17 frontend, 100% pass rate)  
> **Dataset:** Home Credit Default Risk (public origination benchmark)  
> **Scope:** High-rigor portfolio project demonstrating industrial ML engineering, calibrated risk modeling, and enterprise model governance adhering to SR 11-7 and ECOA principles.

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
- [12. Governance, Persistence & Demographic Fairness (Phase 5)](#12-governance-persistence--demographic-fairness-phase-5)
- [13. Counterfactual & What-If Decision Intelligence (Phase 6)](#13-counterfactual--what-if-decision-intelligence-phase-6)
- [14. Production Fairness, Disparate Impact & Bias Governance (Phase 8)](#14-production-fairness-disparate-impact--bias-governance-phase-8)
- [15. API Specification & Endpoints](#15-api-specification--endpoints)
- [16. Interactive Dashboard (Frontend)](#16-interactive-dashboard-frontend)
- [17. Repository Structure & Documentation Matrix](#17-repository-structure--documentation-matrix)
- [18. Testing Suite](#18-testing-suite)
- [19. Disclaimers & Limitations](#19-disclaimers--limitations)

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
- Docker & Docker Compose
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

### 2. Start PostgreSQL Database & Apply Migrations
```bash
# Start Docker PostgreSQL container (mapped to host port 5433)
docker compose up -d

# Run Alembic migrations to create assessment_audit table
PYTHONPATH=. alembic upgrade head
```

### 3. Start FastAPI Backend
```bash
PYTHONPATH=. uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```
* Interactive Swagger Docs: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
* Health Check: [http://127.0.0.1:8000/health](http://127.0.0.1:8000/health)

### 4. Start React Frontend Dashboard
```bash
cd frontend
npm install
npm run dev
```
* Dashboard Application: [http://127.0.0.1:5173](http://127.0.0.1:5173)

### 5. Run Full Automated Test Suite
```bash
# Run backend ML & API test suite (87 tests)
PYTHONPATH=. pytest -v

# Run frontend contract & integration tests (11 tests)
node --test frontend/tests/phase6_integration.test.js
```
*(98 passed across backend ML/API suite and frontend contract tests)*

### 6. Run Demographic Fairness Evaluation
```bash
PYTHONPATH=. python -m scripts.run_fairness_analysis
```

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
- [x] **Phase 5: Governance, Persistence & Application Audit Logging**
  - **Containerized PostgreSQL 16 & Docker Compose:** Official `postgres:16-alpine` running on host port `5433` with persistent volume and `.env.example` configuration.
  - **SQLAlchemy 2.0 & Alembic Migrations:** Database connection pool with pre-ping validation and version-controlled migration scripts for the `assessment_audit` schema.
  - **Audit Logging with 503 Fail-Safe Policy:** Persists every evaluated application with full applicant input snapshots, calibrated PD, decisions, TreeSHAP reason codes, and model versions. Returns HTTP 503 if database persistence fails.
  - **Audit History & Batch APIs:** Implemented paginated `GET /history`, full snapshot `GET /history/{assessment_id}`, and multi-applicant `POST /assess/batch`.
  - **Demographic Fairness Analysis:** Evaluated disparate impact across age cohorts (`<25`, `25–34`, `35–49`, `50–64`, `65+`) under the EEOC 80% rule (`src/fairness.py`, `reports/phase5/fairness_analysis.md`).
  - **Standardized Model Card:** Published comprehensive Model Risk Management card (`docs/model_card.md`).
  - **React 19 Audit History Ledger:** Built interactive audit ledger table with decision filtering and detail inspection modal.
  - **Test Suite Expansion:** Added 16 new automated tests, achieving **67/67 passing tests** (100% pass rate).
- [x] **Phase 6: Counterfactual & What-If Credit Decision Intelligence**
  - **What-If Simulation Engine (`src/counterfactual.py`):** In-memory parameter adjustment pipeline evaluating scenario candidates through the full production pipeline (`validation -> build_features() -> ColumnTransformer -> XGBoost -> Platt calibrator -> DecisionPolicy`) without duplicate scoring logic.
  - **Deterministic Actionable Counterfactual Search:** Minimal parameter search optimizing normalized relative distance $D(x, x') = \sum \frac{|x_j' - x_j|}{x_j}$ across strictly actionable loan terms (`AMT_CREDIT`, `AMT_INCOME_TOTAL`, `AMT_ANNUITY`, `DAYS_EMPLOYED`, `AMT_GOODS_PRICE`). Protected demographic attributes are strictly immutable.
  - **Vectorized Batched Inference:** Pre-generates candidate grids and scores them as a vectorized matrix in **~11–15 ms** on warm cache.
  - **Audit Isolation:** What-If simulations (`POST /assess/simulate`) and Counterfactual searches (`POST /assess/counterfactual`) operate purely in-memory, preserving the integrity of the PostgreSQL `assessment_audit` ledger.
  - **Regulatory Non-Causal Framing:** Employs explicit "potential model-based scenario changes" phrasing with mandatory disclaimers (*"Model-based scenario only; not a causal recommendation or guarantee of approval"*).
  - **Interactive Dashboard:** React 19 Policy Boundary Visualizer gauge, live What-If parameter sliders with derived ratio deltas, and one-click "Apply Scenario to What-If Simulator" action.
- [x] **Phase 7: Robustness, Reliability & Distributional Anomaly Governance**
  - **Input Boundary & Fail-Closed Testing (`src/validation.py`, `src/robustness.py`):** 23/23 boundary and failure checks verified. Valid boundaries ($1 income, 0 annuity, 365243 pensioner sentinel, unseen categories) accepted gracefully; invalid inputs strictly rejected with typed `DataValidationError`.
  - **Local Prediction Sensitivity Analysis:** Evaluated continuous $\pm 1\%$ perturbations across actionable features on 250 test applicants (1,500 evaluations). Empirical sensitivity distribution demonstrates high stability (Median $\Delta$PD: `0.00000`, P95 $\Delta$PD: `0.00714`, Max $\Delta$PD: `0.03650`).
  - **Decision-Boundary Vulnerability:** Quantified policy flips within $\pm 1.0\%$ PD of the 10% (Approve/Review) and 20% (Review/Reject) thresholds (2.78% and 4.17% flip rates respectively).
  - **Canonical Edge-Case Benchmark Suite:** 8 canonical stress profiles (Ultra-Prime, Deep-Subprime, Pensioner Sentinel, High-Debt, Zero-Asset, Thin-Bureau, Borderline cutoffs) evaluated with bounded PD $[0, 1]$, valid TreeSHAP reason codes, and policy consistency.
  - **Guarded Segment Robustness Analysis:** Enforced $N \ge 100$ and $E \ge 10$ sample guards across 5 dimensions on 46,127 untouched test rows (Income Quartiles, Contract Types, Employment Types, Housing, Leverage Tiers).
  - **Dual-Layer OOD Anomaly Safeguard (`src/ood.py`):** Empirical quantile envelopes (0.05% to 99.95%) + Multivariate Isolation Forest. Achieved **1.35% False Positive Rate** on untouched test data (target $\le 5\%$) and **100% detection recall** on extreme synthetic outliers. Functions as an advisory underwriter safeguard without altering calibrated PD.
  - **Test Suite Expansion:** Expanded test suite to **96 passing tests** (100% pass rate) plus 17 frontend contract tests.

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

## 12. Governance, Persistence & Demographic Fairness (Phase 5)

### 1. Immutable Audit Ledger (PostgreSQL & Alembic)
To comply with Model Risk Management (SR 11-7) and lending compliance standards, every credit decision must be immutably recorded:
- **Containerized Infrastructure:** PostgreSQL 16 Alpine containerized via Docker Compose, mapped to host port `5433` (avoiding local port conflicts) with a named volume `postgres_data`.
- **SQLAlchemy 2.0 ORM:** Connection pool with pre-ping validation in `backend/database.py`.
- **Alembic Migrations:** Version-tracked schema migrations creating the `assessment_audit` table.
- **Fail-Safe Policy (HTTP 503):** If database persistence fails, `/assess` returns an HTTP 503 (`DatabaseServiceError`) rather than silently dropping audit logs, ensuring unrecorded loan decisions are never issued.

### 2. Demographic Fairness & Disparate Impact Evaluation
Demographic attributes (e.g. `DAYS_BIRTH`, gender) are strictly excluded from the production feature set to prevent direct disparate treatment. In Phase 5, an exploratory bias evaluation was performed across age brackets derived from `DAYS_BIRTH` on the validation split (N=46,127) under the EEOC 80% (Four-Fifths) selection rule:

| Age Cohort | Share | Mean PD | Default Rate | Approval Rate | Selection Ratio | 80% Rule Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **< 25** | 4.1% | 11.71% | 11.88% | 47.9% | **0.660** | ⚠️ Adverse Impact (< 0.80) |
| **25–34** | 23.5% | 10.01% | 10.65% | 59.7% | **0.823** |  PASS |
| **35–49** *(Ref)* | 38.8% | 8.12% | 8.23% | 72.5% | **1.000** |  Reference Cohort |
| **50–64** | 31.1% | 6.35% | 5.82% | 86.5% | **1.193** |  PASS |
| **65+** | 2.6% | 4.65% | 3.36% | 98.2% | **1.355** |  PASS |

- *Governance Takeaway:* Lower approval rates for `< 25` applicants mirror authentic higher empirical default rates (11.88% vs. 8.07% population baseline). To mitigate adverse impact, lenders should establish a second-look underwriter review queue for younger applicants.
- *Artifacts:* `reports/phase5/fairness_analysis.json` and `reports/phase5/fairness_analysis.md`.

### 3. Standardized Model Card
Comprehensive model governance documentation published in [`docs/model_card.md`](docs/model_card.md), detailing intended domain, operational limits, benchmark metrics, Platt calibration curves, TreeSHAP non-causal attribution caveats, and f---

## 13. Counterfactual & What-If Decision Intelligence (Phase 6)

Phase 6 introduces scenario intelligence to the decision engine, empowering risk underwriters and loan applicants to simulate modifications to actionable loan terms and deterministically discover minimal scenario changes needed to achieve target decision tiers—without altering production records or making causal promises.

### 1. Architectural Guardrails
- **Exact Production Pipeline Reuse:** Every candidate evaluation flows through the full production pipeline:
  $$\text{Validation} \to \text{build\_features()} \to \text{ColumnTransformer} \to \text{XGBoost} \to \text{Platt Calibrator} \to \text{DecisionPolicy}$$
- **`DAYS_EMPLOYED` Integration:** Scenarios manipulate Employment Years directly. The engine converts years via `DAYS_EMPLOYED = -years * 365.25` before invoking `build_features()`, ensuring derived ratios (`credit_to_income`, `annuity_to_income`, `goods_to_credit`, `employment_years`, `employment_missing`) update automatically without code duplication.
- **Audit Isolation:** Unlike permanent `/assess` decisions, What-If simulations (`POST /assess/simulate`) and Counterfactual searches (`POST /assess/counterfactual`) operate purely in-memory and **never create database audit records**.
- **Actionable Scope:** Search is restricted strictly to borrower- and contract-actionable parameters: `AMT_CREDIT`, `AMT_INCOME_TOTAL`, `AMT_ANNUITY`, `DAYS_EMPLOYED`, and `AMT_GOODS_PRICE`. Demographic and external bureau features are strictly immutable.

### 2. Normalized Relative Distance Metric ($D$)
To compare adjustments across features of wildly disparate scales (e.g. $10,000 credit change vs 2-year job tenure), candidate solutions are evaluated and ranked by total relative distance:

$$D(x, x') = \sum_{j \in \text{modified}} \frac{|x_j' - x_j|}{x_j}$$

Ties are broken deterministically by the lowest simulated calibrated PD.

### 3. Batched Inference & Empirical Benchmarked Latency
Candidate grids explore single-variable shifts (±5% to ±35%) and multi-variable coordinate combinations. Candidates are evaluated as a single vectorized batch through the feature and model pipeline.
- **Empirical Latency:** On standard workstation hardware, candidate search over 41 candidates executes in **~11–15 ms** on warm cache (overall 10-run mean of ~103 ms including initial unpickling and warm-up). No unverified latency claims are asserted.

### 4. Strict Non-Causal Framing & Mandatory Disclaimer
Counterfactual adjustments are strictly termed **"potential model-based scenario changes"** and are never presented as causal recommendations or guarantees of credit approval. Every response and UI panel includes the mandatory disclaimer:

> [!WARNING]
> **Mandatory Disclaimer:** Model-based scenario only; not a causal recommendation or guarantee of approval.

---

## 14. Production Fairness, Disparate Impact & Bias Governance (Phase 8)

Phase 8 introduces a production-grade fairness, calibration fidelity, error rate parity, and potential disparity driver evaluation framework (`src/fairness.py`) executing on the held-out test split ($N = 46,127$).

### 1. Governance Principles & Strict Pipeline Freeze
- **Production Pipeline Freeze:** The champion XGBoost model, Platt calibrator, and decision thresholds (`APPROVE <= 0.10`, `REVIEW <= 0.20`, `REJECT > 0.20`) remained 100% frozen.
- **Exclusion of Sensitive Classes:** Sensitive characteristics (`DAYS_BIRTH`, `CODE_GENDER`, `NAME_FAMILY_STATUS`) are excluded from model training features to eliminate direct disparate treatment.
- **EEOC 80% Rule as Screening Heuristic:** AIR / 80% rule results are screening indicators for further review, not proof of unlawful discrimination or unfairness. For cohorts meeting the 0.80 benchmark, the observed metrics did not trigger the defined adverse-impact screening threshold for this cohort (which does not claim to have confirmed no adverse impact or proven fairness).
- **Non-Causal Disparity Analysis (Observational & SHAP Limitations):** Disparities are analyzed strictly using potential contributing factor, observed association, and model-attributed contribution terminology (e.g. baseline delinquency frequency and employment tenure differences). SHAP and observational analysis do not establish causality, root causes, or algorithmic bias.

### 2. Multi-Attribute Slicing Across 8 Dimensions
Evaluates authentic borrower slices available in `application_train.csv`:
1. **Age Cohorts** (`DAYS_BIRTH`): `< 25`, `25-34`, `35-49` (Ref), `50-64`, `65+`
2. **Gender** (`CODE_GENDER`): `F` (Ref, $N=30,429$), `M` ($N=15,698$)
3. **Marital Status** (`NAME_FAMILY_STATUS`): `Married` (Ref), `Single / not married`, `Civil marriage`, `Separated`, `Widow`
4. **Income Source / Pensioner Status** (`NAME_INCOME_TYPE`): `Working` (Ref), `Commercial associate`, `Pensioner`, `State servant`
5. **Education Level** (`NAME_EDUCATION_TYPE`): `Higher education` (Ref), `Secondary`, `Incomplete higher`, `Lower secondary`
6. **Housing Situation** (`NAME_HOUSING_TYPE`): `House / apartment` (Ref), `With parents`, `Municipal apartment`, `Rented apartment`
7. **Regional Economic Distress** (`REGION_RATING_CLIENT`): `Region Rating 1` (Ref), `Region Rating 2`, `Region Rating 3`
8. **Intersectional Slices**: Age $\times$ Gender (e.g., `< 25 - M`, `< 25 - F`, `35-49 - F`)

### 3. Statistical Validity Guards & Triage Summary
- **Sample & Event Guards:** $N \ge 100$ and $E \ge 20$ (defaults and non-defaults) are strictly enforced, gating sparse sub-populations (`Academic degree`, `Other / Special` income, `Co-op apartment`, `65+ - M`).
- **Statistical Uncertainty:** 95% Stratified Bootstrap Confidence Intervals computed across all cohorts.
- **Automated Governance Triage:** Classified evaluated cohorts into **13 `PASS`**, **3 `WARNING`**, **21 `INVESTIGATE`**, and **4 `INSUFFICIENT_DATA`**.
- **Execution Command:**
  ```bash
  PYTHONPATH=. python scripts/run_fairness_analysis.py --split test --output-dir reports/phase8
  # Dedicated alias runner:
  PYTHONPATH=. python scripts/run_phase8_fairness.py
  ```
- **Audit Reports:** Full structured JSON in `reports/phase8/fairness_metrics.json` and executive report in `reports/phase8/FAIRNESS_REPORT.md`.

---

## 15. API Specification & Endpoints

### 1. `GET /health`
Liveness check.
```json
{
  "status": "ok"
}
```

### 2. `GET /presets`
Returns authentic applicant profiles extracted directly from `application_train.csv` (Low, Medium, High risk).

### 3. `POST /assess`
Performs end-to-end risk evaluation, persists the audit record to PostgreSQL, and returns calibrated PD, risk tier, decision, reason codes, and the unique `assessment_id`.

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
  "assessment_id": "8975df35-0d63-4013-9136-864a7fb5fde9",
  "model_version": "xgboost_calibrated_v1",
  "raw_probability": 0.3586,
  "pd": 0.0445,
  "risk_category": "LOW",
  "decision": "APPROVE",
  "reason_codes": [
    {
      "feature": "AMT_GOODS_PRICE",
      "direction": "decreases_risk",
      "shap_value": -0.2997,
      "reason": "The goods price of the loan contributed to lower predicted risk."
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

### 4. `GET /history`
Returns paginated historical assessments from PostgreSQL with optional filtering by `decision` and `risk_category`.
- Query parameters: `limit` (default 20), `offset` (default 0), `decision`, `risk_category`.

### 5. `GET /history/{assessment_id}`
Returns complete audit snapshot for a single assessment including the input data payload and TreeSHAP reason codes.

### 6. `POST /assess/batch`
Evaluates up to 100 applicants in a single transaction, persists all records to PostgreSQL, and returns aggregate cohort metrics.

### 7. `POST /assess/simulate`
Simulates candidate modifications in-memory (without creating an audit record), returning original PD, simulated PD, PD delta ($\Delta \text{PD}$), threshold crossing notifications, and derived ratio comparisons.

### 8. `POST /assess/counterfactual`
Executes deterministic grid search for minimal actionable feature changes to reach a target decision (`APPROVE` or `MANUAL_REVIEW`), returning feasible scenario metrics, normalized distance $D$, candidate count, potential model-based scenario changes, and mandatory non-causal disclaimer.

---

## 16. Interactive Dashboard (Frontend)

The frontend is built with React 19, Vite, and custom CSS:
- **New Assessment Tab:**
  - One-click loading of authentic dataset profiles.
  - Interactive multi-field applicant form with validation.
  - Executive decision banner with risk category badge and unique `Audit ID`.
  - Calibrated PD vs. raw score side-by-side display.
  - TreeSHAP visualizer breaking down adverse and protective attribution factors.
  - **Decision Policy Boundary Visualizer:** Segmented gauge mapping calibrated PD against 10% and 20% thresholds with pins for Current and Simulated scores.
  - **What-If Scenario Simulator:** Interactive sliders and inputs for actionable terms with threshold crossing notifications and derived ratio comparisons.
  - **Counterfactual Explanation Panel:** Target policy selection, grid search execution, table of "potential model-based scenario changes", one-click application to simulator, and persistent non-causal disclaimer.
- **Audit History Ledger Tab:**
  - Live table of historical loan assessments loaded from PostgreSQL.
  - Filter by decision (`All`, `APPROVE`, `MANUAL_REVIEW`, `REJECT`) and instant refresh.
  - Interactive "Inspect Record" modal displaying the applicant input snapshot, exact TreeSHAP attributions, and pipeline metadata.

---

## 17. Repository Structure & Documentation Matrix

```text
credit-risk-engine/
├── docker-compose.yml        # PostgreSQL 16 Alpine container configuration (port 5433)
├── alembic.ini               # Alembic migration configuration
├── alembic/                  # Database migration versions
│   └── versions/             # Migration version scripts (assessment_audit table)
├── backend/                  # FastAPI Application Layer
│   ├── main.py               # REST API (/health, /presets, /assess, /history, /assess/batch, /assess/simulate, /assess/counterfactual)
│   ├── schemas.py            # Pydantic input/output, history, batch, simulation, and counterfactual schemas
│   ├── database.py           # SQLAlchemy 2.0 engine, SessionLocal & get_db dependency
│   ├── models.py             # AssessmentAudit ORM table model
│   ├── presets.json          # Authentic dataset profiles from application_train.csv
│   └── requirements.txt      # Backend dependencies (fastapi, sqlalchemy, psycopg, alembic)
├── frontend/                 # Interactive Dashboard
│   ├── src/                  # React 19 single-page application & UI components
│   ├── tests/                # Node.js contract & integration test suite
│   ├── index.html            # Single-page application entrypoint
│   └── package.json          # Vite + React 19 dependencies
├── src/                      # Core Machine Learning & Governance Engine
│   ├── features.py           # Leakage-safe feature extraction & domain ratios
│   ├── train.py              # Candidate XGBoost training with early stopping
│   ├── calibration.py        # Platt probability scaling fit on validation split
│   ├── explain.py            # TreeSHAP explainer & global/local attributions
│   ├── decision.py           # Cost-sensitive DecisionPolicy & risk bands
│   ├── reason_codes.py       # Regulatory-compliant adverse/protective reason codes
│   ├── predict.py            # Unified assess_applicant() pipeline
│   ├── monitoring.py         # Population Stability Index (PSI) drift engine
│   ├── counterfactual.py     # What-If simulator & deterministic counterfactual search
│   ├── robustness.py         # Input robustness, sensitivity distributions & segment guards
│   ├── ood.py                # Dual-layer quantile & Isolation Forest OOD detector
│   └── fairness.py           # Phase 8 FairnessAuditEngine, sample guards & bootstrap CIs
├── scripts/                  # Evaluation & Audit Execution Runners
│   ├── evaluate_test_calibration.py
│   ├── analyze_thresholds.py
│   ├── analyze_errors.py
│   ├── run_monitoring_demo.py
│   ├── run_fairness_analysis.py # Multi-slice fairness & bias governance runner
│   ├── run_phase8_fairness.py   # Dedicated Phase 8 fairness audit CLI
│   └── run_robustness_evaluation.py
├── reports/                  # Generated Governance Artifacts
│   ├── phase1/               # Discrimination ROC/PR benchmarks
│   ├── phase2a/              # Calibration curves & SHAP summaries
│   ├── phase4/               # Test set calibration, thresholds, errors & drift
│   ├── phase5/               # Audit ledger migrations & Model Card
│   ├── phase7/               # Robustness metrics & ROBUSTNESS_REPORT.md
│   └── phase8/               # fairness_metrics.json & FAIRNESS_REPORT.md
├── docs/                     # Governance & Technical Documentation
│   ├── PROJECT_STATE.md      # Comprehensive state audit & phase completion matrix
│   ├── modeling_strategy.md  # Model selection rationale & architecture
│   ├── calibration.md        # Platt scaling methodology & untouched test Brier scores
│   ├── explainability.md     # TreeSHAP local/global explanation architecture
│   ├── decision_engine.md    # Decision policy, separation of concerns & reason codes
│   ├── decision_policy.md    # Threshold sweep tradeoffs & cost-sensitive analysis
│   ├── error_analysis.md     # False positive/negative profiling & robustness findings
│   ├── model_card.md         # Standardized Model Card adhering to MRM principles
│   ├── robustness.md         # Robustness, sensitivity, guarded segments & OOD governance
│   └── api.md                # Comprehensive REST API reference
└── README.md                 # Project Overview & Architecture Guide
```

---

## 18. Testing Suite

The repository maintains a comprehensive automated test suite with **128 passing tests** (111 backend tests + 17 frontend contract & integration tests) covering every layer of the architecture:

```bash
# 1. Backend ML, Calibration, Fairness, Database, Counterfactual & Robustness Suite
PYTHONPATH=. pytest -v
```

```text
tests/test_api.py (7 passed)
tests/test_batch_api.py (3 passed)
tests/test_calibration.py (1 passed)
tests/test_counterfactual.py (6 passed)
tests/test_database.py (3 passed)
tests/test_decision.py (10 passed)
tests/test_explain.py (2 passed)
tests/test_fairness.py (5 passed)
tests/test_features.py (1 passed)
tests/test_history_api.py (5 passed)
tests/test_monitoring.py (8 passed)
tests/test_phase4.py (5 passed)
tests/test_phase6_api.py (7 passed)
tests/test_phase8_fairness.py (15 passed)
tests/test_predict.py (5 passed)
tests/test_preprocessing.py (1 passed)
tests/test_reason_codes.py (6 passed)
tests/test_robustness.py (9 passed)
tests/test_train.py (2 passed)
tests/test_validation.py (3 passed)
tests/test_whatif.py (7 passed)

======================= 111 passed, 6 warnings in 5.46s =======================
```

```bash
# 2. Frontend Contract & Integration Suite
node --test frontend/tests/phase6_integration.test.js
```

```text
✔ Phase 6 Frontend Contract & Integration Tests
  ✔ 1. What-If Scenario Validation & Request Building (3 tests passed)
  ✔ 2. Counterfactual Request Building & Status Handling (2 tests passed)
  ✔ 3. Apply Counterfactual to What-If Controls (3 tests passed)
  ✔ 4. Derived Financial Ratios & Slider Bounds (2 tests passed)
  ✔ 5. Human-Friendly Field Helpers & Sentinel Preservation (7 tests passed)
ℹ tests 17, pass 17, fail 0
```

---


---

## 18. Phase 9: Production MLOps & Model Lifecycle Management

Phase 9 operationalizes the decision engine with an enterprise-grade, dependency-minimal MLOps framework (no MLflow, Airflow, or Kubernetes overhead):

### Key Components

1. **Self-Contained Model Packaging (`src/mlops/bundle.py`)**:
   - Packaged champion at `models/bundles/champion-v1.0.0/` containing model, preprocessor, calibrator, OOD detector, and `bundle_manifest.json`.
   - **Non-Circular SHA-256 Hashing**: Prevents hash circularity by hashing artifacts first, computing the canonical manifest hash without the hash key, and injecting the digest into the final manifest.
   - **Tamper Detection**: Single-bit corruption of model weights or manifest attributes raises an immediate `ModelIntegrityError`.

2. **Decoupled 4-Dimension Version Provenance**:
   - Tracks 4 distinct version dimensions: `model_version` (`v1.0.0`), `calibration_version` (`platt_v1.0.0`), `feature_pipeline_version` (`features_v1.0.0`), and `policy_version` (`illustrative_policy_v1`).

3. **PostgreSQL Model Registry State Machine (`backend/models.py`, `src/mlops/registry.py`)**:
   - `model_registry` and `model_lifecycle_events` tables managed via Alembic.
   - Enforces a **single active champion invariant** via PostgreSQL partial unique index.
   - Provides **zero-downtime rollback** to restore prior verified champions.

4. **5-Dimensional Promotion Quality Gates (`src/mlops/gates.py`)**:
   - **Data / Schema Gate**: 23 numerical boundaries validated with 0 failures.
   - **Discrimination Performance Gate**: Full test ROC-AUC = 0.6813 (>= 0.6800), PR-AUC = 0.1607 (>= 0.1550).
   - **Calibration Quality Gate**: Test Brier = 0.0716 (<= 0.0730), Ratio = 0.9932 (in [0.90, 1.10]), ECE = 0.0037 (<= 0.0060).
   - **Robustness & Reliability Gate**: 8 deterministic edge cases pass without crash, segment concentration ratio = 1.1997 (< 1.35).
   - **Fairness & Bias Screening Gate**: Adverse Impact Ratio (AIR) screening under EEOC 80% rule with statistical sample size guards.

5. **Delayed Outcome Tracking & Realized Drift (`src/mlops/outcomes.py`)**:
   - **Explicit Repayment Mapping**: 90+ DPD / charge-off -> Y=1; paid off / settled -> Y=0; active <90 DPD -> censored / pending.
   - **Realized Calibration Drift**: Computes empirical Brier score, ROC-AUC, and calibration ratio on mature cohorts with qualified alert tiers (`CRITICAL`, `WARNING`, `INFO`).

6. **Operational Probes & API Traceability (`backend/main.py`)**:
   - `/liveness`: Verifies FastAPI process is alive (`{"status": "alive"}`).
   - `/readiness`: Verifies database connection and champion bundle cryptographic integrity.
   - `/health`: Backward-compatible alias (`{"status": "ok"}`).
   - `/assess`: Persists `bundle_id` and `bundle_hash` into `AssessmentAudit` for 100% decision traceability.

### Operator CLI Commands

```bash
# Evaluate quality gates on candidate model bundle
python scripts/promote_model.py evaluate --bundle-path models/bundles/champion-v1.0.0

# Promote candidate bundle to active champion
python scripts/promote_model.py promote --bundle-path models/bundles/champion-v1.0.0 --reason "Phase 9 champion signoff"

# Emergency rollback to previous champion
python scripts/promote_model.py rollback --reason "Automated performance guard trigger"

# Check active champion status and lifecycle history
python scripts/promote_model.py status

# Record mature loan repayment outcome
python scripts/record_loan_outcomes.py record --assessment-id <UUID> --status paid_off --maturity 12

# Evaluate realized calibration and performance drift
python scripts/record_loan_outcomes.py evaluate --min-samples 30
```

## 19. Disclaimers & Limitations

> [!WARNING]
> 1. **Public Proxy Dataset:** The Home Credit Default Risk dataset is a public proxy for loan origination data and does not represent real bank, CIBIL, or proprietary lender customer records.
> 2. **Illustrative Decision Thresholds:** The decision thresholds (`0.10` and `0.20`) and cost ratios are illustrative project assumptions for demonstration. They do not constitute authorized underwriting rules or credit policy advice.
> 3. **Methodological Calibration Scope:** Probability calibration generalizes effectively across static held-out data from the same period, but does not guarantee immunity against macroeconomic regime shifts.
> 4. **Data Drift vs. Performance Drift:** Tracking Population Stability Index (PSI) flags input or output distribution shifts, but does not prove whether model accuracy has degraded.
> 5. **Requirement for Ground Truth:** True performance drift monitoring strictly requires observing actual future loan outcomes (e.g. 12–24 month repayment history).
> 6. **Fair Lending Notice:** Demographic subgroup analysis and disparate impact ratios are exploratory model governance diagnostics and do not constitute formal regulatory fair lending certification under ECOA/Regulation B.
> 7. **Portfolio / Research Prototype:** This repository is an educational demonstration of explainable credit risk modeling, calibrated probability estimation, and model governance, not an authorized banking microservice.

BY R.SANJAY