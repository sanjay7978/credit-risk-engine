<div align="center">

# Explainable Credit Risk Decision Engine

**The model scored this applicant 0.747. That is not a 75% chance of default. The calibrated estimate is 23%.**

This engine knows the difference. It will score a loan application, calibrate the probability of default,<br />explain what drove it, apply a versioned policy, and keep every decision on an audit record.

[**Open the live demo**](https://credit-risk-web-23vi.onrender.com) &nbsp;·&nbsp; [**Watch one decision**](https://credit-risk-web-23vi.onrender.com/demo) &nbsp;·&nbsp; [Results](#results) &nbsp;·&nbsp; [Architecture](#architecture) &nbsp;·&nbsp; [Run it locally](#quickstart)

[![CI](https://github.com/sanjay7978/credit-risk-engine/actions/workflows/ci.yml/badge.svg)](https://github.com/sanjay7978/credit-risk-engine/actions/workflows/ci.yml)

<img alt="Landing page: Should this loan be approved? See the decision, and why. Below it, a ring-shaped sculpture built from 46,127 scored applications." src="docs/images/hero.webp" width="100%" />

<sub>The sculpture is data: 46,127 held-out applications. Distance from the centre is default probability, height is how many applicants share it.<br />The demo runs on a free plan, so the first request after a quiet spell can take up to a minute.</sub>

</div>

## One applicant, five separate answers

Most credit-model projects stop at a score. A lender can't: someone has to know whether the number is a real probability, what moved it, what to do about it, and how to prove later what was done. Here those are five separate, testable steps, shown on a synthetic applicant (Sample C in the demo).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/figure-anatomy-dark.svg" />
  <img alt="Sample C, step by step: raw score 0.747; calibrated probability 23.3%; main factors employment length, monthly repayment and goods-to-credit ratio; declined; one append-only audit row." src="docs/images/figure-anatomy-light.svg" width="100%" />
</picture>

| Step | What does it | What it must not do |
|---|---|---|
| **Predict** | XGBoost on 55 application features | Be read as a probability. Class weighting inflates raw scores |
| **Calibrate** | Platt scaling, fitted on the validation split only | Touch the test split, or change the ranking |
| **Explain** | TreeSHAP, turned into plain-language reason codes | Claim cause, or influence the decision |
| **Decide** | A versioned policy: two PD thresholds plus hard rules | Let a hard rule make an outcome more lenient |
| **Record** | One PostgreSQL row with inputs, PD, reasons, versions and bundle hash | Be edited or deleted afterwards |

## Results

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/figure-portfolio-dark.svg" />
  <img alt="Histogram of 46,127 held-out applications by calibrated default probability. Approve band: 73.9% of applications, 5.6% defaulted. Manual review: 21.7%, 13.4% defaulted. Decline: 4.4%, 23.5% defaulted." src="docs/images/figure-portfolio-light.svg" width="100%" />
</picture>

The policy never saw these outcomes, and the bands still separate: applications it would decline defaulted at about four times the rate of those it would approve. "Default" here is the dataset's own label, payment difficulties.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/figure-evidence-dark.svg" />
  <img alt="Left: predicted against observed default rate for ten groups, all close to the diagonal. Right: test ROC-AUC of 0.657 baseline, 0.681 champion, 0.679 challenger without history, 0.731 challenger with credit history." src="docs/images/figure-evidence-light.svg" width="100%" />
</picture>

**How to read this honestly.** The probabilities hold up: in all ten groups the prediction falls inside the 95% interval of what happened. The ranking is modest. An AUC of 0.68 is what application-form data supports here, and adding credit history moved it far more than the hyperparameter search did, which is why the challenger exists.

### Discrimination

| Model, on the test split | ROC-AUC | PR-AUC | KS |
|---|---:|---:|---:|
| Logistic regression (baseline) | 0.6570 | 0.1405 | 0.2364 |
| **XGBoost (champion, serving)** | **0.6813** | **0.1607** | **0.2636** |

XGBoost had to earn its place: a rule fixed in advance keeps logistic regression unless the validation ROC-AUC gain is at least 0.002 with no loss of PR-AUC.

### Calibration

| Test split | Raw score | Calibrated PD |
|---|---:|---:|
| Brier score (lower is better) | 0.2186 | **0.0716** |
| Expected calibration error | | **0.0037** |
| Mean prediction, against 8.07% observed | | **8.02%** |

The 67% Brier improvement mostly undoes the inflation from class weighting. The harder comparison is always guessing the base rate, which scores 0.0742. Calibration matters because the policy thresholds, prices and counteroffers all treat PD as a real probability.

### Challenger: credit history and monotonic constraints

`challenger-v2.0.0` adds 15 credit-history summaries and is measured on the same 46,127 applications ([report](reports/challenger/REPORT.md)).

| Model | ROC-AUC | PR-AUC | KS | Brier | ECE |
|---|---:|---:|---:|---:|---:|
| Champion, application only | 0.6813 | 0.1607 | 0.2636 | 0.0716 | 0.0037 |
| **Challenger, with credit history** | **0.7311** | **0.2068** | **0.3374** | **0.0695** | **0.0032** |
| Challenger, history not provided | 0.6795 | 0.1610 | 0.2639 | 0.0716 | 0.0047 |

It passes all five promotion gates and is still **not serving**. It scores every case in shadow until agreement on live cases and realized outcomes support a switch. Monotonic constraints on 11 inputs mean worse repayment history can never lower the PD; they cost 0.0014 validation AUC.

### PD range and band ambiguity

Every assessment also carries a plausible PD range and a flag when that range crosses a policy threshold ([report](reports/uncertainty/UNCERTAINTY_REPORT.md)). It combines a Venn-Abers calibration interval with a re-score at ±1% on four amounts. The range is advisory and never changes the decision. On the test split 12.1% of applications are flagged: 2.8% of approvals, 35.7% of manual reviews and 52.1% of declines.

<details>
<summary><b>Fairness, robustness and drift</b></summary>

- **Fairness screening** ([report](reports/fairness/FAIRNESS_REPORT.md)): of 41 cohorts across 8 dimensions, 13 pass, 3 trigger warnings, 21 are flagged for investigation and 4 are too small to assess. Applicants under 25 are approved at 0.65 times the rate of the 35–49 reference group, below the four-fifths screening level; their observed default rate is also higher (12.2% against 8.1%). Age and gender are not model inputs. These are findings to review, not proof of fairness or of discrimination.
- **Robustness** ([report](reports/robustness/ROBUSTNESS_REPORT.md)): 23 of 23 boundary and fail-closed checks pass. Under ±1% changes to actionable inputs the 95th-percentile PD change is 0.007. One segment, applicants living in office apartments, ranks clearly worse than the rest (ROC-AUC 0.568).
- **Out-of-distribution check:** 1.35% false positives on 2,000 test cases, and every synthetic outlier caught.
- **Drift:** prediction PSI between validation and test is 0.0002. A simulated stress batch is flagged.

</details>

## The workbench

A React interface for underwriters. The case page leads with the decision and its three main reasons, then opens into tabs for the explanation, a counteroffer, the applicant letter and the audit record.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/case-dark.webp" />
  <img alt="A case page: Reject, 23.26% estimated probability of default, the top three reasons, and tabs for Explanation, Counteroffer, Letter and Audit record." src="docs/images/case-light.webp" width="100%" />
</picture>

<table>
<tr>
<td width="50%" valign="top">

**Champion vs challenger.** Offline evidence, live agreement and the five gates, with a plain answer to "why isn't the better model deciding?"

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/challenger-dark.webp" />
  <img alt="Champion vs challenger page, explaining why the challenger is still in shadow, with test ROC-AUC 0.731 and five of five gates passed." src="docs/images/challenger-light.webp" width="100%" />
</picture>

</td>
<td width="50%" valign="top">

**Business impact.** Change the loan economics and replay every approval cutoff against the observed outcomes of the test split.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/impact-dark.webp" />
  <img alt="Business impact page: profit by approval cutoff, with the 10% policy cutoff and the most profitable cutoff at 12.25% marked." src="docs/images/impact-light.webp" width="100%" />
</picture>

</td>
</tr>
</table>

Also there: a five-step intake with three one-click samples, the case ledger, a manual-review queue, live drift monitoring, a guided tour and an AI guide. Screens and design rules are in [`frontend/README.md`](frontend/README.md).

## Guarantees, and what holds them

The interesting part of a decision system is what it refuses to do.

| Guarantee | How it is enforced | Check it |
|---|---|---|
| No audit record, no decision | The row is committed before the response; if that fails, the API returns 503 | [`assess.py`](backend/routers/assess.py) |
| History can't be rewritten | A database trigger rejects `UPDATE` and `DELETE` on audit rows; foreign keys restrict | [`test_audit_integrity.py`](tests/test_audit_integrity.py) |
| A tampered model won't load | SHA-256 manifest over every artifact and its metadata | [`test_mlops_lifecycle.py`](tests/test_mlops_lifecycle.py) |
| Hard rules only make outcomes stricter | A rule can turn an approval into a manual review, never the reverse | [`test_policy_rules.py`](tests/test_policy_rules.py) |
| The challenger can't affect a decision | It runs after the response, and its failures are logged and dropped | [`test_shadow_background.py`](tests/test_shadow_background.py) |
| Worse repayment history never lowers the PD | Monotonic constraints in the challenger | [`test_challenger.py`](tests/test_challenger.py) |
| What-if scenarios leave no trace | They run in memory and never reach the ledger | [`test_whatif_api.py`](tests/test_whatif_api.py) |
| AI can't invent an applicant's details | Each extracted value needs a quote found in the text, checked by the server | [`test_form_fill.py`](tests/test_form_fill.py) |

## Architecture

```mermaid
flowchart LR
    UI["React workbench"] -->|JSON| API["FastAPI"]
    API --> V

    subgraph Engine["Decision pipeline · src/"]
        direction LR
        V["Validate"] --> F["Build<br/>features"] --> M["XGBoost"] --> C["Platt<br/>calibration"] --> D["Policy<br/>+ hard rules"]
        M --> S["TreeSHAP<br/>reason codes"]
        V --> O["Out-of-distribution<br/>check"] --> D
    end

    B[("Champion bundle<br/>SHA-256 verified")] --> Engine
    D --> L[("PostgreSQL<br/>append-only audit")]
    S --> L
    L -.->|after the response| X["Challenger<br/>in shadow"]
    X -.-> L
```

The arrows that are missing matter most: nothing runs from the explanation to the policy, or from the challenger to the decision.

- **Serving.** `src/predict.py` loads the bundle named by `CHAMPION_BUNDLE_DIR` and fails closed if its hash doesn't match. Promotion is a setting and a restart; rollback is removing the setting.
- **Storage.** SQLAlchemy and Alembic over ten PostgreSQL tables: the audit ledger, reviews, counteroffers, letters, shadow scores, the model registry and its events, loan outcomes, and saved AI answers and spend.
- **Deployment.** [`render.yaml`](render.yaml) defines a static site, a Docker API that migrates on start, and a database. Each push to `main` redeploys.

<details>
<summary><b>Repository map</b></summary>

```text
src/          the decision pipeline: features, training, calibration, SHAP, policy, pricing, OOD, uncertainty
src/mlops/    model bundles, registry, promotion gates, realized outcomes
backend/      FastAPI routers, schemas, database models, shadow scoring, AI features, rate limits
frontend/     React 19 + Vite workbench and its design system
models/       trained artifacts, with the champion and challenger bundles
reports/      every metric and governance report quoted here
evals/        the AI guide's 44-question retrieval evaluation
scripts/      training, evaluation, governance and figure-building commands
tests/        backend test suite
docs/         technical and governance documentation
```

</details>

## Quickstart

You need Python 3.12+, Node.js 22 and Docker. The trained models are committed, so no dataset is required.

```bash
git clone https://github.com/sanjay7978/credit-risk-engine.git && cd credit-risk-engine
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r backend/requirements.txt
cp .env.example .env
docker compose up -d
PYTHONPATH=. python -m alembic upgrade head
PYTHONPATH=. python -m uvicorn backend.main:app --port 8000
```

Then, in a second terminal:

```bash
cd frontend && npm ci && npm run dev
```

The workbench is at <http://localhost:5173> and the interactive API docs at <http://localhost:8000/docs>. Docker publishes Postgres on port 5433, which is where `.env.example` points.

<details>
<summary><b>Retraining, and why there is no data here</b></summary>

The models are trained on the [Home Credit Default Risk](https://www.kaggle.com/competitions/home-credit-default-risk/data) competition data. Its rules forbid redistribution, so this repository contains **no rows of it**: samples and tests use invented applicants, and only models and aggregates are committed.

To retrain, accept the rules on Kaggle and put `home-credit-default-risk.zip` in `data/raw/` (gitignored). Then:

```bash
PYTHONPATH=. python scripts/build_benchmark.py     # rebuild the held-out benchmark
PYTHONPATH=. python -m src.train                   # retrain the champion
PYTHONPATH=. python scripts/train_challenger.py    # train, evaluate, gate and pack the challenger
```

</details>

<details>
<summary><b>Operator commands</b></summary>

```bash
# Evaluation and governance reports
PYTHONPATH=. python -m scripts.evaluate_test_calibration
PYTHONPATH=. python -m scripts.analyze_thresholds
PYTHONPATH=. python -m scripts.analyze_errors
PYTHONPATH=. python -m scripts.run_monitoring_demo
PYTHONPATH=. python scripts/build_monitoring_reference.py   # rebuild the live-monitoring reference after a champion change
PYTHONPATH=. python scripts/build_landing_sculpture.py       # rebuild the landing page's crystal-sculpture data
PYTHONPATH=. python scripts/build_pricing_backtest.py        # rebuild the Business impact page's cutoff backtest
PYTHONPATH=. python scripts/build_readme_figures.py           # redraw the README figures
PYTHONPATH=. python scripts/build_uncertainty.py             # refit the PD-range profile after a champion change
PYTHONPATH=. python scripts/evaluate_uncertainty.py          # re-measure it on the test split and rewrite its report
PYTHONPATH=. python scripts/run_robustness_evaluation.py
PYTHONPATH=. python scripts/run_fairness_report.py

# Challenger (needs the Kaggle competition data in data/raw/home-credit-default-risk.zip; not redistributed)
PYTHONPATH=. python scripts/train_challenger.py              # train, evaluate, gate and pack challenger-v2.0.0

# Promote the challenger to serve (and roll back by removing the setting)
CHAMPION_BUNDLE_DIR=models/bundles/challenger-v2.0.0 PYTHONPATH=. python -m uvicorn backend.main:app

# Model lifecycle
PYTHONPATH=. python scripts/promote_model.py evaluate --bundle-path models/bundles/champion-v1.0.0
PYTHONPATH=. python scripts/promote_model.py promote  --bundle-path models/bundles/champion-v1.0.0 --reason "signoff"
PYTHONPATH=. python scripts/promote_model.py rollback --reason "performance guard"
PYTHONPATH=. python scripts/promote_model.py status

# Realized outcomes
PYTHONPATH=. python scripts/record_loan_outcomes.py record --assessment-id <UUID> --status paid_off --maturity 12
PYTHONPATH=. python scripts/record_loan_outcomes.py evaluate --min-samples 30
```

</details>

## API

| Endpoint | Purpose |
|---|---|
| `POST /assess` · `/assess/batch` | Score, explain, decide and record one application, or up to 25 |
| `POST /assess/simulate` · `/counterfactual` · `/risk-map` | What-if exploration under `/assess`; never recorded |
| `POST /assess/price` · `/assess/counteroffers` | Break-even and suggested rates; terms the policy would approve |
| `GET /history` · `/history/{id}` | The ledger, and one full audit record |
| `POST /history/{id}/review` · `/counteroffer` · `/letter` | Record the underwriter's decision, issue an offer, draft the letter |
| `GET /monitoring/summary` · `/mlops/shadow/summary` | Live drift; champion against challenger |
| `POST /ai/guide` · `/ai/fill-form` | Ask about the project; turn a description into form fields |
| `POST /mlops/promote` · `/rollback` · `/outcomes` | Registry and outcomes; need `X-Admin-Token` |
| `GET /liveness` · `/readiness` · `/policy` · `/presets` | Health, the policy in force, sample applicants |

<details>
<summary><b>Example: <code>POST /assess</code></b></summary>

```bash
curl -s -X POST http://127.0.0.1:8000/assess \
  -H 'Content-Type: application/json' \
  -d '{"AMT_INCOME_TOTAL":180000,"AMT_CREDIT":450000,"AMT_ANNUITY":24750,
       "AMT_GOODS_PRICE":405000,"NAME_CONTRACT_TYPE":"Cash loans",
       "NAME_INCOME_TYPE":"Working","OCCUPATION_TYPE":"Laborers",
       "ORGANIZATION_TYPE":"Business Entity Type 3","DAYS_EMPLOYED":-1460,
       "CNT_CHILDREN":0,"CNT_FAM_MEMBERS":1,"FLAG_OWN_CAR":"N",
       "FLAG_OWN_REALTY":"Y","NAME_HOUSING_TYPE":"House / apartment",
       "DAYS_LAST_PHONE_CHANGE":-900}'
```

Response (trimmed to two of six reason codes):

```json
{
  "assessment_id": "b98aa100-bc52-4858-b5fa-e86dc972fe39",
  "model_version": "xgboost_calibrated_v1",
  "raw_probability": 0.6471,
  "pd": 0.1505,
  "risk_category": "MEDIUM",
  "decision": "MANUAL_REVIEW",
  "reason_codes": [
    {
      "feature": "AMT_GOODS_PRICE",
      "direction": "increases_risk",
      "shap_value": 0.243,
      "reason": "The goods price of the loan contributed to higher predicted risk."
    },
    {
      "feature": "goods_to_credit",
      "direction": "decreases_risk",
      "shap_value": -0.1437,
      "reason": "A higher goods-to-credit ratio contributed to lower predicted risk."
    }
  ],
  "policy": {
    "policy_version": "illustrative_policy_v2",
    "thresholds": { "approve_threshold": 0.10, "review_threshold": 0.20 }
  },
  "bundle_id": "champion-v1.0.0",
  "bundle_hash": "6638420e4c0522d5807f22eaddbbbce1f69295065ea8f363f077533e98e19270"
}
```

`raw_probability` is the uncalibrated model score; `pd` is the calibrated probability of default the policy uses.

</details>

Every field and status code is in [`docs/api.md`](docs/api.md).

## Features

**Modeling**
- A leakage review of every feature for availability at origination ([`leakage_analysis.md`](docs/leakage_analysis.md)), and a stratified 70 / 15 / 15 split of 307,511 applications.
- Credit history is aggregated time-safely: only records dated before the application count. "No records on file" is kept distinct from "not provided", and 20% of training rows have their history masked so the challenger also works without it.

**Decisions**
- The policy (`illustrative_policy_v2`) approves below 10% PD, sends 10% to below 20% to a person, and declines from 20%.
- Hard rules catch what a tree model can't: income below 15,000, credit above 3,000,000 or 25 times income, a repayment above a year's income, or an application far outside the training data.
- An out-of-distribution check spots applications that look unlike anything the model was trained on. It combines quantile envelopes with an Isolation Forest (1.35% false-positive rate). It never changes the PD; a high-severity result sends an approval to manual review.
- Every `/assess` call writes an audit record. If the audit record can't be written, the API returns **503** and no decision is issued.

**Explanations**
- Declines state up to four statements from a fixed list. Factors that must not be stated (application timing, unlabelled document flags, region, household composition) are excluded with a written rationale that the reviewer can see.
- Wording is non-causal throughout: "contributed to higher predicted risk", never "caused".

**Pricing and counteroffers**
- A declined or referred application can be turned into terms the policy would approve by changing only the amount (down to 40% of the request) and the term. The server re-prices an offer before recording it.
- Each quoted rate is scored at the repayment it implies, so the PD behind a price matches that price.

**Operations**
- Five promotion gates: schema, discrimination, calibration, robustness and fairness. Recorded results are bound to the bundle hash and checked in CI.
- Live monitoring of input and prediction drift, out-of-distribution rate, near-threshold share, override rate, and realized performance once outcomes mature.

**AI, kept away from the decision** (Gemini free tier or Claude; optional)
- The **AI guide** answers questions from the project's own documents. With Gemini, a BM25 search sends only the relevant sections (~4k tokens instead of ~52k).
- **Applicant letters**: the AI words them, the server inserts the official reasons and every amount, and rejects drafts that add numbers. A template takes over when AI is unavailable.
- **Describe the applicant** fills the intake form from a few sentences; a person checks it before anything is scored.
- Rate limits and a daily budget apply. No AI output can change a PD or a decision.

<details>
<summary><b>Configuration</b></summary>

Settings are environment variables. Locally they go in `.env`; on Render, `render.yaml` sets them, except `DATABASE_URL`, which it asks for when you apply the blueprint (**New → Blueprint**).

| Variable | Default | Effect |
|---|---|---|
| `DATABASE_URL` | local Postgres | Any PostgreSQL host; plain `postgres://` URLs work |
| `CORS_ORIGINS` | local dev origins | Browser origins allowed to call the API |
| `CHAMPION_BUNDLE_DIR` | `models/bundles/champion-v1.0.0` | The bundle that serves |
| `CHALLENGER_BUNDLE_DIR`, `ENABLE_SHADOW` | challenger v2, on | Shadow scoring; `ENABLE_SHADOW=0` turns it off |
| `ALLOW_LEGACY_ARTIFACTS` | unset | `1` permits unverified artifacts when a bundle fails to load |
| `ADMIN_TOKEN` | unset | Enables the `/mlops` write routes |
| `GEMINI_API_KEY` or `ANTHROPIC_API_KEY` | unset | Turns on the AI features; `AI_PROVIDER` decides if both are set |
| `AI_MODEL`, `AI_DAILY_BUDGET_USD` | per provider | Model override and daily spending cap |
| `AI_GUIDE_RATE`, `AI_LETTER_RATE`, `AI_FILL_RATE` | see `backend/ai.py` | Per-visitor AI limits |
| `RATE_LIMIT_WRITE`, `RATE_LIMIT_HEAVY`, `RATE_LIMIT_LIGHT` | `20/60`, `10/60`, `60/60` | Requests per seconds, per client IP; `RATE_LIMIT_ENABLED=0` turns them off |
| `CLIENT_IP_HEADER` | `cf-connecting-ip` | Header your trusted edge overwrites with the real client IP |
| `BATCH_MAX_APPLICANTS` | `25` | Largest batch |
| `DB_POOL_SIZE`, `DB_MAX_OVERFLOW` | `5`, `5` | Connection pool |
| `LOG_FORMAT` | `json` | `text` for plain log lines |

On Render's free plan the API sleeps after about 15 minutes idle and a database expires after 30 days.

</details>

## Testing and CI

| Suite | Command | Tests |
|---|---|---:|
| Backend: model, API, database, MLOps, AI | `PYTHONPATH=. python -m pytest` | 435 |
| Frontend: components, pages, logic | `cd frontend && npx vitest run` | 306 |
| Frontend: input contract | `cd frontend && node --test tests/applicantInputs.test.js` | 17 |

[GitHub Actions](.github/workflows/ci.yml) runs on every push to `main` and every pull request. It verifies both model bundles' hashes and recorded gate results, runs the backend suite against a Postgres 16 service, then lints, tests and builds the frontend. A separate job scores the AI guide's retrieval on 44 questions and fails below set floors ([`evals/`](evals/README.md)). No competition data or API key is needed: tests use synthetic applicants and fake Claude and Gemini clients.

To run the backend tests locally, start Postgres and `pip install httpx`. They use a separate `<database>_test` database and never touch the ledger.

## Limitations and responsible use

> [!WARNING]
> This is a portfolio and research project, not a production lending system.

- **The policy is illustrative.** Thresholds, hard rules and loan economics are project settings, not an approved credit policy.
- **The data is a public proxy.** It is not any lender's current book, and amounts have no currency.
- **Calibration has only been shown on held-out data from the same period.** Nothing here protects against a change in the economy.
- **Explanations describe the model, not the world.** Reason codes have not been reviewed as legal adverse-action notices.
- **Fairness work is screening.** It flags cohorts to investigate, and it did. It is not an ECOA or Regulation B compliance finding.
- **There is no user authentication.** Only the `/mlops` write routes need a token; reviewer names are self-declared. Add real authentication before using this beyond a demo.

## Go deeper

| If you want to know | Read |
|---|---|
| What is being predicted, and from what | [Problem definition](docs/problem_definition.md) · [Data dictionary](docs/data_dictionary.md) · [Leakage analysis](docs/leakage_analysis.md) |
| How the model was built and calibrated | [Modeling strategy](docs/modeling_strategy.md) · [Calibration](docs/calibration.md) · [Error analysis](docs/error_analysis.md) |
| How a PD becomes a decision | [Decision engine](docs/decision_engine.md) · [Decision policy](docs/decision_policy.md) · [Explainability](docs/explainability.md) |
| How it is governed and operated | [Model card](docs/model_card.md) · [Robustness](docs/robustness.md) · [MLOps lifecycle](docs/mlops_lifecycle.md) |

**Contributing.** Issues and pull requests are welcome. Good places to start: a gated promotion of the challenger, embedding retrieval for the AI guide (its [evaluation](evals/README.md) is ready to score one), or real authentication. Keep CI green. If a change moves a number quoted here, regenerate its report; the charts above come from [`build_readme_figures.py`](scripts/build_readme_figures.py).

---

<div align="center">
<sub>Built by <b>R. Sanjay</b> · Data: <a href="https://www.kaggle.com/competitions/home-credit-default-risk">Home Credit Default Risk</a> on Kaggle</sub>
</div>
