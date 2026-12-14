# Probability Calibration & Test-Set Evaluation

## 1. Why Calibration Is Needed

The candidate XGBoost model selected in Phase 1 demonstrated superior discrimination over the logistic regression baseline on validation ROC-AUC and PR-AUC. However, high ranking quality does **not** guarantee that raw probability outputs are numerically reliable. Due to class imbalance adjustments (`scale_pos_weight = 11.39`) and tree-based objective functions, raw predicted scores tend to be pushed away from true empirical default frequencies. For instance, an applicant assigned a raw score of 0.60 does not face a 60% real-world chance of defaulting.

**Calibration** aligns predicted probabilities with observed cohort default frequencies. This produces an interpretable **Probability of Default (PD)** suitable for financial decisioning, provision calculation, risk tiering, and loss modeling.

---

## 2. Core Concepts: Discrimination vs. Calibration vs. Decision Thresholds

It is crucial to understand the distinct roles of these three layers:

```text
+-------------------------------------------------------------------------------+
| 1. Model Discrimination (ROC-AUC, PR-AUC, KS)                                 |
|    - Measures how well the model separates defaulters from non-defaulters.   |
|    - Rank-ordering capability only; indifferent to scale or reliability.      |
+-------------------------------------------------------------------------------+
                                      |
                                      v
+-------------------------------------------------------------------------------+
| 2. Probability Calibration (Brier Score, Calibration Curves)                  |
|    - Adjusts raw ranking scores into true empirical default probabilities.    |
|    - Preserves ROC-AUC (monotonic transform), but minimizes Brier loss.       |
+-------------------------------------------------------------------------------+
                                      |
                                      v
+-------------------------------------------------------------------------------+
| 3. Decision Thresholds (Business Policy Rules)                                |
|    - Translates calibrated PD into operational actions (APPROVE/REVIEW/REJECT)|
|    - Driven by risk appetite, cost constraints, and business capacity.        |
+-------------------------------------------------------------------------------+
```

- **Discrimination:** Answers *"Can the model rank applicant A as higher risk than applicant B?"* (Evaluated by ROC-AUC and PR-AUC).
- **Calibration:** Answers *"When the model predicts 8% default risk, do 8 out of 100 such borrowers actually default?"* (Evaluated by Brier score and reliability curves).
- **Decision Thresholds:** Answers *"Given a calibrated PD of 14%, should the lender approve, manually review, or decline?"* (Evaluated by precision, recall, and cost tradeoffs).

---

## 3. Calibration Methodology

Phase 2A implemented **Sigmoid/Platt Scaling**:
$$\text{PD}_{\text{calibrated}} = \frac{1}{1 + \exp(- (w \cdot \text{logit}(p_{\text{raw}}) + b))}$$

- **Base Model Artifact:** `models/candidate/xgboost_model.joblib`
- **Base Preprocessor:** `models/candidate/xgboost_preprocessor.joblib`
- **Calibration Fit Split:** **Validation Split ONLY** (46,127 applicants).
- **Test Set Status:** Strictly held out; **never** used to fit, tune, or optimize the calibrator.

---

## 4. Phase 2A: Validation-Set Calibration Results

In Phase 2A, the calibrator was fit on the validation split:

| Metric | Raw XGBoost (Validation) | Calibrated XGBoost (Validation) | Delta / Change |
|---|---:|---:|---|
| **Brier Score** (lower is better) | 0.218817 | **0.071068** | -67.5% improvement |
| **ROC-AUC** | 0.692720 | **0.692720** | Unchanged (ranking preserved) |
| **PR-AUC** | 0.174009 | **0.174009** | Unchanged (ranking preserved) |

*Artifacts:*
- `reports/calibration_shap/calibration_results.json`
- `reports/calibration_shap/xgboost_validation_calibration_curve.png`

> [!NOTE]
> **Methodological Caveat:**  
> The validation Brier score reported in Phase 2A is inherently optimistic because the calibrator parameters ($w, b$) were fitted on that same validation dataset.

---

## 5. Phase 4: Final Untouched Test-Set Calibration Evaluation

To obtain an unbiased evaluation of calibration generalization, the existing frozen Platt calibrator was evaluated on the **completely untouched held-out test split** (46,127 applicants, 3,724 defaults, 8.073% default rate).

### Execution
```bash
PYTHONPATH=. python -m scripts.evaluate_test_calibration
```

### Empirical Test Set Results

| Metric | Raw XGBoost (Test) | Calibrated XGBoost (Test) | Generalization Finding |
|---|---:|---:|---|
| **Brier Score** ↓ | 0.218627 | **0.071610** | **-67.2% improvement on unseen data** |
| **ROC-AUC** ↑ | 0.681347 | **0.681347** | Strictly preserved |
| **PR-AUC** ↑ | 0.160749 | **0.160749** | Strictly preserved |

*Artifacts:*
- `reports/validation/test_calibration_results.json`
- `reports/validation/test_calibration_curve.png`

### Interpretation & Findings
1. **True Generalization:** On the untouched test set, the calibrated Brier score is `0.071610`, closely tracking the validation score (`0.071068`). This confirms that Platt scaling generalizes exceptionally well without overfitting to the calibration split.
2. **Preservation of Discrimination:** ROC-AUC (`0.6813`) and PR-AUC (`0.1607`) are identical before and after calibration because sigmoid transformation is strictly monotonic.
3. **Reliability Alignment:** The calibration curve plot (`reports/validation/test_calibration_curve.png`) demonstrates that quantile-binned mean predicted probabilities closely trace the ideal 45-degree diagonal across the entire range of applicant default scores.

---

## 6. Limitations & Governance Disclaimers

1. **Evaluation Methodology Context:** The test-set evaluation confirms probability reliability on static held-out data drawn from the same time period and distribution as training data.
2. **Non-Causality:** A well-calibrated PD reflects statistical risk correlation at origination. It does not establish causal mechanisms or guarantee immunity against macroeconomic shifts.
3. **Public Dataset Proxy:** Data originates from the Home Credit Default Risk dataset and serves as an illustrative portfolio demonstration, not a production banking implementation.
