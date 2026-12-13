# Decision Engine & Reason Codes (Phase 2B)

## 1. Purpose of the Decision Engine

The purpose of the decision engine is to translate statistical machine-learning risk predictions into actionable, interpretable, and rule-governed credit decisions. 

While the candidate machine-learning model (XGBoost) produces ranking scores and Platt scaling yields well-calibrated probabilities of default (PD), business lending systems require distinct and auditable stages to:
1. Categorize risk objectively into operational tiers.
2. Recommend lending actions (`APPROVE`, `MANUAL_REVIEW`, `REJECT`) governed by policy thresholds.
3. Provide adverse action and protective reason codes to applicants and risk officers explaining model factors without claiming false real-world causality.

---

## 2. Core Principle: Prediction != Explanation != Decision

A fundamental architectural principle of this system is the strict separation of concerns:

> **Prediction != Explanation != Decision**

```text
Raw Applicant Data
        |
        v
Leakage-Safe Feature Engineering
        |
        v
Candidate XGBoost Model
        |
        v
Raw Prediction (Score / Probability)
        |
        v
Platt / Sigmoid Calibration
        |
        v
Calibrated Probability of Default (PD)
        |
        +-----------------------------------+
        |                                   |
        v                                   v
TreeSHAP Attribution Layer         Business Decision Policy
        |                                   |
        v                                   v
Non-Causal Reason Codes            Risk Category (LOW / MEDIUM / HIGH)
                                            |
                                            v
                                   Lending Decision
                               (APPROVE / MANUAL_REVIEW / REJECT)
```

The system strictly enforces this separation:
* **The ML model predicts:** Computes raw default risk from origination-time borrower features.
* **Calibration standardizes:** Adjusts raw probabilities so numerical values accurately represent actual default rates.
* **SHAP explains:** Measures which model features pushed the prediction away from the baseline.
* **Reason codes interpret:** Translates top SHAP values into understandable, non-causal language.
* **Decision policy governs:** Determines the lending outcome (`APPROVE`, `MANUAL_REVIEW`, `REJECT`) based **solely** on calibrated PD and policy thresholds.

---

## 3. Separation of Concerns Explained

| Concern | Component | Question Answered | Output Type |
|---|---|---|---|
| **Prediction** | XGBoost Candidate | How does this applicant rank relative to historical defaults? | Raw probability score `[0, 1]` |
| **Calibration** | Platt Scaling (Validation-fit) | What is the statistically reliable default probability? | Calibrated PD `[0, 1]` |
| **Explanation** | TreeSHAP Explainer | Which feature weights moved the model output higher or lower? | Numeric SHAP attributions |
| **Interpretation** | Reason Code Engine | How can we articulate top model factors for humans without claiming causality? | Structured reason statements |
| **Risk Category** | Decision Policy | Which risk tier does this calibrated PD fall into? | `LOW`, `MEDIUM`, `HIGH` |
| **Decision** | Decision Policy | What lending action should the business take under current risk tolerances? | `APPROVE`, `MANUAL_REVIEW`, `REJECT` |

---

## 4. Why SHAP Does Not Determine Approve / Reject

In this architecture, **SHAP values MUST NOT directly determine or alter the lending decision**.

1. **Attribution vs. Outcome:** SHAP values explain *internal model behavior* relative to the dataset average. A borrower may have positive SHAP contributions (factors that increased predicted risk) while still maintaining an exceptionally low overall calibrated PD (e.g., PD = 2.5%), which easily warrants an approval.
2. **Policy Stability & Auditability:** Credit decisions must be governed by transparent, accountable, and auditable risk thresholds approved by risk committees and compliance bodies. Basing decisions directly on ad-hoc SHAP heuristics violates regulatory consistency.
3. **Gaming Prevention:** If decision rules directly check individual SHAP features, policies become brittle to feature interaction artifacts.

---

## 5. Why Reason Codes Are Not Causal Explanations

Reason codes provide adverse action and transparency disclosures by summarizing top positive and negative SHAP attributions. However:

> **Reason codes describe model attribution, NOT real-world causality.**

* **No Causal Proof:** A positive SHAP value on `DAYS_LAST_PHONE_CHANGE` means the model associated a recent phone change with higher risk in the training data; it does **not** mean that changing a phone number causes a borrower to default.
* **Correlation & Dataset Bias:** Tree models capture complex statistical associations, proxy variables, and historical reporting anomalies.
* **Strict Non-Causal Language:** All generated reason codes explicitly use non-causal framing such as *"contributed to higher predicted risk"* or *"reduced the model's predicted risk"*, strictly avoiding causal claims like *"this feature caused the applicant to default"*.

