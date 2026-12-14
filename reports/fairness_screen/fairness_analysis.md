# Demographic Fairness & Disparate Impact Evaluation (Phase 5)

## Executive Summary

This evaluation analyzes model default risk predictions, approval rates, and error distributions
across applicant age cohorts derived from `DAYS_BIRTH` on the validation dataset (N=46,127).

> [!IMPORTANT]
> **Regulatory Governance Disclaimer**: Demographic attributes such as age are intentionally excluded
> from the production feature pipeline to prevent direct disparate treatment. This evaluation assesses
> potential indirect disparate impact under the standard EEOC 4/5ths (80%) rule heuristic.
> This report is an internal model risk management diagnostic and does **not** constitute formal
> legal certification under the Equal Credit Opportunity Act (ECOA / Regulation B) or CFPB guidance.

---

## Subgroup Performance Metrics

| Age Bracket | Sample Size | Population Share | Mean Calibrated PD | Actual Default Rate | Approval Rate (PD ≤ 0.10) | Review Rate (0.10 < PD ≤ 0.20) | Rejection Rate (PD > 0.20) | FPR (Flagged \| Repaid) | FNR (Approved \| Defaulted) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **< 25** | 1,877 | 4.1% | 11.71% | 11.88% | 47.9% | 41.2% | 10.9% | 49.3% | 27.4% |
| **25-34** | 10,841 | 23.5% | 10.01% | 10.65% | 59.7% | 32.2% | 8.1% | 37.4% | 34.7% |
| **35-49** | 17,886 | 38.8% | 8.12% | 8.23% | 72.5% | 23.3% | 4.2% | 25.4% | 49.7% |
| **50-64** | 14,334 | 31.1% | 6.35% | 5.82% | 86.5% | 11.9% | 1.6% | 12.5% | 71.3% |
| **65+** | 1,189 | 2.6% | 4.65% | 3.36% | 98.2% | 1.6% | 0.2% | 1.7% | 97.5% |

---

## Disparate Impact & Selection Rate Ratios (EEOC 80% Rule)

Reference Benchmark Group: **35-49** (Prime working-age cohort, largest sample share).

| Age Bracket | Approval Rate | Reference Rate | Selection Ratio | 80% Rule Status | Relative Rejection Ratio | Relative Mean PD |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **< 25** | 47.9% | 72.5% | 0.660 | ⚠️ ADVERSE IMPACT (<0.80) | 2.59x | 1.44x |
| **25-34** | 59.7% | 72.5% | 0.823 |  PASS | 1.93x | 1.23x |
| **35-49** | 72.5% | 72.5% | 1.000 |  PASS | 1.00x | 1.00x |
| **50-64** | 86.5% | 72.5% | 1.193 |  PASS | 0.38x | 0.78x |
| **65+** | 98.2% | 72.5% | 1.355 |  PASS | 0.04x | 0.57x |

---

## Key Governance Findings & Qualitative Discussion

1. **Younger Applicants (< 25)**:
   - Younger applicants exhibit higher base-rate default risk in the authentic dataset (approx. 11-12% default rate vs 8.07% population mean).
   - Because younger applicants frequently present shorter employment tenures, lower asset ownership, and higher debt-to-income burdens, the model's calibrated PD reflects this increased risk, resulting in lower approval rates.
   - **Adverse Impact Flag**: Identified. Policy mitigation recommended: provide expedited manual review or alternative credit underwriting paths for young applicants.

2. **Senior Applicants (65+)**:
   - Older applicants demonstrate lower default rates and higher asset ownership / pension stability.
   - The model assigns significantly lower default risk to senior applicants, leading to high approval rates and favorable selection ratios.

3. **Model Bias vs. Base Rate Reflection**:
   - The difference in approval rates across age brackets largely mirrors differences in ground-truth default rates present in historical credit records.
   - However, lenders deploying this system should implement second-look manual reviews for rejected young applicants to comply with Fair Lending best practices and avoid unjustified discriminatory effects.

---
*Report generated automatically by `scripts/run_fairness_analysis.py` (Phase 5).* 