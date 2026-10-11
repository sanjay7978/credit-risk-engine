# Held-out evaluation benchmark (not committed)

The promotion gates, the live-monitoring reference, the pricing backtest and the landing
sculpture are all computed on the same held-out test split: 46,127 applications that were
never used for training, tuning or fitting the calibrator.

That split is **row-level Home Credit competition data**. The competition rules allow
competition use only and forbid redistribution, so the file is gitignored and rebuilt locally
by anyone who has accepted the rules and downloaded the data. Only results computed from it
are committed:

- metrics: `reports/`
- decile cut points: `models/monitoring_reference.json`
- binned sums: `frontend/src/pricing/backtest.json`, `frontend/src/studio/sculpture.json`
- each bundle's gate results: `models/bundles/*/gates_summary.json`

## Rebuild it

1. Accept the rules and download the data from
   <https://www.kaggle.com/competitions/home-credit-default-risk/data>.
2. Put `home-credit-default-risk.zip` (or `application_train.csv`) in `data/raw/`.
3. Run:

   ```bash
   PYTHONPATH=. python scripts/build_benchmark.py
   ```

The script takes the training split (`src.train.make_splits`, seed 42) and writes `data/evaluation/test_benchmark.csv.gz`. It then checks the content's SHA-256 against the one the committed results were built from (`c6de7fe3…`), and fails if they differ.

## Contents

| Field | Value |
|---|---|
| Source | `application_train.csv` (307,511 applications) |
| Split | Test partition of a stratified 70 / 15 / 15 split, seed 42 |
| Rows | 46,127 (3,701 defaults, 8.02%) |
| Columns | 57: `SK_ID_CURR`, `TARGET`, the 50 model inputs, and 5 fairness-audit columns |

The fairness-audit columns are `CODE_GENDER`, `DAYS_BIRTH`, `NAME_EDUCATION_TYPE`, `NAME_FAMILY_STATUS` and `REGION_RATING_CLIENT`. The fairness gate groups by them; they are not model inputs.

## Using it

- **Gates:** run `PYTHONPATH=. python scripts/promote_model.py evaluate --bundle-path <bundle> --write-summary`. This records the result beside the bundle, and CI checks the recorded result against the bundle hash.
- **Reference and backtest:** `scripts/build_monitoring_reference.py`, `scripts/build_pricing_backtest.py` and `scripts/build_landing_sculpture.py` rebuild the committed aggregates.
- **Without the data:** the tests use synthetic applications (`tests/synthetic.py`).
