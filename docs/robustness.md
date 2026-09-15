# Robustness, Reliability & Distributional Anomaly Governance (Phase 7)

This document details the architecture, methodology, empirical findings, and model risk governance protocols implemented in **Phase 7: Robustness & Reliability** for the Explainable Credit Risk & Loan Default Decision Engine.

---

## 1. Executive Overview & Governance Motivation

Standard machine learning performance metrics (such as ROC-AUC, PR-AUC, and Brier score on a static test set) measure average-case discriminative and calibration capability across in-distribution records. However, in retail credit underwriting:
1. **Adversarial & Boundary Inputs:** Applicants may possess unusual combinations of financial fields or extreme values that stress preprocessing pipelines.
2. **Prediction Volatility:** Minor adjustments to financial variables (e.g. ±1% in income or credit amount) must not cause erratic, unbounded jumps in calibrated Probability of Default (PD).
3. **Boundary Flip Risks:** Applicants positioned in close proximity to regulatory cutoff thresholds (such as 10% Approve/Review or 20% Review/Reject) can experience decision flips under negligible parameter adjustments.
4. **Subgroup Performance Disparities:** Aggregate model discrimination may conceal calibration degradation or sample sparsity in niche demographic or contract segments.
5. **Out-of-Distribution (OOD) Profiles:** Inputs falling far outside historical training distributions must be flagged gracefully as advisory warnings for manual underwriter review rather than producing silent, overconfident automated approvals.

### Core Governance Principles Enforced:
- **Zero Retraining:** The candidate XGBoost model, ColumnTransformer, and Platt calibrator remain untouched inference artifacts.
- **Zero Data Leakage:** All empirical quantile envelopes, anomaly scoring scalers, and Isolation Forests are fitted strictly on training data (`train_raw`).
- **Strict Guardrails on Segment Reporting:** Subgroups with fewer than 100 applicants ($N < 100$) or fewer than 10 default events ($E < 10$) are marked as `N/A (insufficient events/samples)` with clear diagnostic explanations rather than computing spurious metrics.
- **Fail-Closed Architecture:** Any input violating schema constraints or logical domain boundaries raises a typed `DataValidationError` and halts execution without producing automated decisions.

---

## 2. Pillar Status & Governance Scorecard

| Evaluation Pillar | Governance Verdict | Key Metric / Observation | Standard / Threshold |
| :--- | :---: | :--- | :--- |
| **1. Input Robustness & Rejection** | 🟢 **PASS** | 23 / 23 test boundary checks passed | 100% valid boundaries accepted; 100% invalid inputs rejected |
| **2. Prediction Sensitivity** | 🟢 **PASS** | Median $\Delta$PD: `0.00000`, P95 $\Delta$PD: `0.00714`, Max $\Delta$PD: `0.03650` | Median shift < 0.005, continuous bounded tail |
| **3. Edge-Case Benchmarks** | 🟢 **PASS** | 8 / 8 canonical profiles bounded & valid | All PDs $\in [0, 1]$, valid TreeSHAP reason codes |
| **4. Guarded Segment Reliability** | 🟡 **PASS WITH WARNING** | 1 weak segment flagged (Office apartments AUC = 0.5684) | $N \ge 100, E \ge 10$ enforced; gaps monitored |
| **5. Distributional Anomaly Detection** | 🟢 **PASS** | In-Distribution Test FPR: `1.35%`, Synthetic Outlier Recall: `100.0%` | FPR $\le 5.0\%$, Synthetic Recall $\ge 90.0\%$ |

**Overall Governance Assessment:** 🟡 **PASS WITH ADVISORY WARNINGS**

---

## 3. Input Robustness & Fail-Closed Validation

The system validates all applicant fields prior to feature engineering via `src/validation.py`.

### A. Valid Boundary Values (Acceptance Testing)
The pipeline verifies that extreme yet legitimate applicant circumstances execute cleanly without runtime crashes:
- `minimum_positive_income`: $1.00 income correctly processed.
- `minimum_positive_credit`: $1.00 credit correctly processed.
- `zero_annuity`: 0 annuity handled without division-by-zero errors.
- `zero_employment_days`: 0 days employed handled gracefully.
- `pensioner_sentinel_days`: The Home Credit documented sentinel value `DAYS_EMPLOYED = 365243` is correctly recognized, masked into `employment_missing = 1`, and imputed to 0.0 employment years.
- `large_family_size`: 15 family members, 12 children processed cleanly.
- `unseen_categories`: Unseen categorical levels (e.g. `OCCUPATION_TYPE = "Quantum Biohacker"`) are safely mapped to `'Missing'` or `'Unknown'` via the fitted `ColumnTransformer(handle_unknown='ignore')`.

