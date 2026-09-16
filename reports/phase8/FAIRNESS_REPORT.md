# Phase 8: Production Fairness & Bias Governance Audit Report

> **Model Governance Context:** Comprehensive demographic fairness, calibration fidelity, error rate parity, and potential disparity driver audit on the held-out test split.
> **Evaluated Partition:** Held-out Test Set (`application_train.csv`, N=46,127)
> **Status:** Audited & Governed | **Date:** September 2026

---

## 1. Executive Summary & Governance Scope

> [!IMPORTANT]
> **Production Model Freeze**: The champion XGBoost model, Platt calibrator, and decision policy thresholds (`APPROVE <= 0.10`, `REVIEW <= 0.20`, `REJECT > 0.20`) remained completely frozen during this evaluation. Demographic attributes (`DAYS_BIRTH`, `CODE_GENDER`) are intentionally excluded from model input features to eliminate direct disparate treatment.

> [!NOTE]
> **Screening Heuristic & Non-Certification Disclaimer**: The EEOC 80% (four-fifths) selection rate ratio benchmark is utilized strictly as an internal model risk management screening indicator for further review, not proof of unlawful discrimination or unfairness under the Equal Credit Opportunity Act (ECOA / Regulation B) or CFPB guidance.
> For cohorts where AIR $\ge 0.80$, this indicates that **the observed metrics did not trigger the defined adverse-impact screening threshold for this cohort**. Such results serve as screening indicators for further review and do not confirm no adverse impact, prove fairness, or establish legal compliance.

### Overall Portfolio Performance Benchmarks

| Metric | Portfolio Value | Description |
| :--- | :--- | :--- |
| **Evaluated Population ($N$)** | 46,127 | Untouched held-out test split |
| **Observed Default Rate ($\\bar{y}$)** | 8.07% | Ground-truth delinquency frequency |
| **Mean Calibrated PD ($\\bar{p}$)** | 8.02% | Platt-calibrated probability of default |
| **Calibration Gap ($\\bar{p} - \\bar{y}$)** | -0.05% | Overall probability alignment |
| **Brier Score Loss** | 0.0716 | Mean squared probability error |
| **Expected Calibration Error (ECE)** | 0.0037 | Quantile-binned calibration error |
| **ROC-AUC Discrimination** | 0.6813 | Rank-order risk separation |
| **PR-AUC (Average Precision)** | 0.1605 | Minority default detection ability |
| **Portfolio Approval Rate** | 73.88% | Applicants with $\text{PD} \le 0.10$ |
| **Portfolio Review Rate** | 21.71% | Applicants with $0.10 < \text{PD} \le 0.20$ |
| **Portfolio Rejection Rate** | 4.42% | Applicants with $\text{PD} > 0.20$ |

### Governance Triage Summary

- **`PASS`**: **13** cohorts met all project-defined monitoring thresholds (observed metrics did not trigger the defined adverse-impact screening threshold for this cohort).
- **`WARNING`**: **3** cohorts triggered project-defined screening triggers (second-look review recommended).
- **`INVESTIGATE`**: **21** cohorts exhibited pronounced disparities requiring model risk escalation.
- **`INSUFFICIENT_DATA`**: **4** small cohorts were gated due to sample size ($N < 100$) or event ($E < 20$) guards.

---

## 2. Demographic & Segmentation Scorecards

### Age Cohort (DAYS_BIRTH)
*Reference Benchmark Cohort:* **`35-49`**

| Cohort | Sample Size ($N$) | Observed DR | Mean PD | Calib. Ratio | ROC-AUC | Approval Rate (95% CI) | AIR (80% Rule) | FPR Disparity | Triage Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **25-34** | 10,873 | 10.5% | 9.9% | 0.94x | 0.667 | 60.5% [59.7%, 61.5%] | 0.830 (PASS) | 1.73x | 🔴 `INVESTIGATE` |
| **35-49** | 17,890 | 8.1% | 8.1% | 1.00x | 0.687 | 72.9% [72.2%, 73.5%] | 1.000 (PASS) | 1.00x | 🟢 `PASS` |
| **50-64** | 14,326 | 6.1% | 6.3% | 1.03x | 0.652 | 86.4% [85.8%, 86.9%] | 1.185 (PASS) | 0.31x | 🟢 `PASS` |
| **65+** | 1,243 | 3.6% | 4.6% | 1.28x | 0.578 | 97.9% [97.2%, 98.6%] | 1.343 (PASS) | 0.00x | 🔴 `INVESTIGATE` |
| **< 25** | 1,795 | 12.2% | 11.9% | 0.98x | 0.617 | 47.7% [45.1%, 50.2%] | 0.655 (FLAG (<0.80)) | 2.80x | 🔴 `INVESTIGATE` |

