# Phase 1 Problem Definition

## Decision to model

- **Unit of prediction:** one current loan application, identified by `SK_ID_CURR`.
- **Prediction point:** loan origination/application processing, before the current loan is approved or disbursed.
- **Target:** `TARGET` in `application_train.csv`.
- **Positive class:** `TARGET = 1`, the competition's "payment difficulties" outcome. The published competition description does not disclose its exact delinquency-day or installment-count rule, so this project must not describe it as a regulatory or contractual definition of default.
- **Negative class:** `TARGET = 0`, no recorded payment-difficulties outcome under the competition rule.
- **Observation window:** not supplied. Application fields and relative-day fields describe information reported at the application point, but the source does not supply a dated historical extract.
- **Outcome window:** not supplied. It is embedded in the target construction and cannot be reconstructed from this table.
- **Feature availability:** Phase 1 will use only fields from the current application table that are plausibly available at application time. It will not join historical performance tables in this phase.
- **Evaluation period:** a temporal holdout is not possible: the dataset has no application date or other anchored calendar timestamp. Evaluation should therefore use reproducible stratified train/validation/test partitions and clearly label that limitation.

## Verified dataset facts

`application_train.csv` contains 307,511 rows and 122 columns. `SK_ID_CURR` is complete and unique. `TARGET` has 24,825 positive records (8.073%) and 282,686 negative records (91.927%).

The downloaded source is the public Kaggle dataset copy `datuman/home-credit-default-risk-train-data-tabular`, which contains application-level train/test CSVs. The original Home Credit competition describes each application-table row as one loan in the sample. It should be treated as a portfolio/research dataset, not a production credit-policy specification.

## Important limitations

The application table contains relative `DAYS_*` variables but no reference date, and its source dictionary is not bundled with this copy. Relative timing tells us that several values precede the application, but it cannot establish an ordering across applications. The exact target horizon, the provenance/timing of opaque external scores, and the policy status of demographic variables are not fully identifiable from the supplied files.
