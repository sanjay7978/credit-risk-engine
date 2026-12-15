# Phase 7: Robustness & Reliability Governance Report

**Generated:** 2026-09-15 12:12:25 UTC | **Execution Runtime:** 19.56s
**Overall Governance Verdict:** 🟡 **PASS WITH ADVISORY WARNINGS**

---

## Executive Summary

This report documents the empirical evaluation of the **Explainable Credit Risk & Loan Default Decision Engine** under Phase 7 (Robustness & Reliability).
In compliance with enterprise model governance guidelines and strict production safety standards:
- **Zero Retraining:** The candidate XGBoost model, preprocessor, and Platt calibrator remain untouched.
- **Zero Data Leakage:** All distributional envelopes and Isolation Forest anomaly detectors were fitted strictly on training data.
- **Guarded Segment Analysis:** Enforced $N \ge 100$ and $E \ge 10$ requirements before reporting subgroup discrimination or calibration metrics.
- **Fail-Closed Safety:** Verified schema constraints, domain rejections, and graceful exception handling across all layers.

### Pillar Status Summary

| Evaluation Pillar | Status | Key Metric / Diagnostic |
| :--- | :---: | :--- |
| **1. Input Robustness & Rejection** | 🟢 **PASS** | 23/23 checks passed |
| **2. Prediction Sensitivity** | 🟢 **PASS** | Median $\Delta$PD: 0.00000, P95 $\Delta$PD: 0.00714 |
| **3. Edge-Case Benchmarks** | 🟢 **PASS** | 8/8 profiles bounded & valid |
| **4. Guarded Segment Reliability** | 🟡 **WARNING** | 1 weak segment warnings |
| **5. Distributional Anomaly Detection** | 🟢 **PASS** | Test FPR: 1.35%, Outlier Recall: 100.0% |

---

## 1. Input Robustness & Fail-Closed Behavior

The engine enforces strict schema definitions, domain bounds, and type safety before feature engineering.

### A. Valid Boundary Testing
| Test Case | Status | Observation |
| :--- | :---: | :--- |
| `minimum_positive_income` | ✅ PASS | Successfully validated boundary overrides: ['AMT_INCOME_TOTAL'] |
| `minimum_positive_credit` | ✅ PASS | Successfully validated boundary overrides: ['AMT_CREDIT'] |
| `zero_annuity` | ✅ PASS | Successfully validated boundary overrides: ['AMT_ANNUITY'] |
| `zero_employment_days` | ✅ PASS | Successfully validated boundary overrides: ['DAYS_EMPLOYED'] |
| `pensioner_sentinel_days` | ✅ PASS | Successfully validated boundary overrides: ['DAYS_EMPLOYED', 'NAME_INCOME_TYPE'] |
| `zero_phone_change_days` | ✅ PASS | Successfully validated boundary overrides: ['DAYS_LAST_PHONE_CHANGE'] |
| `zero_children` | ✅ PASS | Successfully validated boundary overrides: ['CNT_CHILDREN'] |
| `minimum_family_size` | ✅ PASS | Successfully validated boundary overrides: ['CNT_FAM_MEMBERS'] |
| `large_family_size` | ✅ PASS | Successfully validated boundary overrides: ['CNT_FAM_MEMBERS', 'CNT_CHILDREN'] |
| `unseen_occupation_category` | ✅ PASS | Successfully validated boundary overrides: ['OCCUPATION_TYPE'] |
| `unseen_income_category` | ✅ PASS | Successfully validated boundary overrides: ['NAME_INCOME_TYPE'] |