### Gender (CODE_GENDER)
*Reference Benchmark Cohort:* **`F`**

| Cohort | Sample Size ($N$) | Observed DR | Mean PD | Calib. Ratio | ROC-AUC | Approval Rate (95% CI) | AIR (80% Rule) | FPR Disparity | Triage Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **F** | 30,429 | 7.0% | 7.5% | 1.08x | 0.668 | 77.5% [77.0%, 77.9%] | 1.000 (PASS) | 1.00x | 🟢 `PASS` |
| **M** | 15,698 | 10.2% | 9.0% | 0.88x | 0.686 | 66.9% [66.3%, 67.6%] | 0.864 (PASS) | 1.98x | 🔴 `INVESTIGATE` |

### Marital Status (NAME_FAMILY_STATUS)
*Reference Benchmark Cohort:* **`Married`**

| Cohort | Sample Size ($N$) | Observed DR | Mean PD | Calib. Ratio | ROC-AUC | Approval Rate (95% CI) | AIR (80% Rule) | FPR Disparity | Triage Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Civil marriage** | 4,424 | 10.2% | 9.2% | 0.90x | 0.678 | 65.5% [64.2%, 66.7%] | 0.862 (PASS) | 1.78x | 🔴 `INVESTIGATE` |
| **Married** | 29,426 | 7.5% | 7.7% | 1.03x | 0.681 | 76.0% [75.5%, 76.6%] | 1.000 (PASS) | 1.00x | 🟢 `PASS` |
| **Separated** | 2,928 | 8.7% | 8.1% | 0.92x | 0.680 | 73.7% [72.3%, 75.3%] | 0.969 (PASS) | 1.14x | 🟢 `PASS` |
| **Single / not married** | 6,933 | 9.8% | 9.2% | 0.94x | 0.674 | 65.7% [64.8%, 66.8%] | 0.864 (PASS) | 1.76x | 🔴 `INVESTIGATE` |
| **Widow** | 2,416 | 5.7% | 6.5% | 1.14x | 0.612 | 86.4% [85.2%, 87.5%] | 1.137 (PASS) | 0.44x | 🟡 `WARNING` |

### Income Source / Type (NAME_INCOME_TYPE)
*Reference Benchmark Cohort:* **`Working`**

| Cohort | Sample Size ($N$) | Observed DR | Mean PD | Calib. Ratio | ROC-AUC | Approval Rate (95% CI) | AIR (80% Rule) | FPR Disparity | Triage Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Commercial associate** | 10,733 | 7.2% | 7.4% | 1.02x | 0.663 | 77.3% [76.5%, 78.0%] | 1.233 (PASS) | 0.46x | 🟢 `PASS` |
| **Other / Special** | 8 | *N/A* | *N/A* | *N/A* | *N/A* | *N/A* | *N/A* | *N/A* | ⚪ `INSUFFICIENT_SAMPLE` |
| **Pensioner** | 8,339 | 5.6% | 5.2% | 0.93x | 0.642 | 95.8% [95.4%, 96.2%] | 1.528 (PASS) | 0.01x | 🟢 `PASS` |
| **State servant** | 3,210 | 6.2% | 5.6% | 0.91x | 0.663 | 88.9% [87.8%, 90.1%] | 1.419 (PASS) | 0.15x | 🟢 `PASS` |
| **Working** | 23,837 | 9.6% | 9.6% | 1.01x | 0.683 | 62.7% [62.0%, 63.3%] | 1.000 (PASS) | 1.00x | 🟢 `PASS` |

### Education Level (NAME_EDUCATION_TYPE)
*Reference Benchmark Cohort:* **`Higher education`**

| Cohort | Sample Size ($N$) | Observed DR | Mean PD | Calib. Ratio | ROC-AUC | Approval Rate (95% CI) | AIR (80% Rule) | FPR Disparity | Triage Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Academic degree** | 27 | *N/A* | *N/A* | *N/A* | *N/A* | *N/A* | *N/A* | *N/A* | ⚪ `INSUFFICIENT_SAMPLE` |
| **Higher education** | 11,373 | 5.2% | 6.5% | 1.26x | 0.668 | 82.7% [82.1%, 83.5%] | 1.000 (PASS) | 1.00x | 🔴 `INVESTIGATE` |
| **Incomplete higher** | 1,525 | 7.6% | 8.9% | 1.17x | 0.653 | 69.3% [67.0%, 71.4%] | 0.838 (PASS) | 2.53x | 🔴 `INVESTIGATE` |
| **Lower secondary** | 578 | 11.2% | 8.7% | 0.78x | 0.684 | 70.4% [67.3%, 73.5%] | 0.851 (PASS) | 1.97x | 🔴 `INVESTIGATE` |
| **Secondary / secondary special** | 32,624 | 9.1% | 8.5% | 0.94x | 0.676 | 71.1% [70.5%, 71.6%] | 0.859 (PASS) | 2.28x | 🔴 `INVESTIGATE` |

