# Explainable Credit Risk & Loan Default Decision Engine

An end-to-end AI/ML portfolio project for estimating **Probability of Default (PD)** at loan origination, explaining model predictions, and converting risk estimates into an illustrative lending decision.

> **Current status:** Phase 3 Complete — FastAPI Backend & React Decision Dashboard  
> **Dataset:** Home Credit Default Risk (public dataset)  
> **Scope:** Portfolio/research MVP, not a production banking system.

---

## 1. Project Goal

The goal is to build a simplified credit-risk decision engine that answers:

> Given information legitimately available when a loan application is made, how likely is the borrower to default, why did the model make that prediction, and what action would an illustrative business policy recommend?

The project separates four different concerns:

1. **Prediction** — estimate Probability of Default.
2. **Calibration** — determine whether predicted probabilities are reliable.
3. **Explainability** — understand why a prediction was made.
4. **Decision policy** — translate PD into an illustrative approve/review/reject action.

---

# 2. High-Level Architecture

```text
Applicant Information
        |
        v
Data Validation
        |
        v
Leakage-Safe Feature Engineering
        |
        v
Train / Validation / Test Split
        |
        v
Preprocessing
        |
        +----------------------+
        |                      |
        v                      v
Logistic Regression       XGBoost
        |                      |
        +----------+-----------+
                   |
                   v
             Model Evaluation
                   |
                   v
            Candidate Model
                   |
                   v
        Probability Calibration
                   |
                   v
             Calibrated PD
                   |
                   v
                 SHAP
                   |
                   v
             Reason Codes
                   |
                   v
              Risk Band
                   |
                   v
         Cost-Based Decision
                   |
          +--------+--------+
          |        |        |
       Approve   Review    Reject
                   |
                   v
                FastAPI
                   |
                   v
                React UI
```

---

# 3. Project Phases

The project is intentionally divided into phases so each phase produces a working increment.

## Phase 1 — Core Credit Risk ML Engine

### Goal

Build a reliable, leakage-safe ML pipeline that predicts default risk.

### Scope

- Dataset understanding
- Business problem definition
- Target definition
- Prediction point
- Feature availability analysis
- Leakage analysis
- Missing-value analysis
- Class imbalance analysis
- Feature engineering
- Train/validation/test split
- Preprocessing
- Logistic Regression baseline
- XGBoost candidate
- Model evaluation
- Model comparison

### Metrics

- ROC-AUC
- PR-AUC
- Precision
- Recall
- F1
- Confusion Matrix
- KS
- Brier Score

### Deliverable

```text
Raw Dataset
    ↓
Validation
    ↓
Leakage-Safe Features
    ↓
Train / Validation / Test
    ↓
Preprocessing
    ↓
Logistic Regression
    ↓
XGBoost
    ↓
Evaluation
    ↓
Selected Candidate Model
```

### Status

- [x] Dataset downloaded
- [x] Dataset inspected
- [x] Prediction problem defined
- [x] Target verified
- [x] Prediction point defined
- [x] Leakage analysis completed
- [x] Feature set finalized
- [x] Split strategy finalized
- [x] Preprocessing implemented
- [x] Logistic Regression trained
- [x] XGBoost trained
- [x] Evaluation completed
- [x] Candidate model selected: XGBoost

---

## Phase 2 — Calibration, Explainability & Decision Engine

### Goal

Turn the ML model into an interpretable risk-decision engine.

### Components

**Probability Calibration**
- Calibration curve
- Brier score
- Sigmoid/Platt calibration
- Isotonic calibration when appropriate
- Before/after calibration comparison

**Explainability**
- SHAP global explanation
- SHAP local explanation
- Feature importance
- Risk factors
- Protective factors
- Human-readable reason codes

**Risk Bands**

Illustrative categories:

```text
Low
Medium
High
Very High
```

These thresholds are project assumptions, not official banking or CIBIL thresholds.

**Decision Policy**

```text
Calibrated PD
      |
      v
Business Policy
      |
      +----------+----------+
      |          |          |
   Approve     Review     Reject
```

Decision thresholds will be based on explicitly documented illustrative costs/constraints.

### Example Output

```text
Probability of Default: 18.4%

Risk Category: Medium

Recommended Action: Manual Review

Risk Factors:
- High debt burden
- High credit utilization

Protective Factors:
- Stable employment
- Long credit history
```

The numerical values above are illustrative only.

### Status

- [x] Calibration implemented
- [x] Calibration curve created
- [x] SHAP implemented
- [x] Global explanation created
- [x] Local explanation created
- [x] Reason codes created
- [x] Risk bands defined
- [x] Cost assumptions documented
- [x] Decision policy implemented

---

## Phase 3 — API & Frontend

### Goal

Expose the ML decision engine through a simple usable application.

### Backend

Technology:

- Python
- FastAPI
- Pydantic

Initial endpoints:

```text
GET  /health
POST /assess
GET  /metrics
```

The `/assess` response should contain:

