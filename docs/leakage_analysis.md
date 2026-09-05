# Leakage Analysis

## Prediction boundary

The boundary is the current loan-application decision. A feature is eligible only when it is supplied with, observed for, or queried during that application. `TARGET` is never a model input.

## Table decisions

| Table | Decision | Reason |
| --- | --- | --- |
| `application_train.csv` | KEEP | One row per current application and the only available labeled table. |
| `application_test.csv` | HOLD OUT | Unlabeled competition scoring data; it is not an evaluation set for this project. |
| Other Home Credit competition tables | EXCLUDE IN PHASE 1 | They were not downloaded with this public application-only copy. Several contain repayment/balance history, so their record cutoff would need explicit verification before any join. |

## Column decisions

| Classification | Columns / groups | Decision rationale |
| --- | --- | --- |
| REMOVE - target | `TARGET` | Outcome to predict; input use would be direct leakage. |
| REMOVE - identifier | `SK_ID_CURR` | Unique current-application key, not a borrower characteristic. |
| KEEP | Application amounts, household/income/employment/housing fields, application contact/document flags, `DAYS_LAST_PHONE_CHANGE`, `AMT_REQ_CREDIT_BUREAU_*` | Names and application-table context support availability at or before the prediction point. Subject to range validation. |
| KEEP with transformation | `DAYS_BIRTH`, `DAYS_EMPLOYED`, `DAYS_REGISTRATION`, `DAYS_ID_PUBLISH` | Relative days are pre-application values. Convert the first two to interpretable durations; treat `DAYS_EMPLOYED = 365243` as a documented sentinel, not genuine tenure. |
| REMOVE - unusable in Phase 1 | `*_AVG`, `*_MODE`, `*_MEDI` housing groups, `FONDKAPREMONT_MODE`, `HOUSETYPE_MODE`, `WALLSMATERIAL_MODE`, `EMERGENCYSTATE_MODE` | Around 47% to 70% missing, with repeated representations of the same housing attributes. Excluding them makes the first candidate more stable and auditable; this is not a leakage claim. |
| REVIEW / exclude from initial candidate | `EXT_SOURCE_1`, `EXT_SOURCE_2`, `EXT_SOURCE_3`, `REGION_RATING_CLIENT`, `REGION_RATING_CLIENT_W_CITY`, `OBS_*_SOCIAL_CIRCLE`, `DEF_*_SOCIAL_CIRCLE` | Their values may be available at application time, but their provenance, refresh timing, and governance status are not established by the supplied data. They require a source-data dictionary and policy review before use. |
| REVIEW / exclude from initial candidate | `CODE_GENDER`, `NAME_FAMILY_STATUS`, `NAME_EDUCATION_TYPE`, `DAYS_BIRTH` | They are application-time fields, not leakage, but can create fairness, legal, or policy concerns. The Phase 1 proposal excludes gender, family status, education, and exact age pending an explicit governance decision; it may use a policy-approved age band later. |

## Explicit non-claims

The current application table contains no plainly post-origination repayment-status column. That does not prove every field is deployment-available. In particular, opaque external scores must not be assumed legitimate simply because they are predictive. No historical-payment table will be joined until its relationship to the current application and its time cutoff are documented.