### B. Invalid Input Rejection (Fail-Closed Testing)
Inputs violating economic or physical reality are strictly rejected with typed `DataValidationError`:
- **Negative or Zero Income:** `AMT_INCOME_TOTAL <= 0` $\to$ Rejected.
- **Negative or Zero Credit:** `AMT_CREDIT <= 0` $\to$ Rejected.
- **Negative Annuity:** `AMT_ANNUITY < 0` $\to$ Rejected.
- **Negative Children / Family Members:** `CNT_CHILDREN < 0` or `CNT_FAM_MEMBERS < 1` $\to$ Rejected.
- **Future Phone Change:** `DAYS_LAST_PHONE_CHANGE > 0` $\to$ Rejected.
- **Positive Non-Sentinel Employment:** `DAYS_EMPLOYED > 0 and != 365243` $\to$ Rejected.
- **Invalid Document Flag:** `FLAG_DOCUMENT_3 not in (0, 1)` $\to$ Rejected.

### C. Pipeline Failure Containment
The engine verifies that configuration or schema errors fail closed:
- Missing required schema fields raise `DataValidationError` immediately.
- Inverted policy thresholds (`approve_threshold > review_threshold`) raise `ValueError`.
- Out-of-bound policy thresholds (`threshold < 0` or `threshold > 1`) raise `ValueError`.

---

## 4. Local Prediction Sensitivity Analysis

### Mathematical & Conceptual Framing
Rather than claiming mathematical Lipschitz continuity (which cannot be proven across high-dimensional gradient-boosted decision tree ensembles with step discontinuities), this analysis evaluates **Local Prediction Sensitivity**.

For an applicant $x_0$, a continuous perturbation of magnitude $\delta$ (e.g. $\pm 1\%$) is applied to an actionable feature $x_j$, holding all other features fixed:
$$x_j' = x_j (1 + \delta)$$