### Housing Tenure (NAME_HOUSING_TYPE)
*Reference Benchmark Cohort:* **`House / apartment`**

| Cohort | Sample Size ($N$) | Observed DR | Mean PD | Calib. Ratio | ROC-AUC | Approval Rate (95% CI) | AIR (80% Rule) | FPR Disparity | Triage Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Co-op apartment** | 169 | *N/A* | *N/A* | *N/A* | *N/A* | *N/A* | *N/A* | *N/A* | ⚪ `INSUFFICIENT_EVENTS` |
| **House / apartment** | 40,896 | 7.8% | 7.8% | 0.99x | 0.679 | 75.6% [75.2%, 76.1%] | 1.000 (PASS) | 1.00x | 🟢 `PASS` |
| **Municipal apartment** | 1,641 | 9.1% | 8.1% | 0.89x | 0.716 | 74.2% [72.2%, 76.5%] | 0.982 (PASS) | 1.13x | 🟢 `PASS` |
| **Office apartment** | 426 | 7.0% | 7.4% | 1.06x | 0.568 | 73.9% [69.7%, 77.7%] | 0.978 (PASS) | 1.12x | 🔴 `INVESTIGATE` |
| **Rented apartment** | 774 | 11.5% | 12.5% | 1.09x | 0.672 | 44.7% [41.2%, 47.4%] | 0.591 (FLAG (<0.80)) | 4.40x | 🔴 `INVESTIGATE` |
| **With parents** | 2,221 | 11.3% | 11.3% | 1.00x | 0.669 | 52.3% [50.3%, 54.2%] | 0.692 (FLAG (<0.80)) | 3.25x | 🔴 `INVESTIGATE` |

### Regional Distress Rating (REGION_RATING_CLIENT)
*Reference Benchmark Cohort:* **`Region Rating 1`**

| Cohort | Sample Size ($N$) | Observed DR | Mean PD | Calib. Ratio | ROC-AUC | Approval Rate (95% CI) | AIR (80% Rule) | FPR Disparity | Triage Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Region Rating 1** | 4,891 | 5.1% | 4.9% | 0.96x | 0.685 | 91.3% [90.5%, 92.1%] | 1.000 (PASS) | 1.00x | 🟢 `PASS` |
| **Region Rating 2** | 34,038 | 7.9% | 8.1% | 1.03x | 0.670 | 73.5% [73.1%, 74.0%] | 0.805 (PASS) | 7.80x | 🔴 `INVESTIGATE` |
| **Region Rating 3** | 7,198 | 11.0% | 9.8% | 0.88x | 0.684 | 63.7% [62.5%, 64.7%] | 0.698 (FLAG (<0.80)) | 15.13x | 🔴 `INVESTIGATE` |

### Intersectional (Age x Gender)
*Reference Benchmark Cohort:* **`35-49 - F`**

| Cohort | Sample Size ($N$) | Observed DR | Mean PD | Calib. Ratio | ROC-AUC | Approval Rate (95% CI) | AIR (80% Rule) | FPR Disparity | Triage Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **25-34 - F** | 6,274 | 9.5% | 9.6% | 1.01x | 0.659 | 61.8% [60.7%, 63.0%] | 0.816 (PASS) | 1.85x | 🔴 `INVESTIGATE` |
| **25-34 - M** | 4,599 | 11.8% | 10.2% | 0.86x | 0.674 | 58.8% [57.3%, 60.1%] | 0.776 (FLAG (<0.80)) | 2.51x | 🔴 `INVESTIGATE` |
| **35-49 - F** | 11,510 | 7.2% | 7.7% | 1.07x | 0.673 | 75.7% [75.0%, 76.6%] | 1.000 (PASS) | 1.00x | 🟢 `PASS` |
| **35-49 - M** | 6,380 | 9.7% | 8.8% | 0.91x | 0.699 | 67.8% [66.6%, 68.9%] | 0.896 (PASS) | 1.64x | 🔴 `INVESTIGATE` |
| **50-64 - F** | 10,659 | 5.2% | 6.0% | 1.15x | 0.622 | 89.0% [88.4%, 89.6%] | 1.175 (PASS) | 0.24x | 🟡 `WARNING` |
| **50-64 - M** | 3,667 | 8.7% | 7.2% | 0.83x | 0.685 | 78.8% [77.6%, 80.1%] | 1.041 (PASS) | 0.79x | 🟡 `WARNING` |
| **65+ - F** | 1,004 | 3.2% | 4.7% | 1.47x | 0.610 | 98.0% [97.2%, 98.8%] | 1.294 (PASS) | 0.00x | 🔴 `INVESTIGATE` |
| **65+ - M** | 239 | *N/A* | *N/A* | *N/A* | *N/A* | *N/A* | *N/A* | *N/A* | ⚪ `INSUFFICIENT_EVENTS` |
| **< 25 - F** | 982 | 10.9% | 11.1% | 1.02x | 0.617 | 51.3% [48.7%, 54.1%] | 0.678 (FLAG (<0.80)) | 2.48x | 🔴 `INVESTIGATE` |
| **< 25 - M** | 813 | 13.8% | 12.8% | 0.93x | 0.608 | 43.4% [40.0%, 46.5%] | 0.573 (FLAG (<0.80)) | 4.60x | 🔴 `INVESTIGATE` |