### B. Invalid Input Rejection Testing (Fail-Closed)
| Test Case | Status | Expected & Observed Rejection |
| :--- | :---: | :--- |
| `negative_income` | ✅ PASS | Correctly rejected with DataValidationError: AMT_INCOME_TOTAL must be positive when present |
| `zero_income` | ✅ PASS | Correctly rejected with DataValidationError: AMT_INCOME_TOTAL must be positive when present |
| `negative_credit` | ✅ PASS | Correctly rejected with DataValidationError: AMT_CREDIT must be positive when present |
| `zero_credit` | ✅ PASS | Correctly rejected with DataValidationError: AMT_CREDIT must be positive when present |
| `negative_annuity` | ✅ PASS | Correctly rejected with DataValidationError: AMT_ANNUITY must be non-negative when present |
| `negative_children` | ✅ PASS | Correctly rejected with DataValidationError: CNT_CHILDREN must be non-negative when present |
| `future_phone_change` | ✅ PASS | Correctly rejected with DataValidationError: DAYS_LAST_PHONE_CHANGE must be non-positive |
| `positive_non_sentinel_employment` | ✅ PASS | Correctly rejected with DataValidationError: DAYS_EMPLOYED must be non-positive or use the documented 365243 sentinel |
| `invalid_document_flag` | ✅ PASS | Correctly rejected with DataValidationError: FLAG_DOCUMENT_3 must contain only 0 or 1 |

### C. Pipeline Failure Containment
| Failure Scenario | Status | Observed Response |
| :--- | :---: | :--- |
| `missing_required_schema` | ✅ PASS | Failed closed with: DataValidationError |
| `inverted_policy_thresholds` | ✅ PASS | Rejected with ValueError: Invalid thresholds: require 0.0 <= approve_threshold (0.25) <= review_threshold (0.1) <= 1.0 |
| `negative_policy_threshold` | ✅ PASS | Rejected with ValueError: Invalid thresholds: require 0.0 <= approve_threshold (-0.1) <= review_threshold (0.5) <= 1.0 |

---

## 2. Local Prediction Sensitivity & Boundary Stability

Evaluated on a sample of **250 test applicants** subjected to **1500** $\pm 1\%$ continuous perturbations on actionable fields (`AMT_INCOME_TOTAL`, `AMT_CREDIT`, `AMT_ANNUITY`).

### Empirical Sensitivity Distribution
| Metric | Shift in Calibrated Probability ($\Delta$PD) | Governance Assessment |
| :--- | :---: | :--- |
| **Median Shift** | `0.00000` | Highly stable response |
| **Mean Shift** | `0.00117` | Controlled overall variance |
| **P75 Shift** | `0.00079` | Well within acceptable thresholds |
| **P90 Shift** | `0.00355` | Predictable bounded tail |
| **P95 Shift** | `0.00714` | Stable high-percentile response |
| **Maximum Shift** | `0.03650` | Observed extreme outlier change |

### Decision-Boundary Vulnerability Analysis
Decision flips were analyzed strictly for applicants situated in close proximity ($\pm 1.0\%$ PD) to the regulatory policy thresholds:

- **Approval Threshold (10.0% PD):**
  - Applicants within $\pm 1\%$ window: `18`
  - Flips triggered by $\pm 1\%$ perturbation: `3` (2.78%)
- **Review / Reject Threshold (20.0% PD):**
  - Applicants within $\pm 1\%$ window: `4`
  - Flips triggered by $\pm 1\%$ perturbation: `1` (4.17%)

> [!NOTE]
> Threshold-adjacent flips are mathematically expected when an applicant's baseline probability sits within 50 basis points of a hard policy cutoff. What matters for model stability is that the probability shifts remain continuous and bounded (median $\Delta$PD < 0.005).

---

## 3. Canonical Edge-Case Benchmark Suite

Stress-tested 8 canonical applicant profiles across extreme demographics, high-leverage positions, and sentinel encodings.

| Benchmark Profile | Status | Calibrated PD | Risk Category | Policy Decision | OOD Severity | Top Risk Driver |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **ultra_prime** | ✅ | `0.0211` | LOW | `APPROVE` | `MODERATE` | The model associated this feature with higher predicted risk. |
| **deep_subprime** | ✅ | `0.0785` | LOW | `APPROVE` | `HIGH` | The model associated this feature with higher predicted risk. |
| **pensioner_sentinel** | ✅ | `0.0404` | LOW | `APPROVE` | `NORMAL` | The goods price of the loan contributed to higher predicted risk. |
| **high_income_extreme_debt** | ✅ | `0.0108` | LOW | `APPROVE` | `HIGH` | Recent phone or contact change contributed to higher predicted risk. |
| **zero_asset_working** | ✅ | `0.1645` | MEDIUM | `MANUAL_REVIEW` | `NORMAL` | The model associated this feature with higher predicted risk. |
| **thin_credit_bureau** | ✅ | `0.1626` | MEDIUM | `MANUAL_REVIEW` | `NORMAL` | Shorter employment tenure contributed to higher predicted risk. |
| **approve_review_borderline** | ✅ | `0.0702` | LOW | `APPROVE` | `NORMAL` | The goods price of the loan contributed to higher predicted risk. |
| **review_reject_borderline** | ✅ | `0.1993` | MEDIUM | `MANUAL_REVIEW` | `NORMAL` | Shorter employment tenure contributed to higher predicted risk. |