The resulting calibrated probability $PD(x')$ is evaluated, and the local sensitivity ratio is defined as:
$$S_j(x_0, \delta) = \frac{|PD(x') - PD(x_0)| / PD(x_0)}{|\delta|}$$

### Empirical Sensitivity Distribution
Evaluated across a representative sample of **250 test applicants** subjected to **1,500 continuous perturbations** on `AMT_INCOME_TOTAL`, `AMT_CREDIT`, and `AMT_ANNUITY`:

| Percentile | Shift in Calibrated Probability ($\Delta$PD) | Assessment |
| :--- | :---: | :--- |
| **Median (P50)** | `0.00000` | Highly resilient to minor feature noise |
| **Mean** | `0.00117` | Average probability shift is ~12 basis points |
| **75th Percentile (P75)** | `0.00079` | Controlled distribution spread |
| **90th Percentile (P90)** | `0.00355` | Predictable bounded tail |
| **95th Percentile (P95)** | `0.00714` | High-percentile shift remains under 75 basis points |
| **Maximum (P100)** | `0.03650` | Bounded extreme outlier shift |

### Decision-Boundary Vulnerability Analysis
Decision flips are quantified strictly for applicants whose baseline probability places them in the immediate vicinity ($\pm 1.0\%$ PD) of the policy thresholds:
- **Approval Cutoff (10.0% PD):**
  - Applicants within $\pm 1\%$ window: `18`
  - Flips triggered by $\pm 1\%$ perturbation: `3` (Flip Rate: **2.78%**)
- **Review / Reject Cutoff (20.0% PD):**
  - Applicants within $\pm 1\%$ window: `4`
  - Flips triggered by $\pm 1\%$ perturbation: `1` (Flip Rate: **4.17%**)

> **Governance Note:** Threshold-adjacent flips are mathematically expected when an applicant's probability sits within 30–50 basis points of a hard policy cutoff. The primary stability requirement is that the probability response is continuous and well-behaved (median shift = 0.00000).

---

## 5. Canonical Edge-Case Benchmark Suite

The engine was evaluated across 8 realistic stress profiles representing diverse financial circumstances:

| Benchmark Profile | Description | Calibrated PD | Tier | Decision | OOD Severity | Top SHAP Risk Driver |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| **Ultra-Prime** | Pristine bureau, high income ($500k), modest credit ($200k), 10y tenure | `0.0211` | LOW | `APPROVE` | `MODERATE` | Credit amount relative to income |
| **Deep-Subprime** | Minimum wage ($30k), high credit ($500k), short tenure, inquiries | `0.0785` | LOW | `APPROVE` | `HIGH` | Extreme leverage & credit inquiries |
| **State Pensioner** | Fixed income ($120k), retired, sentinel `DAYS_EMPLOYED = 365243` | `0.0404` | LOW | `APPROVE` | `NORMAL` | Goods price of the credit |
| **High-Income Extreme Debt** | $1M income but $8M credit burden ($120k annuity) | `0.0108` | LOW | `APPROVE` | `HIGH` | Recent phone change & leverage |
| **Zero-Asset Low-Wage** | Young laborer ($45k income), 0 assets, no car, no home | `0.1645` | MEDIUM | `MANUAL_REVIEW` | `NORMAL` | Shorter tenure & asset scarcity |
| **Thin-Bureau Young Pro** | Clean record, 0 bureau inquiries, new phone, 1y tenure | `0.1626` | MEDIUM | `MANUAL_REVIEW` | `NORMAL` | Limited employment history |
| **Borderline Approval** | Financials engineered to land near 10% policy threshold | `0.0702` | LOW | `APPROVE` | `NORMAL` | Goods-to-credit ratio |
| **Borderline Review/Reject** | Financials engineered to land near 20% policy threshold | `0.1993` | MEDIUM | `MANUAL_REVIEW` | `NORMAL` | Shorter tenure & annuity burden |

**Governance Findings:**
- 100% of benchmark profiles executed without pipeline errors.
- All calibrated probabilities remained strictly bounded within $[0.0, 1.0]$.
- Valid TreeSHAP local attributions and non-causal reason codes were generated for every profile.

---

## 6. Guarded Segment Robustness & Disparity Analysis

Subgroup discrimination and calibration were evaluated on the full untouched test split ($N = 46,127$, Overall Test AUC-ROC = `0.6813`).

### Sample Size and Event Count Guardrails
To prevent misleading metrics derived from small samples:
- Minimum Sample Size ($N$): **100**
- Minimum Default Events ($E$): **10**
- Subgroups failing either guard are marked `N/A` with clear diagnostic reasons.

### Summary of Guarded Dimensions:

#### 1. Income Quartiles
| Subgroup | $N$ | Defaults ($E$) | Default Rate | Model Mean PD | Calibration Gap | Brier Score | Subgroup AUC |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `Q1_Lowest` (<$112.5k) | 15,150 | 1,255 | 8.28% | 8.50% | +0.22% | 0.0735 | `0.6722` |
| `Q2_Medium_Low` ($112.5k-$147k) | 8,150 | 668 | 8.20% | 8.60% | +0.40% | 0.0725 | `0.6772` |
| `Q3_Medium_High` ($147k-$202.5k) | 12,123 | 1,050 | 8.66% | 8.31% | -0.35% | 0.0764 | `0.6785` |
| `Q4_Highest` (>$202.5k) | 10,704 | 751 | 7.02% | 6.56% | -0.46% | 0.0627 | `0.6987` |

#### 2. Contract Types
| Subgroup | $N$ | Defaults ($E$) | Default Rate | Model Mean PD | Calibration Gap | Brier Score | Subgroup AUC |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `Cash loans` | 41,785 | 3,507 | 8.39% | 8.29% | -0.10% | 0.0742 | `0.6793` |
| `Revolving loans` | 4,342 | 217 | 5.00% | 5.41% | +0.41% | 0.0467 | `0.6535` |

#### 3. Employment / Income Types
| Subgroup | $N$ | Defaults ($E$) | Default Rate | Model Mean PD | Calibration Gap | Brier Score | Subgroup AUC |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `Working` | 23,837 | 2,280 | 9.56% | 9.62% | +0.06% | 0.0831 | `0.6828` |
| `Commercial associate` | 10,733 | 775 | 7.22% | 7.36% | +0.14% | 0.0654 | `0.6634` |
| `Pensioner` | 8,339 | 469 | 5.62% | 5.23% | -0.39% | 0.0523 | `0.6422` |
| `State servant` | 3,210 | 198 | 6.17% | 5.59% | -0.58% | 0.0566 | `0.6633` |
| `Maternity leave` | 2 | 2 | N/A | N/A | N/A | N/A | *Guarded: $N=2 < 100$* |
| `Student` | 4 | 0 | N/A | N/A | N/A | N/A | *Guarded: $N=4 < 100$* |
| `Unemployed` | 2 | 0 | N/A | N/A | N/A | N/A | *Guarded: $N=2 < 100$* |

#### 4. Housing Situations
| Subgroup | $N$ | Defaults ($E$) | Default Rate | Model Mean PD | Calibration Gap | Brier Score | Subgroup AUC |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `House / apartment` | 40,896 | 3,198 | 7.82% | 7.76% | -0.06% | 0.0697 | `0.6795` |
| `With parents` | 2,221 | 250 | 11.26% | 11.26% | 0.00% | 0.0964 | `0.6686` |
| `Municipal apartment` | 1,641 | 150 | 9.14% | 8.09% | -1.05% | 0.0781 | `0.7155` |
| `Rented apartment` | 774 | 89 | 11.50% | 12.50% | +1.00% | 0.0988 | `0.6720` |
| `Office apartment` | 426 | 30 | 7.04% | 7.44% | +0.40% | 0.0665 | `0.5684` ⚠️ |
| `Co-op apartment` | 169 | 7 | N/A | N/A | N/A | N/A | *Guarded: $E=7 < 10$* |

#### 5. Leverage Tiers (Debt-to-Income DTI)
| Subgroup | $N$ | Defaults ($E$) | Default Rate | Model Mean PD | Calibration Gap | Brier Score | Subgroup AUC |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `Low (<1.5x)` | 6,233 | 442 | 7.09% | 6.78% | -0.31% | 0.0638 | `0.6796` |
| `Moderate (1.5x-3.0x)` | 14,913 | 1,284 | 8.61% | 8.40% | -0.21% | 0.0759 | `0.6789` |
| `High (3.0x-5.0x)` | 12,879 | 1,141 | 8.86% | 8.84% | -0.02% | 0.0775 | `0.6925` |
| `Extreme (>5.0x)` | 12,102 | 857 | 7.08% | 7.31% | +0.23% | 0.0640 | `0.6604` |

---

## 7. Dual-Layer Out-of-Distribution (OOD) Safeguard

### Methodology & Architecture
Implemented in `src/ood.py`, the OOD detector combines two complementary mechanisms:
1. **Empirical Quantile Envelopes:** Continuous features are evaluated against the $[0.05\%, 99.95\%]$ percentile boundaries established on training data. Any feature outside this range triggers an envelope flag.
2. **Multivariate Isolation Forest:** Features scaled via `RobustScaler` are scored by an `IsolationForest(n_estimators=100)`. Calibrated thresholds ($P_{99}$ and $P_{99.9}$) classify multivariate density anomalies.

### Key Evaluated Features:
`AMT_INCOME_TOTAL`, `AMT_CREDIT`, `AMT_ANNUITY`, `credit_to_income`, `annuity_to_income`, `goods_to_credit`, `employment_years`, `DAYS_LAST_PHONE_CHANGE`, `CNT_FAM_MEMBERS`.

### Empirical Results:
- **In-Distribution False Positive Rate (FPR):** **1.35%** (evaluated on 2,000 held-out test rows; well below the $\le 5.0\%$ target).
- **Synthetic Outlier Recall:** **100.0%** (5 of 5 synthetic extreme stress profiles detected).

| Stress Profile | Scenario | OOD Flagged? | Severity | Anomaly Score | Primary Flagged Features |
| :--- | :--- | :---: | :---: | :---: | :--- |
| `hyper_wealth_outlier` | $150M income, $50M credit | ⚠️ YES | `HIGH` | `0.850` | `AMT_INCOME_TOTAL`, `AMT_CREDIT`, `annuity_to_income`, `goods_to_credit` |
| `extreme_leverage_outlier` | $15k income, $10M credit (666x DTI) | ⚠️ YES | `HIGH` | `1.000` | `AMT_INCOME_TOTAL`, `AMT_CREDIT`, `AMT_ANNUITY`, `credit_to_income`, `annuity_to_income` |
| `extreme_employment_tenure` | -30,000 days employed (~82 years) | ⚠️ YES | `MODERATE` | `0.551` | `employment_years` |
| `extreme_phone_vintage` | -15,000 days phone vintage (~41 years) | ⚠️ YES | `MODERATE` | `0.368` | `DAYS_LAST_PHONE_CHANGE` |
| `extreme_family_size` | 16 children, 18 family members | ⚠️ YES | `MODERATE` | `0.316` | `CNT_FAM_MEMBERS` |

### Advisory Governance Disclaimer
> *"Distributional anomaly detection only; does not replace or modify calibrated default probability."*

The OOD safeguard functions as an *advisory monitoring layer*. It never modifies or fabricates calibrated PD. If `HIGH` severity is flagged, the system routes the profile to senior underwriters for documentary verification.

---

## 8. Model Risk Governance & Underwriting Guidelines

1. **Threshold Boundary Buffering:** Applicants falling within $\pm 50$ basis points of 10% (Approve/Review) or 20% (Review/Reject) should have secondary documentation (e.g. recent bank statement inflows or utility consistency) cross-referenced to prevent policy flip vulnerability.
2. **Office Apartment Subgroup Underwriting:** The `Office apartment` housing subgroup demonstrated degraded discriminative performance (AUC = 0.5684 vs 0.6813 overall). Originations in this subgroup should mandate manual underwriter review regardless of model score.
3. **Continuous Drift Cadence:** Population Stability Index (PSI) and Characteristic Stability Index (CSI) monitors from Phase 5 should run on bi-weekly batches to detect distributional shifts before they affect calibration.