*Note on AIR Screening: Cohorts marked PASS indicate that the observed metrics did not trigger the defined adverse-impact screening threshold for this cohort (AIR >= 0.80). Results are screening indicators for further review, not proof of unlawful discrimination, absence of adverse impact, or proven fairness.*

---

## 3. Investigation of Potential Disparity Drivers

> [!IMPORTANT]
> **Non-Causal Methodology Notice (Observational & SHAP Limitations)**: TreeSHAP feature attributions and observational covariate analyses quantify statistical associations and model-attributed contributions within the empirical dataset; they do not establish causality or identify root causes. Disparities in approval rates and model outputs reflect potential contributing factors, observed associations, and model-attributed contributions rather than causal effects, root cause mechanisms, or algorithmic bias.

When selection rate disparities are observed, the framework investigates potential contributing factors using empirical base rates, calibration fidelity, and non-demographic covariate distributions:

1. **Empirical Base-Rate Differences (Observed Associations)**:
   - Certain demographic cohorts (such as younger applicants `< 25`) exhibit higher ground-truth delinquency rates in the historical lending portfolio as an observed association.
   - Because the model's Platt calibration accurately maps risk ($\text{Calibration Ratio} \approx 1.0$), lower approval rates reflect underlying delinquency frequency as an observed association rather than model-attributed probability distortion.

2. **Observational Covariate Differentials (Potential Contributing Factors)**:
   - **Employment Tenure (`employment_years`)**: Shorter employment duration among younger applicants represents an observed association with elevated default likelihood, serving as a potential contributing factor to predicted risk.
   - **Debt Burden (`credit_to_income`, `annuity_to_income`)**: Income-to-loan ratios differ across household and income categories as potential contributing factors to repayment capacity.
   - **Collateral / Asset Ownership (`FLAG_OWN_REALTY`, `OWN_CAR_AGE`)**: Senior applicants and married households present higher asset stability as an observed association, yielding model-attributed contributions to lower default predictions and higher approval rates.

3. **Absence of Direct Disparate Treatment**:
   - Sensitive attributes (`DAYS_BIRTH`, `CODE_GENDER`) are excluded from model training features.
   - Model predictions are driven strictly by verified financial and creditworthiness variables.

---

## 4. Governance Mitigations & Compliance Recommendations

To uphold Fair Lending principles and regulatory best practices without sacrificing risk management standards:

1. **Active Utilization of the `MANUAL_REVIEW` Tier ($0.10 < \text{PD} \le 0.20$)**:
   - Applicants near policy boundaries should receive secondary human underwriter review, allowing mitigating compensating factors (such as recent career advancement or verified income) to be considered.
2. **Adverse Action Reason Code Transparency**:
   - In compliance with ECOA Regulation B, all applicants rejected by the automated decision engine receive top model-attributed contributions (TreeSHAP reason codes) explaining the specific financial features associated with higher predicted risk. These attributions quantify model-attributed contributions and observed associations; they do not establish causality.
3. **Actionable Counterfactual Guidance**:
   - Applicants may utilize the Phase 6 counterfactual scenario visualizer to understand concrete financial adjustments (such as reducing requested loan amounts or extending loan terms) that could result in credit qualification.

---
*Report generated automatically by `FairnessAuditEngine` (Phase 8).*  
*Methodology complies with SR 11-7 Model Risk Management guidelines.*