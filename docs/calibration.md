# Probability Calibration

## Why Calibration Is Needed

The Phase 1 XGBoost model was selected because it ranked applicants better than the logistic regression baseline on validation ROC-AUC and PR-AUC. Ranking quality does not guarantee that a predicted probability is numerically reliable. For example, among applicants scored near 0.20, the observed default rate may be materially lower or higher than 20%.

Calibration adjusts predicted probabilities so they better match observed event frequencies. This makes the model output more useful as a probability of default (PD) input for later decisioning, pricing, expected-loss analysis, or review workflows.

## Method

Phase 2A uses sigmoid/Platt scaling.

The calibrator is a one-dimensional logistic regression fit on the existing validation split. Its input is the raw XGBoost predicted probability transformed to log-odds. The test split is not used to fit calibration and is not used for tuning.

To avoid fitting the calibrator on data already used by the base model, the calibration artifact wraps the Phase 1 train-only XGBoost candidate:

- Base model: `models/candidate/xgboost_model.joblib`
- Base preprocessor: `models/candidate/xgboost_preprocessor.joblib`
- Calibration fit split: validation
- Method: sigmoid/Platt scaling

## Raw vs Calibrated Results

Run:

```bash
.venv/bin/python -m src.calibration
```

The actual results are saved to:

- `reports/phase2a/calibration_results.json`
- `reports/phase2a/xgboost_validation_calibration_curve.png`

Validation results from the Phase 2A run:

| Probability | Brier score | ROC-AUC | PR-AUC |
| --- | ---: | ---: | ---: |
| Raw XGBoost | 0.218817 | 0.692720 | 0.174009 |
| Calibrated XGBoost | 0.071068 | 0.692720 | 0.174009 |

The unchanged ROC-AUC and PR-AUC are expected because sigmoid calibration is monotonic and preserves ranking. The lower Brier score indicates improved probability reliability on the calibration split.

## Why Calibrated PD Is More Useful

The calibrated output is intended to be interpreted as a more reliable probability of default than the raw XGBoost score. This matters for downstream systems that need probability-like quantities, not just rank ordering.

Calibration does not by itself choose an approval threshold, create risk categories, generate reason codes, or define a lending policy. Those belong to later phases.

## Limitations

Calibration is fit and reported on the validation split in Phase 2A. That is appropriate for creating the calibration layer, but final unbiased performance still requires the untouched test set.

Calibration can improve Brier score and reliability while leaving ROC-AUC and PR-AUC mostly unchanged. It does not make the model causal, remove bias, or guarantee stable performance on future populations.