```text
Probability of Default
Risk Band
Decision
Risk Factors
Protective Factors
Model Version
```

### Frontend

Technology:

- React
- Tailwind CSS

Essential pages:

1. **Applicant Assessment**
2. **Risk Result**
3. **Model Metrics**

The frontend is a presentation layer. Core ML logic remains in the backend/model pipeline.

### Status

- [x] FastAPI application (`backend/main.py`)
- [x] Input validation (`backend/schemas.py`)
- [x] `/health` endpoint
- [x] `/assess` endpoint
- [x] `/presets` authentic dataset profiles
- [x] React application (`frontend/`)
- [x] Applicant form with financial, demographic & employment fields
- [x] Risk result & decision banner (`APPROVE` / `MANUAL_REVIEW` / `REJECT`)
- [x] TreeSHAP reason codes display with non-causal language
- [x] Full test suite (38 automated unit & API integration tests)

### How to Run Locally

#### 1. Start FastAPI Backend
```bash
PYTHONPATH=. .venv/bin/uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```
API Documentation will be accessible at `http://localhost:8000/docs`.

#### 2. Start React Frontend
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173` in your browser.

#### 3. Run Test Suite
```bash
PYTHONPATH=. .venv/bin/pytest -v
```

---

## Phase 4 — Monitoring & Production Improvements

### Goal

Gradually improve reliability, monitoring, and model governance.

### P1 — Implement if time permits

- Prediction drift
- PSI
- Model versioning
- SQLite persistence
- Docker
- Additional automated tests

### P2 — Future Improvements

- Performance drift
- PostgreSQL
- MLflow
- WOE / IV
- Traditional credit scorecard
- Monotonic constraints
- Fairness analysis
- Champion/challenger modeling
- Advanced monitoring
- Automated retraining

Performance drift requires actual future outcomes, so it should not be presented as real production monitoring when using only a static historical dataset.

### Status

- [ ] Prediction drift
- [ ] PSI
- [ ] Model versioning
- [ ] SQLite
- [ ] Docker
- [ ] Advanced monitoring
- [ ] Model governance

---

# 4. Feature Priority

## P0 — Required

```text
Problem definition
Target definition
Prediction point
Leakage analysis
Feature engineering
Validation
Train/validation/test split
Logistic Regression
XGBoost
ROC-AUC
PR-AUC
Precision
Recall
F1
KS
Brier Score
Calibration
SHAP
Reason Codes
Risk Bands
Cost-Based Decision Policy
FastAPI
Basic React UI
```

## P1 — Add after the MVP

```text
PSI
Prediction Drift
SQLite
Docker
Model Versioning
Additional Tests
```

## P2 — Future versions

```text
PostgreSQL
MLflow
WOE / IV
Credit Scorecard
Monotonic Constraints
Fairness Analysis
Champion / Challenger
Performance Drift
LLM Explanation Layer
Deep Learning
Kubernetes
Microservices
```

---

# 5. Dataset

## Home Credit Default Risk

The project currently uses the public **Home Credit Default Risk** dataset.

The raw dataset should remain unchanged.

Recommended structure:

```text
data/
├── raw/
└── processed/
```

- `data/raw/` contains original downloaded files.
- `data/processed/` contains cleaned/model-ready data.

The dataset is a public-data proxy for real-world loan-origination data. It is not real bank/customer data.

---

# 6. Credit Risk Problem Definition

Before model training, explicitly define:

| Item | Definition |
|---|---|
| Unit of prediction | One loan/application |
| Prediction point | Loan application/origination time |
| Target | Defined default outcome |
| Positive class | Default event |
| Negative class | Non-default outcome |
| Observation window | Historical information legitimately available at prediction time |
| Outcome window | Future period over which the default outcome is measured |

The exact definitions must be verified against the selected dataset. They must not be invented merely to fit the architecture.

---

# 7. Leakage Prevention

A feature should only be used if it would genuinely be available at the prediction point.

Potential leakage includes:

- Future repayment information
- Future delinquency information
- Post-origination status
- Variables generated after the loan decision
- Target-derived variables

For each important feature, document:

```text
Feature
→ Meaning
→ Available at prediction time?
→ Keep / Remove
→ Reason
```

---

# 8. Model Strategy

## Baseline

### Logistic Regression

Used as a simple, interpretable baseline.

Typical preprocessing:

```text
Numerical
→ Imputation
→ Scaling

