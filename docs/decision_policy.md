# Decision Policy & Threshold Analysis

## 1. Overview & Separation of Concerns

A core principle of this credit risk engine is that **the machine learning model does not make lending decisions**. 

- The machine learning model (XGBoost + Platt Calibration) produces a statistically reliable **Probability of Default (PD)**.
- The **Decision Policy** ([DecisionPolicy](file:///Users/sanjay/Desktop/credit-risk-engine/src/decision.py)) takes the calibrated PD and applies business thresholds to categorize risk into operational tiers and recommend actions (`APPROVE`, `MANUAL_REVIEW`, `REJECT`).

> [!IMPORTANT]
> **Illustrative Project Assumptions**:  
> All thresholds documented here (`0.10` and `0.20`) and any associated cost-tradeoff analyses are **illustrative project assumptions** designed for system demonstration. They do **not** represent official banking regulations, RBI/Basel mandates, credit bureau benchmarks (CIBIL/Experian), or an economically optimal policy for any real-world financial institution. The current illustrative policy remains unchanged.

---

## 2. Current Illustrative Policy Architecture

The system implements `illustrative_policy_v2` with the following tier definitions:

| Calibrated PD Range | Risk Tier | Decision Action | Operational Treatment | Validation Portfolio Share | Empirical Default Rate |
|---|---|---|---|---:|---:|
| $\text{PD} < 10.0\%$ | `LOW` | `APPROVE` | Automated approval for standard credit origination. | **73.51%** (33,910 loans) | **5.39%** |
| $10.0\% \le \text{PD} < 20.0\%$ | `MEDIUM` | `MANUAL_REVIEW` | Routed to credit underwriting officer; secondary income verification required. | **21.99%** (10,145 loans) | **13.45%** |
| $\text{PD} \ge 20.0\%$ | `HIGH` | `REJECT` | Exceeds risk appetite; adverse action notice issued with top non-causal reason codes. | **4.49%** (2,072 loans) | **25.63%** |

**Hard rules (added in `illustrative_policy_v2`).** Trees extrapolate flat outside the training range, so the PD alone can approve an impossible application. A rule hit never leaves `APPROVE`: it raises the decision to at least `MANUAL_REVIEW` (risk at least `MEDIUM`); `REJECT` stays `REJECT`, and the PD is unchanged. The fired rules are returned as `policy_rules` and recorded on the audit row; `model_decision` holds the PD-only decision when a rule changed it. Limits are illustrative, set at or just beyond the training envelope in `models/ood_detector.joblib`:

| Rule | Limit | Basis |
|---|---|---|
| `MIN_INCOME` | annual income below 15,000 | 0.05th percentile is 31,500 |
| `MAX_CREDIT_TO_INCOME` | `AMT_CREDIT / AMT_INCOME_TOTAL` above 25 | 99.95th percentile is 21.9 |
| `MAX_ANNUITY_TO_INCOME` | `AMT_ANNUITY / AMT_INCOME_TOTAL` above 1.0 (a roughly monthly payment against annual income) | 99.95th percentile is 0.81 |
| `MAX_CREDIT` | credit above 3,000,000 | 99.95th percentile is 2.52M |
| `OOD_HIGH` | out-of-distribution severity `HIGH` | applied only where the OOD check is computed (`/assess`, batch, counteroffers); not on the simulate, price or risk-map grids |

*Key Takeaways from Empirical Validation Evaluation:*
1. **Clear Risk Monotonicity:** Observed cohort default rates scale monotonically across the policy tiers (5.39% $\to$ 13.45% $\to$ 25.63%), demonstrating that the calibrated PD reliably stratifies applicant risk.
2. **Defensible Portfolio Segregation:** The approved tier exhibits an empirical default rate substantially lower than the population baseline (5.39% vs. 8.07%), while high-risk auto-rejections concentrate over 3x the baseline default rate (25.63%).

---

## 3. Threshold Sweep Analysis on Validation Data

To understand how shifting the policy threshold impacts lending volume and risk exposure, a granular sweep was evaluated across the **46,127 validation applicants** (the test set was held strictly untouched).

```bash
PYTHONPATH=. python -m scripts.analyze_thresholds
```

### Validation Sweep Summary Table

| Threshold ($t$) | Precision (Default Accuracy) | Recall (Default Capture) | Approval Rate (PD < $t$) | False Positives (Declined Non-Defaults) | False Negatives (Approved Defaults) | Approved Tier Default Rate |
|---:|---:|---:|---:|---:|---:|---:|
| **0.05** | 10.51% | 85.79% | 34.07% | 27,217 | 529 | 3.37% |
| **0.08** | 13.45% | 63.53% | 61.87% | 15,222 | 1,358 | 4.76% |
| **0.10** | **15.52%** | **50.91%** | **73.51%** | **10,321** | **1,828** | **5.39%** |
| **0.12** | 17.56% | 39.98% | 81.62% | 6,991 | 2,235 | 5.94% |
| **0.15** | 20.65% | 27.50% | 89.25% | 3,936 | 2,700 | 6.56% |
| **0.20** | **25.63%** | **14.26%** | **95.51%** | **1,541** | **3,193** | **7.25%** |
| **0.25** | 30.71% | 7.01% | 98.16% | 589 | 3,463 | 7.65% |
| **0.30** | 35.39% | 2.93% | 99.33% | 199 | 3,615 | 7.89% |

*Associated Artifacts:*
- `reports/validation/threshold_analysis.json`
- `reports/validation/threshold_tradeoffs.png`

---

## 4. Fundamental Operational Trade-Offs

Threshold selection in credit scoring involves an unavoidable trade-off between two competing business objectives:

```text
               Lower Threshold (e.g. 0.05)            Higher Threshold (e.g. 0.25)
               ---------------------------            ----------------------------
Credit Risk    Conservative / Low Default Rate        Aggressive / High Volume
Approval Rate  Low (~34% approved)                    High (~98% approved)
False Negatives Low (529 missed defaults)              High (3,463 missed defaults)
False Positives High (27,217 good borrowers declined) Low (589 good borrowers declined)
Revenue Impact Lost interest margin                   Increased write-offs/charge-offs
```

### 1. Default Capture (Recall) vs. Originating Good Loans (Specificity)
- At $t = 0.05$, the model captures **85.79% of all defaults**, keeping default rates in approved loans down to 3.37%. However, it declines over 65% of applicants, falsely rejecting 27,217 non-defaulting borrowers.
- At $t = 0.20$, false rejections drop dramatically to 1,541 borrowers, and 95.51% of applications pass. However, default capture falls to 14.26%, leaving 3,193 defaulting loans in the approved portfolio.

### 2. The Role of the Manual Review Band ($0.10 \le \text{PD} < 0.20$)
Instead of forcing a binary approve/reject decision, the three-tier policy utilizes `MANUAL_REVIEW` for the 21.99% of applicants where the model indicates elevated, but not disqualifying, risk. This allows a human underwriter to:
- Review mitigating documents (additional collateral, debt consolidation, verified payslips).
- Restructure loan terms (lower credit limit, shorter tenure, higher interest rate).
- Avoid binary rejection of borderline borrowers.

---

## 5. Illustrative Cost-Sensitive Scenario Analysis

In commercial lending, the cost of a default (False Negative) is typically much higher than the lost net interest margin of a rejected good borrower (False Positive).

To demonstrate how cost sensitivity is modeled, we evaluated an **explicitly illustrative scenario**:
- Let cost of False Negative ($C_{\text{FN}}$) = 5 units (unrecovered principal minus recovery).
- Let cost of False Positive ($C_{\text{FP}}$) = 1 unit (forgone origination margin / lifetime interest).

$$\text{Illustrative Unit Cost} = \frac{5 \times \text{FN} + 1 \times \text{FP}}{N}$$

| Threshold | FN Count | FP Count | Illustrative Unit Cost |
|---:|---:|---:|---:|
| 0.05 | 529 | 27,217 | 0.6473 |
| 0.08 | 1,358 | 15,222 | 0.4772 |
| **0.10** | **1,828** | **10,321** | **0.4219** |
| **0.12** | **2,235** | **6,991** | **0.3938** |
| 0.15 | 2,700 | 3,936 | 0.3780 |
| 0.20 | 3,193 | 1,541 | 0.3794 |
| 0.25 | 3,463 | 589 | 0.4314 |

> [!WARNING]
> **Important Caveat**:  
> The 5:1 cost ratio is purely illustrative. In real banking, cost ratios vary significantly by asset class (unsecured personal loans vs. mortgages), product pricing, recovery rates, and macro environment. This analysis demonstrates the methodology, but **no claim is made that any specific threshold is economically optimal**.

---

## 6. Policy Governance & Immutability

1. **Independent Policy Versioning:** The policy version (`illustrative_policy_v2`) is managed independently of the machine learning model version (`xgboost_calibrated_v1`). Business risk committees can adjust thresholds without retraining models.
2. **Untouched Test Set Guarantee:** All threshold evaluations and trade-off simulations were conducted solely on the validation split. The test set was not used to search for or optimize thresholds.
3. **Preservation of Existing Policy:** The project retains the baseline thresholds (`0.10` and `0.20`) to maintain consistency across the API and frontend dashboard.
