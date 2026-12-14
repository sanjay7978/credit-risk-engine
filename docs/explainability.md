# SHAP Explainability

## What SHAP Measures

SHAP estimates how much each transformed model feature contributes to moving an individual prediction away from the model baseline. In this project, SHAP explains the fitted XGBoost model output. It does not prove that a feature caused default risk to change.

## Global Explanations

Global SHAP importance ranks features by mean absolute SHAP value over a deterministic validation sample. Larger values mean the feature had a larger average effect on the model score in that sample.

Phase 2A saves:

- `reports/calibration_shap/xgboost_shap_summary.png`
- `reports/calibration_shap/shap_explanations.json`

The top global SHAP features from the Phase 2A validation sample were:

| Rank | Feature | Mean absolute SHAP |
| ---: | --- | ---: |
| 1 | employment_years | 0.214938 |
| 2 | AMT_GOODS_PRICE | 0.186824 |
| 3 | goods_to_credit | 0.174944 |
| 4 | DAYS_LAST_PHONE_CHANGE | 0.139713 |
| 5 | AMT_ANNUITY | 0.103704 |
| 6 | REGION_POPULATION_RELATIVE | 0.098441 |
| 7 | NAME_INCOME_TYPE_Working | 0.076298 |
| 8 | FLAG_WORK_PHONE | 0.075245 |
| 9 | OWN_CAR_AGE | 0.060367 |
| 10 | FLAG_DOCUMENT_3 | 0.053672 |

## Local Explanations

Local SHAP explanations describe one applicant prediction.

Positive SHAP values increase the model's predicted default risk relative to the baseline. Negative SHAP values decrease the model's predicted default risk relative to the baseline.

The local explanation output includes:

- raw model probability
- top features increasing predicted risk
- top features decreasing predicted risk

## Feature Names

The model is explained after preprocessing. Numeric features keep their source names. Categorical features are represented as one-hot encoded transformed features, such as `NAME_INCOME_TYPE_Working`.

## Limitations

SHAP values are model explanations, not causal explanations. They can reflect correlations, dataset artifacts, missingness patterns, and modeling choices.

SHAP does not determine the final lending decision. It should not be used as a standalone reason-code engine, approval policy, manual-review policy, or compliance framework. Those belong to later phases and require additional governance.