Categorical
→ Imputation
→ One-Hot Encoding
```

## Candidate

### XGBoost

Used to capture nonlinear relationships and feature interactions.

Hyperparameter tuning should remain modest. The goal is a strong portfolio MVP, not a Kaggle competition-winning model.

---

# 9. Evaluation Strategy

Accuracy is **not** the primary metric because credit-risk datasets can be imbalanced.

Primary evaluation:

```text
ROC-AUC
PR-AUC
Precision
Recall
F1
KS
Brier Score
```

Also inspect:

- Confusion matrix
- ROC curve
- Precision-Recall curve
- Probability distribution
- Calibration curve after Phase 2

For threshold-dependent metrics, always document the threshold used.

Never fabricate metrics.

---

# 10. Model Selection

The final model should not automatically be XGBoost simply because it is more advanced.

Compare models using:

- Discrimination
- PR-AUC
- Probability quality
- Precision/recall tradeoff
- Stability
- Complexity
- Business usefulness

The selected model must be justified using actual experimental results.

---

# 11. Project Structure

```text
credit-risk-engine/
│
├── data/
│   ├── raw/
│   └── processed/
│
├── notebooks/
│   ├── 01_data_understanding.ipynb
│   ├── 02_feature_engineering.ipynb
│   ├── 03_model_training.ipynb
│   ├── 04_model_evaluation.ipynb
│   ├── 05_probability_calibration.ipynb
│   └── 06_shap_explainability.ipynb
│
├── src/
│   ├── validation.py
│   ├── preprocessing.py
│   ├── features.py
│   ├── train.py
│   ├── evaluate.py
│   ├── calibration.py
│   ├── explain.py
│   ├── reason_codes.py
│   ├── decision.py
│   └── predict.py
│
├── models/
│   ├── baseline/
│   ├── candidate/
│   ├── platt_calibrator.joblib
│   ├── calibrated_xgboost_predictor.joblib
│   └── model_metadata.json
│
├── docs/
│   ├── problem_definition.md
│   ├── data_dictionary.md
│   ├── leakage_analysis.md
│   ├── modeling_strategy.md
│   ├── calibration.md
│   ├── explainability.md
│   ├── decision_engine.md
│   └── api.md
│
├── reports/
│   ├── phase1/
│   └── phase2a/
│
├── tests/
│   ├── conftest.py
│   ├── test_validation.py
│   ├── test_preprocessing.py
│   ├── test_features.py
│   ├── test_train.py
│   ├── test_calibration.py
│   ├── test_explain.py
│   ├── test_decision.py
│   ├── test_reason_codes.py
│   ├── test_predict.py
│   └── test_api.py
│
├── backend/
│   ├── main.py
│   ├── schemas.py
│   ├── presets.json
│   └── requirements.txt
│
├── frontend/
│   ├── src/
│   │   ├── App.jsx
│   │   ├── presets.js
│   │   └── index.css
│   ├── index.html
│   └── package.json
│
├── README.md
├── requirements.txt
└── .gitignore
```

---

# 12. Phase 1 Working Rules

During Phase 1:

### Do

- Inspect the actual dataset before making assumptions.
- Define the prediction point.
- Check feature availability.
- Identify leakage.
- Use reproducible preprocessing.
- Compare a simple baseline with a nonlinear model.
- Use appropriate credit-risk metrics.
- Save actual results.
- Document limitations.

### Do Not

- Fabricate metrics.
- Use future information.
- Assume a temporal split exists without evidence.
- Optimize primarily for accuracy.
- Perform massive hyperparameter searches.
- Add unnecessary infrastructure.
- Build the frontend before the ML pipeline works.
- Add SHAP/calibration/API prematurely.

---

# 13. Phase 1 Definition of Done

Phase 1 is complete when:

```text
Raw Data
   ↓
Validation
   ↓
Leakage Analysis
   ↓
Feature Engineering
   ↓
Train/Validation/Test
   ↓
Preprocessing
   ↓
Logistic Regression
   ↓
XGBoost
   ↓
Evaluation
   ↓
Candidate Model
```

works reproducibly and the project documents:

1. Dataset used
2. Prediction target
3. Prediction point
4. Feature availability assumptions
5. Leakage decisions
6. Split strategy
7. Class imbalance strategy
8. Logistic Regression results
9. XGBoost results
10. Candidate model selection
11. Limitations
12. Next phase

---

# 14. Resume Positioning

The project should be presented as an **AI/ML credit-risk system**, not primarily as a web application.

The strongest story is:

> Built an end-to-end explainable credit-risk decision engine that estimates probability of default from origination-time borrower information, evaluates model discrimination and probability quality, and translates risk estimates into an illustrative lending decision.

Only include numerical performance claims after obtaining them on a held-out test set.

Do not claim:

- Production-grade banking system
- Bank-ready credit scoring
- CIBIL replacement
- Real-world bank deployment
- Certified fair lending
- Real-time performance monitoring

---

# 15. Future Roadmap

After the MVP is stable, improvements can be added incrementally:

```text
MVP
 ↓
Calibration
 ↓
SHAP
 ↓
Decision Policy
 ↓
API
 ↓
Frontend
 ↓
PSI / Prediction Drift
 ↓
Model Versioning
 ↓
SQLite / Docker
 ↓
WOE + IV / Scorecard
 ↓
Fairness
 ↓
Champion / Challenger
 ↓
Advanced Monitoring
```

The guiding principle is:

> **A smaller project that is genuinely understood and works end-to-end is more valuable than a large project with unfinished components.**