---

## 6. Illustrative Policy Thresholds & Risk Bands

The default decision policy (`illustrative_policy_v2`) implements the following initial thresholds:

| Calibrated PD Range | Risk Category | Recommended Action | Description |
|---|---|---|---|
| $\text{PD} < 0.10$ | `LOW` | `APPROVE` | Low estimated default probability; eligible for standard origination. |
| $0.10 \le \text{PD} < 0.20$ | `MEDIUM` | `MANUAL_REVIEW` | Moderate estimated default risk; referred to credit officer for manual underwriting or additional documentation. |
| $\text{PD} \ge 0.20$ | `HIGH` | `REJECT` | High estimated default probability exceeding portfolio risk appetite. |

> [!IMPORTANT]
> **Illustrative Project Assumptions**:
> These thresholds (`0.10` and `0.20`) are illustrative portfolio assumptions for this demonstration MVP. They are **not** official banking thresholds, RBI regulations, CIBIL benchmarks, or Basel III standards. The `DecisionPolicy` class is fully configurable to support alternative portfolio risk tolerances.

---

## 7. Model Versioning & Policy Versioning

To maintain governance and traceability, model artifacts and business policies are versioned independently:

* **`model_version`:** `"xgboost_calibrated_v1"` — identifies the frozen pipeline consisting of Phase 1 feature engineering, candidate XGBoost model, and Phase 2A Platt calibrator.
* **`policy_version`:** `"illustrative_policy_v2"` — identifies the business threshold configuration (`approve_threshold=0.10`, `review_threshold=0.20`).

Independent versioning allows credit risk policies to be updated or tuned without retraining or refitting underlying machine learning models.

---

## 8. Complete Assessment Flow & Output Schema

The primary entry point for Python inference is `assess_applicant()` in `src/predict.py`.

### Example Invocation

```python
import pandas as pd
from src.predict import assess_applicant

# Load applicant row
applicant = pd.read_csv("data/raw/application_train.csv", nrows=1)

# Execute full assessment
assessment = assess_applicant(applicant)
```

### Output Schema

```json
{
  "model_version": "xgboost_calibrated_v1",
  "raw_probability": 0.653118908405304,
  "pd": 0.15429095656953706,
  "risk_category": "MEDIUM",
  "decision": "MANUAL_REVIEW",
  "reason_codes": [
    {
      "feature": "employment_years",
      "direction": "increases_risk",
      "shap_value": 0.23986762762069702,
      "reason": "Shorter employment tenure contributed to higher predicted risk."
    },
    {
      "feature": "AMT_GOODS_PRICE",
      "direction": "increases_risk",
      "shap_value": 0.227944016456604,
      "reason": "The goods price of the loan contributed to higher predicted risk."
    },
    {
      "feature": "NAME_INCOME_TYPE_Working",
      "direction": "increases_risk",
      "shap_value": 0.07723952829837799,
      "reason": "Income type categorization as working contributed to higher predicted risk."
    },
    {
      "feature": "goods_to_credit",
      "direction": "decreases_risk",
      "shap_value": -0.07454019784927368,
      "reason": "A higher goods-to-credit ratio contributed to lower predicted risk."
    },
    {
      "feature": "FLAG_PHONE",
      "direction": "decreases_risk",
      "shap_value": -0.06742395460605621,
      "reason": "The model associated this feature with lower predicted risk."
    },
    {
      "feature": "FLAG_WORK_PHONE",
      "direction": "decreases_risk",
      "shap_value": -0.06343257427215576,
      "reason": "Presence of a verified work phone contributed to lower predicted risk."
    }
  ],
  "policy": {
    "policy_version": "illustrative_policy_v2",
    "thresholds": {
      "approve_threshold": 0.1,
      "review_threshold": 0.2
    }
  }
}
```

---

## 9. Dataset Disclaimer & Limitations

1. **Public Proxy Dataset:** This project uses the public **Home Credit Default Risk** dataset. It serves as a research and portfolio proxy for real-world loan origination workflows and does not represent actual live bank or consumer records.
2. **Static Historical Data:** The dataset represents a historical snapshot without live macroeconomic adjustments or ongoing outcome tracking.
3. **Illustrative Governance:** This decision engine is a technical proof-of-concept for explainable credit scoring; it does not replace a comprehensive fair lending review, FCRA adverse action framework, or production credit policy committee.