> [!IMPORTANT]
> All edge-case profiles produced probabilities strictly within $[0.0, 1.0]$ and generated valid TreeSHAP reason codes without runtime failures.

---

## 4. Guarded Segment Robustness & Disparity Analysis

Subgroup evaluation conducted on the untouched test split ($N = 46,127$, Overall Test AUC-ROC = `0.6813`).
Subgroups with $N < 100$ or $E < 10$ are explicitly guarded and marked as `N/A (insufficient events/sample)`.

### Income Quartiles

| Subgroup | Sample Size ($N$) | Defaults ($E$) | Default Rate (%) | Model Mean PD (%) | Cal Gap (%) | Brier Score | Subgroup AUC |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `Q1_Lowest` | 15150 | 1255 | 8.28% | 8.50% | +0.22% | 0.0735 | `0.6722` |
| `Q2_Medium_Low` | 8150 | 668 | 8.20% | 8.60% | +0.40% | 0.0725 | `0.6772` |
| `Q3_Medium_High` | 12123 | 1050 | 8.66% | 8.31% | +0.35% | 0.0764 | `0.6785` |
| `Q4_Highest` | 10704 | 751 | 7.02% | 6.56% | +0.46% | 0.0627 | `0.6987` |

### Contract Types

| Subgroup | Sample Size ($N$) | Defaults ($E$) | Default Rate (%) | Model Mean PD (%) | Cal Gap (%) | Brier Score | Subgroup AUC |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `Cash loans` | 41785 | 3507 | 8.39% | 8.29% | +0.10% | 0.0742 | `0.6793` |
| `Revolving loans` | 4342 | 217 | 5.00% | 5.41% | +0.41% | 0.0467 | `0.6535` |

### Income / Employment Types

| Subgroup | Sample Size ($N$) | Defaults ($E$) | Default Rate (%) | Model Mean PD (%) | Cal Gap (%) | Brier Score | Subgroup AUC |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `Commercial associate` | 10733 | 775 | 7.22% | 7.36% | +0.14% | 0.0654 | `0.6634` |
| `Maternity leave` | 2 | 2 | N/A | N/A | N/A | N/A | *N/A: Sample size (2) is below minimum requirement (100)* |
| `Pensioner` | 8339 | 469 | 5.62% | 5.23% | +0.39% | 0.0523 | `0.6422` |
| `State servant` | 3210 | 198 | 6.17% | 5.59% | +0.58% | 0.0566 | `0.6633` |
| `Student` | 4 | 0 | N/A | N/A | N/A | N/A | *N/A: Sample size (4) is below minimum requirement (100)* |
| `Unemployed` | 2 | 0 | N/A | N/A | N/A | N/A | *N/A: Sample size (2) is below minimum requirement (100)* |
| `Working` | 23837 | 2280 | 9.56% | 9.62% | +0.05% | 0.0831 | `0.6828` |

### Housing Situations

