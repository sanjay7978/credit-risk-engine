# Challenger model (challenger-v2.0.0)

The v1 application features plus 15 credit-history summaries (`src/history.py`), trained on the same split as the champion and
evaluated on the same 46,127 untouched held-out applications. Aggregates only.

| Model | ROC-AUC | PR-AUC | KS | Brier | ECE | Mean PD (observed 8.07%) |
|---|---:|---:|---:|---:|---:|---:|
| Champion v1 (application only) | 0.6813 | 0.1607 | 0.2636 | 0.0716 | 0.0037 | 8.02% |
| **Challenger v2, with history** | **0.7311** | **0.2068** | **0.3374** | **0.0695** | **0.0032** | 8.01% |
| Challenger v2, history not provided | 0.6795 | 0.1610 | 0.2639 | 0.0716 | 0.0047 | 8.31% |

- Monotonic constraints: kept (validation AUC cost +0.0014; kept unless it exceeds 0.005).
- Depth 4, 649 trees (early stopping on validation); Platt calibration on validation.
- 20% of training rows had their history masked, so the model also scores applications sent without history.
- `EXT_SOURCE_*` stays excluded (see `docs/leakage_analysis.md`).
