# Phase 1 Modeling Strategy Proposal

## Split strategy

There is no defensible temporal split in the application data: no application timestamp exists and all `DAYS_*` values are relative to each record's application point. The proposed split is reproducible stratified random sampling: 70% train, 15% validation, and 15% test, using `random_state=42`. The test partition remains untouched until final comparison.

## Preprocessing

Numerical values will receive median imputation and standard scaling for Logistic Regression. Categorical values will receive most-frequent imputation plus one-hot encoding with unknown-category handling. Both transformations will be fitted exclusively on training data through scikit-learn `ColumnTransformer` and `Pipeline` objects.

## Imbalance handling

The observed positive rate is 8.073%. No resampling is proposed. The baseline Logistic Regression will evaluate `class_weight="balanced"`; XGBoost will evaluate `scale_pos_weight` derived from the training set. Probability metrics, especially Brier score, will be reported because imbalance weighting can affect probability calibration.

## Models and selection

The baseline is Logistic Regression for transparency and stability. The candidate is XGBoost with a small, fixed configuration and early stopping on validation data. Selection will use measured test discrimination (ROC-AUC and PR-AUC), thresholded precision/recall/F1 at a documented threshold, KS, Brier score, stability across partitions, and implementation complexity. XGBoost will not be selected by default.

## Threshold

No business cost matrix has been supplied, so no production approval threshold will be invented. Initial thresholded metrics will use 0.50 solely as a documented reference point. A later threshold choice requires explicit business costs, capacity constraints, and fairness review.

## Measured Phase 1 Result

The selection decision used only the validation partition. XGBoost was selected because it exceeded the Logistic Regression baseline by 0.0250 ROC-AUC and 0.0220 PR-AUC, while also producing a lower Brier score. The fixed 0.50 threshold is a reporting reference, not a lending decision threshold.

| Model | Partition | ROC-AUC | PR-AUC | Precision | Recall | F1 | Brier | KS |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Logistic Regression | Validation | 0.6677 | 0.1520 | 0.1248 | 0.6407 | 0.2090 | 0.2313 | 0.2482 |
| XGBoost | Validation | 0.6927 | 0.1740 | 0.1364 | 0.6187 | 0.2235 | 0.2188 | 0.2775 |
| Logistic Regression | Test | 0.6570 | 0.1405 | 0.1228 | 0.6214 | 0.2051 | 0.2312 | 0.2364 |
| XGBoost | Test | 0.6813 | 0.1607 | 0.1346 | 0.6007 | 0.2199 | 0.2186 | 0.2636 |

The test partition was evaluated only after validation-based model selection. The persisted selected XGBoost model is then refitted on the combined train and validation data; the reported test metrics correspond to the pre-refit selection models and remain the unbiased final holdout estimate.
