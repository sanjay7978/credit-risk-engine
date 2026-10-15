# Uncertainty: PD range and band-ambiguity flag

**Generated:** 2026-10-14T19:31:28+00:00 · **Bundle:** `champion-v1.0.0` (`6638420e4c05…`) · **Test split:** 46,127 applications, 8.07% default rate

The range is advisory. It never changes the calibrated PD, the risk category or the decision. It combines two signals, each answering a different question:

1. **Calibration interval**: inductive Venn-Abers on the champion's validation scores (46,127 rows, 3,724 defaults). How well is the calibration map known at this score?
2. **Input sensitivity**: the same applicant re-scored with AMT_INCOME_TOTAL, AMT_CREDIT, AMT_ANNUITY, AMT_GOODS_PRICE each moved by -1% and +1%. What if the reported figures are slightly off?

A case is **band-ambiguous** when the combined range (always including the served PD) reaches both sides of a policy threshold.

## Headline

- **12.1%** of test applications are band-ambiguous; the share depends strongly on the band: approve 2.8%, manual review 35.7%, reject 52.1%.
- The flag **predicts fragility to changes it did not use**: 6.1% of flagged cases change decision under a ±5% change to employment length, against 0.70% of unflagged cases.
- The calibration interval alone is **very narrow** (median width 0.064%), so most of the range comes from input sensitivity.
- Added cost: **5.5 ms** at p50 per `/assess` (27.1 ms to 32.6 ms).

## 1. Is the calibration interval valid on unseen data?

Observed default rate per score decile of the test split, with a 95% Wilson interval, against the Platt PD that is served and the Venn-Abers estimate.

| Decile | n | Observed | 95% CI | Platt (served) | Venn-Abers | [p0, p1] |
|---:|---:|---:|---|---:|---:|---|
| 1 | 4,613 | 2.15% | 1.77%–2.61% | 1.99% | 1.79% | 1.65%–1.80% |
| 2 | 4,613 | 3.73% | 3.22%–4.31% | 3.29% | 3.49% | 3.38%–3.50% |
| 3 | 4,612 | 4.51% | 3.95%–5.15% | 4.20% | 4.15% | 4.12%–4.15% |
| 4 | 4,613 | 5.16% | 4.56%–5.84% | 5.04% | 5.42% | 5.34%–5.43% |
| 5 | 4,612 | 6.05% | 5.40%–6.77% | 5.94% | 5.83% | 5.79%–5.84% |
| 6 | 4,613 | 7.70% | 6.96%–8.50% | 7.05% | 7.46% | 7.41%–7.46% |
| 7 | 4,613 | 8.32% | 7.56%–9.16% | 8.41% | 8.37% | 8.31%–8.37% |
| 8 | 4,612 | 9.91% | 9.08%–10.80% | 10.29% | 10.08% | 9.98%–10.09% |
| 9 | 4,613 | 13.55% | 12.59%–14.57% | 13.22% | 13.19% | 13.05%–13.21% |
| 10 | 4,613 | 19.66% | 18.54%–20.83% | 20.75% | 21.25% | 21.01%–21.34% |

- Platt mean inside the observed CI in **10 of 10** deciles; Venn-Abers in **9 of 10**.
- ECE: Platt 0.0037, Venn-Abers 0.0044. Brier: Platt 0.0716, Venn-Abers 0.0716.

**The served Platt PD and the isotonic estimate differ.** Mean absolute difference 0.40% (95th percentile 0.91%), and Platt falls inside the narrow [p0, p1] for only 8.3% of applicants. This is why the combined range is built as a hull that always contains the served PD, and why the calibration signal can flag a case on its own (see below). Platt is a smooth two-parameter curve; isotonic follows the data more closely, and on this split neither is clearly miscalibrated.

## 2. Does the lookup match the reference method?

The profile stores a grid, not the validation rows. Against the exact two-isotonic-fit method on 550 probe scores (random test scores plus the highest and lowest):

- median error 0.000000, 99th percentile 0.00137, maximum 0.0062; 98.5% of probes within 0.001.
- In the decision-relevant region (served PD 5–25%, 262 probes) the maximum error is 0.00347; over all probes, including the extreme score tails, it is 0.00616.

## 3. Range widths and who gets flagged

Median / 95th / 99th percentile width:

| Signal | Width |
|---|---|
| Calibration interval [p0, p1] | 0.06% / 0.40% / 1.00% |
| Calibration including the served Platt PD | 0.36% / 1.02% / 1.98% |
| Input sensitivity | 0.71% / 6.30% / 10.47% |
| Combined range | 0.94% / 6.62% / 11.15% |

| Band (by served decision) | Applications | Band-ambiguous |
|---|---:|---:|
| APPROVE | 34,078 | 2.8% |
| MANUAL_REVIEW | 10,012 | 35.7% |
| REJECT | 2,037 | 52.1% |

- Flagged by the input-sensitivity signal: 11.7%; by the calibration signal: 0.7%; by both: 0.4%.
- Observed default rate: **13.7%** for flagged cases (5,581) and 7.3% for the rest. 83% of flagged cases are manual-review or reject cases, which have higher PDs, so this is not evidence that the flag finds bad applicants.
- At ±1% on the reported amounts, 36% of manual-review cases and 52% of rejects are within reach of a neighbouring band, against 2.8% of approvals. A flagged approval is the unusual case a reviewer may want to look at; a flagged manual-review case is common.

## 4. Does the flag predict fragility to changes it did not use?

The flag is built from ±1% on the four amounts. This checks it against decision changes under *other* perturbations of the same applications:

The ±3% row contains the ±1% moves the flag is built from, so a high number there is expected and is not an independent check. The employment-length row is: the flag never moves that input.

| Held-out change | Cases that change decision | …among flagged | …among unflagged | Precision | Recall |
|---|---:|---:|---:|---:|---:|
| ±3% on the four amounts | 17.1% | 96.5% | 6.15% | 96.5% | 68.4% |
| ±5% on employment length (never moved by the flag) | 1.4% | 6.1% | 0.70% | 6.1% | 54.3% |
| either | 17.5% | 96.8% | 6.53% | 96.8% | 67.1% |

## 5. Cost

60 test applications through `assess_applicant`: p50 27.1 ms without and 32.6 ms with the range (p95 67.4 / 72.2 ms), measured on this machine. The range scores 8 extra rows in one batched call and runs no explanations.

## What this does not tell you

- It covers the calibration map and small errors in four reported amounts. It does **not** cover risk the model cannot see, errors in other inputs, or a changed population (use the monitoring page for that).
- The perturbation size (±1%) is a convention taken from the robustness report, not a measured error rate for real application data.
- The profile is bound to the champion's bundle hash and must be rebuilt (`scripts/build_uncertainty.py`) whenever the champion changes. The challenger has no range yet.
