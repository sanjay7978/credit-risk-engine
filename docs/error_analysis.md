# Model Robustness & Error Analysis

## 1. Objective: "Where Does the Model Make Mistakes?"

Credit risk modeling is inherently probabilistic. In an imbalanced problem (approx. 8% default rate), no model achieves perfect separation. Understanding the characteristics of model errors is essential for establishing operational controls, secondary manual reviews, and credit risk policy guardrails.

This analysis evaluates:
1. **False Negatives (FN):** Borrowers predicted as low risk ($\text{PD} < 0.10$) who ultimately defaulted.
2. **False Positives (FP):** Borrowers flagged as elevated risk ($\text{PD} \ge 0.10$) who successfully repaid.
3. **Probability Distributions:** How effectively calibrated probabilities separate defaulters from non-defaulters.
4. **Performance Across Risk Tiers:** Error rates and default concentrations across operational tiers.

> [!NOTE]
> **Evaluation Scope**:  
> Error analysis was performed using the 46,127 validation applicants to preserve the untouched status of the test set. All attributes analyzed are strictly financial, occupational, and application parameters legitimately available at origination. No sensitive demographics or unsupported fairness claims are introduced.

---

## 2. Prediction Quadrants Overview

At the illustrative approval threshold ($t = 0.10$):

```text
                               Actual Non-Defaulters (0)      Actual Defaulters (1)
                             +-----------------------------+-----------------------------+
Predicted Low Risk           | True Negatives (TN)         | False Negatives (FN)        |
(PD < 0.10)                  | 32,082 applicants (69.55%)  | 1,828 applicants (3.96%)    |
"Automated Approval"         | Repaid as predicted         | Missed defaults             |
                             +-----------------------------+-----------------------------+
Predicted Elevated Risk      | False Positives (FP)        | True Positives (TP)         |
(PD >= 0.10)                 | 10,321 applicants (22.38%)  | 1,896 applicants (4.11%)    |
"Manual Review or Decline"   | False alarm / Good rejected | Correctly flagged defaults  |
                             +-----------------------------+-----------------------------+
```

*Associated Artifacts:*
- `reports/validation/error_analysis.json`
- `reports/validation/error_analysis_distributions.png`

---

## 3. Financial & Behavioral Profile Comparison

A comparison of key features across prediction quadrants reveals why errors occur:

| Metric | True Negatives (TN) | False Negatives (FN) | False Positives (FP) | True Positives (TP) |
|---|---:|---:|---:|---:|
| **Sample Count** | 32,082 | **1,828** | **10,321** | 1,896 |
| **Share of Validation Split** | 69.55% | **3.96%** | **22.38%** | 4.11% |
| **Mean Annual Income ($)** | $173,300 | **$171,896** | **$153,988** | $152,652 |
| **Mean Credit Amount ($)** | $632,708 | **$638,661** | **$500,452** | $505,022 |
| **Mean Credit-to-Income** | 4.06 | **4.20** | **3.67** | 3.72 |
| **Mean Annuity-to-Income** | 0.18 | **0.18** | **0.19** | 0.19 |
| **Mean Employment (Years)** | 7.94 yrs | **6.96 yrs** | **3.44 yrs** | 3.32 yrs |
| **Mean Phone Age (Days)** | -1,084 days | **-1,009 days** | **-622 days** | -585 days |

---

## 4. Why False Negatives Occur (Missed Defaults)

**Profile:** 1,828 applicants (3.96% of the portfolio).

### Diagnostic Findings:
1. **Appearance of Financial Stability:** On paper at origination, False Negatives look nearly identical to True Negatives. Their mean income ($171,896 vs $173,300) and employment stability (6.96 years vs 7.94 years) appear sound.
2. **Unobserved Post-Origination Shocks:** Static origination data cannot predict sudden life events:
   - Unexpected unemployment, business failure, or salary reduction.
   - Medical crises or family emergencies.
   - Secondary debt accumulated through unrecorded credit lines or informal loans.
3. **Model Limitation:** Features available at loan origination have an inherent theoretical ceiling on predictive power. No machine learning model can foresee post-disbursement macroeconomic or personal shocks from origination data alone.

### Mitigation:
- The 5.39% default rate in the approved tier represents an acceptable portfolio loss allowance in standard retail lending.
- Portfolio limits, insurance requirements, or periodic post-disbursement bureau monitoring can mitigate unobserved risk.

---

## 5. Why False Positives Occur (Good Borrowers Flagged)

**Profile:** 10,321 applicants (22.38% of the portfolio).

### Diagnostic Findings:
1. **Elevated Statistical Risk Markers:** False Positives have measurably shorter employment tenures (mean 3.44 years vs 7.94 years) and more frequent phone/contact updates (mean -622 days vs -1,084 days).
2. **Correlation is Not Destiny:** While shorter job tenure is statistically correlated with default across large populations, the vast majority of individuals with short tenure still honor their debts. Because default is a rare event (8%), high statistical risk flags many performing borrowers.
3. **Informal Mitigants:** Borrowers in this group often possess unmeasured compensating factors (family financial support, personal savings, non-payroll earnings) that prevent default despite higher volatility.

### Operational Value of the `MANUAL_REVIEW` Band:
Rather than declining all 10,321 False Positives, the three-tier policy assigns those with $0.10 \le \text{PD} < 0.20$ to **Manual Review**. An underwriter can verify collateral, bank statements, or employer contracts, preventing unnecessary customer friction and capturing revenue from creditworthy borrowers.

---

## 6. Risk Tier Error Monotonicity

The distribution of empirical defaults across policy risk bands validates model calibration:

| Policy Risk Tier | Calibrated PD Range | Applicants Evaluated | Observed Defaults | Empirical Default Rate | Operational Risk Assessment |
|---|---|---:|---:|---:|---|
| `LOW` | $\text{PD} < 0.10$ | 33,910 | 1,828 | **5.39%** | Well within acceptable risk appetite. |
| `MEDIUM` | $0.10 \le \text{PD} < 0.20$ | 10,145 | 1,365 | **13.45%** | 2.5x higher risk; warrants manual scrutiny. |
| `HIGH` | $\text{PD} \ge 0.20$ | 2,072 | 531 | **25.63%** | Nearly 5x higher risk; automated rejection justifiable. |

### Conclusion
The empirical default rate strictly escalates from **5.39% $\to$ 13.45% $\to$ 25.63%**, confirming that while individual predictions may exhibit false alarms or missed events, the aggregate ranking and calibrated tiers are robust, monotonic, and operationally reliable.