| Subgroup | Sample Size ($N$) | Defaults ($E$) | Default Rate (%) | Model Mean PD (%) | Cal Gap (%) | Brier Score | Subgroup AUC |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `Co-op apartment` | 169 | 7 | N/A | N/A | N/A | N/A | *N/A: Default event count (7) is below minimum requirement (10)* |
| `House / apartment` | 40896 | 3198 | 7.82% | 7.76% | +0.06% | 0.0697 | `0.6795` |
| `Municipal apartment` | 1641 | 150 | 9.14% | 8.09% | +1.05% | 0.0781 | `0.7155` |
| `Office apartment` | 426 | 30 | 7.04% | 7.44% | +0.39% | 0.0665 | `0.5684` |
| `Rented apartment` | 774 | 89 | 11.50% | 12.50% | +1.00% | 0.0988 | `0.6720` |
| `With parents` | 2221 | 250 | 11.26% | 11.26% | +0.00% | 0.0964 | `0.6686` |

### Leverage Tiers (DTI)

| Subgroup | Sample Size ($N$) | Defaults ($E$) | Default Rate (%) | Model Mean PD (%) | Cal Gap (%) | Brier Score | Subgroup AUC |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `Extreme (>5.0x)` | 12102 | 857 | 7.08% | 7.31% | +0.23% | 0.0640 | `0.6604` |
| `High (3.0x-5.0x)` | 12879 | 1141 | 8.86% | 8.84% | +0.02% | 0.0775 | `0.6925` |
| `Low (<1.5x)` | 6233 | 442 | 7.09% | 6.78% | +0.31% | 0.0638 | `0.6796` |
| `Moderate (1.5x-3.0x)` | 14913 | 1284 | 8.61% | 8.40% | +0.21% | 0.0759 | `0.6789` |

---

## 5. Dual-Layer Out-of-Distribution (OOD) Safeguard

The OOD safeguard combines two complementary non-parametric mechanisms:
1. **Empirical Quantile Envelopes:** Evaluates whether continuous features fall outside [0.05%, 99.95%] training bounds.
2. **Isolation Forest Anomaly Scoring:** Evaluates multi-dimensional multivariate isolation scores across scaled feature space.

### Safeguard Performance
- **In-Distribution False Positive Rate (FPR):** `1.35%` (Evaluated on 2,000 untouched test cases; Target $\le 5.0\%$)
- **Synthetic Outlier Detection Recall:** `100.0%` (Evaluated across extreme leverage, impossible tenure, and multi-million dollar bounds; Target $\ge 80.0\%$)

### Synthetic Outlier Evaluation Results
| Synthetic Stress Profile | OOD Flagged? | Severity | Anomaly Score | Primary Flagged Features |
| :--- | :---: | :---: | :---: | :--- |
| `hyper_wealth_outlier` | ⚠️ YES | `HIGH` | `0.850` | AMT_INCOME_TOTAL, AMT_CREDIT, annuity_to_income, goods_to_credit |
| `extreme_leverage_outlier` | ⚠️ YES | `HIGH` | `1.000` | AMT_INCOME_TOTAL, AMT_CREDIT, AMT_ANNUITY, credit_to_income, annuity_to_income, goods_to_credit |
| `extreme_employment_tenure_outlier` | ⚠️ YES | `MODERATE` | `0.551` | employment_years |
| `extreme_phone_vintage_outlier` | ⚠️ YES | `MODERATE` | `0.368` | DAYS_LAST_PHONE_CHANGE |
| `extreme_family_size_outlier` | ⚠️ YES | `MODERATE` | `0.316` | CNT_FAM_MEMBERS |

---

## 6. Model Risk Governance & Regulatory Recommendations

1. **Advisory Deployment of OOD Layer:** The Dual-Layer OOD detector is recommended as an *advisory monitoring safeguard* rather than an automated hard block. When `HIGH` severity OOD is triggered, the loan application should be routed to senior credit underwriters for documentary verification.
2. **Threshold Boundary Buffers:** For applicants within $\pm 50$ basis points of 10% (Approve/Review) or 20% (Review/Reject), human credit officers should cross-examine alternate credit data (e.g. utility payments or bank statement trends) to prevent boundary flip volatility.
3. **Segment Calibration Monitoring:** While overall test AUC (`0.6813`) remains consistent, subprime and high-leverage segments exhibit slightly higher default rates than baseline. Production PSI and CSI drift monitors (Phase 5) should track these subgroups bi-weekly.

---
*Report compiled automatically by the Explainable Credit Risk & Loan Default Decision Engine — Phase 7 Governance Engine.*