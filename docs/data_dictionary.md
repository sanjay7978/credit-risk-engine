# Proposed Phase 1 Modeling Dataset

The initial candidate uses a compact, application-only set. It deliberately favors explainable, plausibly available inputs over broad competition-style feature harvesting. `SK_ID_CURR` is retained only as a record key outside the model; `TARGET` is retained only as the label.

## Selected raw features

| Group | Features | Meaning / Phase 1 treatment |
| --- | --- | --- |
| Loan request | `NAME_CONTRACT_TYPE`, `AMT_CREDIT`, `AMT_ANNUITY`, `AMT_GOODS_PRICE` | Requested product and amounts at application. `AMT_ANNUITY` is the monthly repayment. |
| Income and work | `AMT_INCOME_TOTAL`, `NAME_INCOME_TYPE`, `OCCUPATION_TYPE`, `ORGANIZATION_TYPE`, `DAYS_EMPLOYED` | Reported income and employment information. Replace the employment sentinel before transformation. |
| Household and assets | `CNT_CHILDREN`, `CNT_FAM_MEMBERS`, `FLAG_OWN_CAR`, `OWN_CAR_AGE`, `FLAG_OWN_REALTY`, `NAME_HOUSING_TYPE` | Household composition and reported asset/housing attributes. |
| Application signals | `NAME_TYPE_SUITE`, `WEEKDAY_APPR_PROCESS_START`, `HOUR_APPR_PROCESS_START`, `REGION_POPULATION_RELATIVE` | Information recorded in the application context. |
| Contact and documentation | `FLAG_EMP_PHONE`, `FLAG_WORK_PHONE`, `FLAG_PHONE`, `FLAG_EMAIL`, `FLAG_DOCUMENT_2` through `FLAG_DOCUMENT_21` | Application contactability and document-presence indicators. Low-variance columns may be removed during validation. |
| Recent history and bureau inquiry | `DAYS_LAST_PHONE_CHANGE`, `AMT_REQ_CREDIT_BUREAU_HOUR`, `AMT_REQ_CREDIT_BUREAU_DAY`, `AMT_REQ_CREDIT_BUREAU_WEEK`, `AMT_REQ_CREDIT_BUREAU_MON`, `AMT_REQ_CREDIT_BUREAU_QRT`, `AMT_REQ_CREDIT_BUREAU_YEAR` | Relative application-time recency and pre-application credit-bureau inquiry counts. |

## Planned engineered features

| Feature | Formula / rule | Reasoning |
| --- | --- | --- |
| `employment_years` | `-DAYS_EMPLOYED / 365.25` after converting `365243` to missing | Stable employment length is a plausible risk signal. |
| `credit_to_income` | `AMT_CREDIT / AMT_INCOME_TOTAL` | Requested exposure relative to reported income. |
| `annuity_to_income` | `AMT_ANNUITY / AMT_INCOME_TOTAL` | Payment burden proxy (monthly repayment against annual income). |
| `goods_to_credit` | `AMT_GOODS_PRICE / AMT_CREDIT` | Financing composition; guarded against zero credit. |
| `children_to_family` | `CNT_CHILDREN / CNT_FAM_MEMBERS` | Household dependency proxy; guarded against zero family size. |
| `employment_missing` | `1` when the employment sentinel was present | Preserves the information represented by the source sentinel without treating it as tenure. |

No feature will be engineered from `TARGET`, a post-origination outcome, or an unverified external score.
