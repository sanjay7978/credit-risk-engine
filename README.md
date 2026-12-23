<div align="center">

# Explainable Credit Risk Decision Engine

**Score a loan application, calibrate the probability of default, explain what drove it, apply a versioned policy, and keep every decision on an audit record.**

[![CI](https://github.com/sanjay7978/credit-risk-engine/actions/workflows/ci.yml/badge.svg)](https://github.com/sanjay7978/credit-risk-engine/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.12%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)
![XGBoost](https://img.shields.io/badge/XGBoost-3.4-EB5424)

### [**Live demo →**](https://credit-risk-web-23vi.onrender.com)

<sub>Hosted on Render's free plan: the first request after a quiet spell can take up to a minute while the engine wakes up.</sub>

<br />

<img alt="The landing page in motion: a floating glass bar over a dark, dotted studio stage; the headline sits centered above a realistic obsidian-glass sculpture of 46,127 held-out applications (distance from the center = calibrated PD, glowing rings at the 10% and 20% thresholds). The cursor lights up the dots, then scrolling glides the camera in and dives into the green crown before the next section emerges." src="docs/images/landing-tour.webp" width="100%" />

<br />

| **−67%** | **0.0037** | **8.02% vs 8.07%** | **0.681 → 0.731** | **CI** |
|:---:|:---:|:---:|:---:|:---:|
| Brier score after calibration<br /><sub>0.219 → 0.072</sub> | Expected calibration error | Mean predicted PD vs observed default rate | ROC-AUC, champion → shadow challenger<br /><sub>with credit history</sub> | Tests on every push<br /><sub>pytest + Vitest</sub> |

<sub>All on the untouched test split of 46,127 applications; see [Results](#results).</sub>

</div>

---

## Contents

- [Why this project](#why-this-project)
- [The workbench](#the-workbench)
- [Features](#features)
- [Architecture](#architecture)
- [Quickstart](#quickstart)
- [Deploy](#deploy)
- [API](#api)
- [Results](#results)
- [Testing and CI](#testing-and-ci)
- [Project structure](#project-structure)
- [Documentation](#documentation)
- [Limitations and responsible use](#limitations-and-responsible-use)

---

## Why this project

Credit models often fail in two ways. They are **opaque**: a gradient-boosted model gives a score with no auditable reason. They are also **miscalibrated**: a raw score of 0.66 does not mean a 66% chance of default. In this project the raw XGBoost Brier score is 0.219. After calibration it is 0.072.

This engine treats the steps of a credit decision as separate, testable parts:

$$\text{Prediction} \;\neq\; \text{Calibration} \;\neq\; \text{Explanation} \;\neq\; \text{Decision}$$

| Step | Component | Question it answers | Output |
|---|---|---|---|
| Prediction | XGBoost classifier | How does this applicant rank against historical defaults? | Raw score in `[0, 1]` |
| Calibration | Platt scaling, fit on validation only | What is the realistic probability of default? | Calibrated PD |
| Explanation | TreeSHAP and reason codes | Which inputs moved the model's score, and which way? | Non-causal factors |
| Decision | Versioned `DecisionPolicy` | What should happen under the current risk appetite? | `APPROVE` · `MANUAL_REVIEW` · `REJECT` |
| Record | PostgreSQL audit ledger | What was decided, by which model and policy version? | Immutable audit row |

> [!IMPORTANT]
> SHAP never decides a loan. An applicant can have adverse factors and still have a low calibrated PD. Decisions come only from calibrated PD and the policy thresholds the engine reports.

---

## The workbench

A React interface for analysts. Every screen below is the real application running against the local API. Screenshots follow your GitHub light or dark theme.

### Overview
Recorded-decision counts, the most recent cases, and the policy currently in force.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/overview-dark.png" />
  <img alt="Overview page with decision counts, recent cases, and the thresholds in force" src="docs/images/overview-light.png" width="100%" />
</picture>

### Case view
Each case answers four questions in order: the decision, the calibrated PD and where it sits in the policy bands, why the model scored it that way, and the reviewer's next step. A provenance panel records the exact bundle, hash, and versions that produced the decision.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/case-dark.png" />
  <img alt="Case view for a rejected synthetic application at 23.26% PD with policy bands, next step, reviewer-decision panel, data check and counteroffers" src="docs/images/case-light.png" width="100%" />
</picture>

<table>
<tr>
<td width="50%" valign="top">

**Explanation.** TreeSHAP attributions in plain language. Applicant values appear only when they map to a submitted input, and derived features are tagged.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/explanation-dark.png" />
  <img alt="Explanation panel: factors that raised or lowered the estimate" src="docs/images/explanation-light.png" width="100%" />
</picture>

</td>
<td width="50%" valign="top">

**New assessment.** A five-step intake that can start from real dataset rows. Category fields only offer values the serving model's encoder knows, and derived ratios update as you type.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/assess-dark.png" />
  <img alt="Five-step assessment form, started from a synthetic sample, with live application summary" src="docs/images/assess-light.png" width="100%" />
</picture>

</td>
</tr>
</table>

### Cases (audit ledger)
Every recorded assessment, newest first. The PD histogram colors each case by its *recorded* decision; it never re-applies today's policy to old cases. The ledger is append-only: a database trigger rejects any `UPDATE` or `DELETE` of an audit row, and the foreign keys from reviews, counteroffers, letters and shadow scores use `ON DELETE RESTRICT`, so a case cannot be removed or rewritten. Cases from the guided tour are stored with `source='tour'` and left out of the history list, counts, review queue and monitoring unless asked for.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/cases-dark.png" />
  <img alt="Cases ledger with decision totals, PD histogram, and per-row PD meters" src="docs/images/cases-light.png" width="100%" />
</picture>

### Model & system
The champion bundle, SHA-256 hashes of every artifact, the served policy, an on-demand readiness check, and what the system does not claim.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/model-dark.png" />
  <img alt="Model and system page with champion bundle, artifact hashes, policy table, and readiness check" src="docs/images/model-light.png" width="100%" />
</picture>

### Champion vs challenger
The shadow challenger's held-out test metrics beside the champion's, its promotion gates, live decision agreement and the recent disagreements.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/challenger-dark.png" />
  <img alt="Champion vs challenger page: test ROC-AUC 0.681 to 0.731, metrics table with and without credit history, five passed promotion gates" src="docs/images/challenger-light.png" width="100%" />
</picture>

The workbench also has a **Review queue** (manual-review cases oldest first, with each case's data check and recent reviewer decisions), a **Monitoring** page (drift of recent assessments against the reference population), a **Guided tour** (`/tour`, two minutes through one declined case), and a **Champion vs challenger** page (the shadow model's offline evidence, live agreement and disagreements). Each case shows its out-of-distribution check, the challenger's shadow score, the principal reasons a decline would state, and the reviewer's decision.

The workbench also includes a **scenario lab** for what-if simulation and counterfactual search. Scenarios are never written to the audit ledger. Frontend design rules and screen details are in [`frontend/README.md`](frontend/README.md).

---

## Features

**Modeling and calibration**
- Leakage review of every feature for availability at origination ([`docs/leakage_analysis.md`](docs/leakage_analysis.md)).
- Stratified 70 / 15 / 15 split of 307,511 Home Credit applications; 55 model features, including 6 engineered ratios.
- Logistic-regression baseline against XGBoost, chosen by a pre-declared selection rule.
- Platt calibration fit on the validation split only, then checked on the untouched test split.

**Challenger model and shadow mode**
- **A stronger model**: `challenger-v2.0.0` adds 15 credit-history summaries to the application features (bureau loans and overdue amounts, previous applications and refusals, late and short instalment payments, card utilisation).
  - On the same held-out test set, ROC-AUC rises from 0.681 to 0.731 and PR-AUC from 0.161 to 0.207, with calibration intact (ECE 0.0032). See [Results](#challenger-credit-history-and-monotonic-constraints).
  - History is aggregated time-safely: only records dated before the application are used ([`src/history.py`](src/history.py)).
  - "No records on file" (zero counts) is kept distinct from "not provided" (unknown). 20% of training rows have their history masked, so the model also scores applications sent without it.
  - **Monotonic constraints** on 11 inputs: worse repayment history can never lower the PD, and longer employment can never raise it. They cost 0.0014 validation AUC.
- **Champion–challenger shadow mode**: every recorded assessment is also scored by the challenger and stored beside it (`shadow_scores`).
  - The challenger runs after the champion's audit record is committed, in its own transaction. A challenger failure is logged and never changes the response or the decision.
  - It adds about 10 ms to `/assess` (p50, measured over 100 requests).
  - `GET /mlops/shadow/summary` reports the decision agreement matrix, PD differences, recent disagreements, and realized AUC and Brier for both models once outcomes mature.
- **Credit history is sent with the application**, as optional summary fields, the way a lender's system would pass a bureau summary. The intake form has an optional credit-history step.
- **Versioned feature pipelines**: each bundle records its `feature_pipeline_version` (`features_v1.0.0` or `features_v2.0.0`), and scoring dispatches on it. The champion and its hash are unchanged.
- **Promotion is a setting**: `CHAMPION_BUNDLE_DIR` chooses the serving bundle. Each case records the bundle that decided it, and removing the setting rolls back.

**AI features (Gemini free tier or Claude)**
- **Project guide** (`/guide`): a chat page where visitors ask how the engine works and get short, plain-language answers written by AI from the project's own documents (README, model card, policy, fairness and robustness reports, and more).
  - With Gemini, each question sends only the most relevant document sections, picked by a small keyword search over the 20 documents (~4k tokens instead of ~52k). Answers take a few seconds.
  - Answers to opening questions are stored in the database (`guide_answers`). Asking the same question again, regardless of case or punctuation, returns the saved answer instantly with no AI call, until the documents change.
- **Applicant letters** on declined or counteroffered cases: a plain-language letter that explains each stated principal reason and presents any issued counteroffer.
  - The AI only writes the wording, through structured output. The server inserts the official reason statements and every amount itself.
  - The server rejects any draft that adds numbers or changes the reasons, and the AI never sees the PD or personal details.
  - If the AI is unavailable, a limit is reached or a draft fails validation, the standard template is used. Each letter is recorded with the case, marked AI-worded or template.
- **Describe the applicant** (New assessment): type a few sentences instead of filling every field, and the form is filled from what the text states.
  - The AI only extracts. For each fact it must quote the exact words from the text; the server keeps a value only if those words are in the text, the number can be read from them, the category is one the serving model knows, and the value passes the same limits as `/assess`. Unit conversions (monthly to annual income, years to days) happen on the server, not in the model.
  - Anything the text doesn't state is left empty (income, loan amount and the other required fields are flagged) or shown as the API's standard default, and the result says which. Age, gender, marital status and similar are reported as "mentioned but not used", never filled.
  - It records nothing and the text isn't stored. The person reviews the form and submits it exactly as before. It has its own rate limit (`AI_FILL_RATE`, default 10 per 10 minutes per visitor).
- **Providers:** Gemini (free tier, via `GEMINI_API_KEY`). Each free model allows only a small number of requests a day (`gemini-3.8-flash`: 20), so requests move down a chain of five free models when one is out of quota or busy. Answers to opening questions are cached for a day.
  - The alternative is Claude (`claude-opus-5-5`, via `ANTHROPIC_API_KEY`). The provider is chosen by whichever key is set; `AI_PROVIDER` decides if both are.
  - Claude answers with native document citations.
  - Gemini returns quotes, and the server keeps only quotes found word for word in the named document.
  - The letter checks are the same for both.
- **Guard rails:** server-side refusal fallbacks on Claude, per-visitor rate limits, and a daily spending cap (`AI_DAILY_BUDGET_USD`; the Gemini free tier counts as zero). Without a key the guide says it is off and letters use the template. Neither feature can change a PD or a decision. Note that Google may use Gemini free-tier inputs to improve its products; here those inputs are the project documents and synthetic applicants.

**Explainability**
- Exact per-applicant TreeSHAP attributions.
- A reason-code engine that turns attributions into adverse and protective factors in non-causal language ("contributed to higher predicted risk", never "caused").
- **Principal reasons** for declines: attributions are grouped by applicant characteristic and mapped to a fixed list of up to four statements. Factors that must not be stated (application timing, unlabelled document flags, region, household composition) are excluded with a written rationale, and the exclusions are shown to the reviewer.

**Decisioning**
- A versioned `DecisionPolicy` (`illustrative_policy_v2`): approve below 10% PD, manual review from 10% to below 20%, reject at 20% and above.
- What-if simulation and a deterministic counterfactual search over actionable loan terms only. Demographic fields are never changed.
- **Manual-review workflow**: underwriters record a final decision, reason and note beside the immutable model assessment. Overrides of automatic decisions are classified as low-side or high-side, and the override rate is tracked.

**Pricing and counteroffers**
- **Counteroffers** turn a declined or referred application into terms the policy would approve.
  - Only the loan amount (down to 40% of the request) and the term change. Income, employment and every other input stay as submitted.
  - Each offer is priced, kept only within the range of loans the model has seen, and carries the data check.
  - An underwriter can issue one offer per case into the audit ledger. The server re-prices it before recording, and the original assessment is unchanged.
- **Risk-based pricing**: a break-even and a suggested rate per application.
  - Each rate is scored at the monthly payment it implies, so the PD behind a quote matches its price.
  - Loan economics: expected profit = (1 − PD) × interest − PD × LGD × amount − carrying cost.
  - The assumptions are a versioned, illustrative `PricingPolicy` (`illustrative_pricing_v1`).
- **Pricing & profit page**: change the loan economics and backtest every approval cutoff on the 46,127 held-out applications, valued by their observed outcomes.
  - The most profitable cutoff is marked; with the default assumptions it is 12.25% against the 10% policy cutoff.
  - A rate ladder shows the rate each PD level needs.
  - Figures are illustrative estimates, and amounts carry no currency.

**Governance and safety**
- Every `/assess` call is written to PostgreSQL with the input snapshot, PD, decision, reason codes, and bundle hash. If the write fails, the API returns **503** and no decision is issued.
- An advisory out-of-distribution check (quantile envelopes and Isolation Forest) runs on every recorded assessment and is stored with it: 1.35% false-positive rate on test data. It never changes the PD or the decision.
- **PD range and band-ambiguity flag**: every recorded assessment also stores how sure its decision is, as a plausible PD range and a flag for cases that could land in a different policy band. The range combines a Venn-Abers calibration interval (fitted on the validation split) with a batched re-score at ±1% on income, credit amount, annuity and goods price. It is advisory: the PD, risk category and decision are unchanged, a failure to compute it never blocks scoring, and it is bound to the champion's bundle hash (see [Results](#pd-range-and-band-ambiguity)). The case page draws the range on the policy bands, the review queue can filter to near-threshold cases, and monitoring tracks the share of them.
- **Live monitoring**: input and prediction PSI for recent recorded assessments against a stored reference profile of the held-out benchmark, decision mix, OOD flag rate, and realized performance once outcomes mature.
- A fairness audit across 8 dimensions with sample-size guards, bootstrap confidence intervals, and four-fifths-rule *screening*.

**MLOps**
- Self-contained model bundles with non-circular SHA-256 manifests. Tampering raises `ModelIntegrityError`.
- A PostgreSQL model registry with a single-active-champion rule, promotion, rollback, and lifecycle events.
- Five promotion gates (schema, discrimination, calibration, robustness, fairness) run against the held-out benchmark. The benchmark is rebuilt locally from the competition data (`scripts/build_benchmark.py`), and each bundle carries its recorded gate results, which CI checks against the bundle hash.
- Delayed-outcome tracking for realized calibration drift once loans mature.

---

## Architecture

```mermaid
flowchart LR
    UI["React 19 workbench<br/>(Vite)"] -->|JSON over HTTP| API["FastAPI<br/>backend/"]

    subgraph Engine["Decision pipeline (src/)"]
        direction LR
        V[Validation] --> F[Feature build<br/>6 ratios] --> P[Preprocessor] --> M[XGBoost] --> C[Platt calibrator]
        C --> D[DecisionPolicy]
        M --> S[TreeSHAP] --> R[Reason codes]
        V -.-> O[OOD check<br/>advisory]
    end

    API --> Engine
    B[("Model bundle<br/>champion-v1.0.0<br/>SHA-256 verified")] --> Engine
    API --> DB[("PostgreSQL 16<br/>audit · reviews · registry · outcomes")]
    API -.->|after the audit commit| SH["Shadow scoring<br/>challenger-v2.0.0<br/>+ credit history"]
    SH -.-> DB
```

- **Serving:** `src/predict.py` loads the hash-verified bundle in `models/bundles/champion-v1.0.0/`, or the bundle named by `CHAMPION_BUNDLE_DIR`. It falls back to the loose artifacts in `models/` only if no bundle is present, and never when a bundle is configured.
- **Shadow:** `backend/shadow.py` scores the challenger (`CHALLENGER_BUNDLE_DIR`, default `models/bundles/challenger-v2.0.0`) after each recorded assessment. `ENABLE_SHADOW=0` turns it off.
- **Persistence:** SQLAlchemy 2.0 with Alembic migrations. Nine tables: `assessment_audit`, `review_decisions`, `counteroffers`, `shadow_scores`, `decision_letters`, `guide_answers`, `model_registry`, `model_lifecycle_events`, `loan_outcomes`.
- **AI:** `backend/ai.py` calls Gemini (Google GenAI SDK) or Claude (Anthropic SDK) for the project guide, letter wording and the describe-the-applicant form fill. Configure it with `GEMINI_API_KEY` or `ANTHROPIC_API_KEY` (in `.env` locally, a secret in Render), plus optional `AI_PROVIDER`, `AI_MODEL`, `AI_DAILY_BUDGET_USD`, `AI_GUIDE_RATE`, `AI_LETTER_RATE` and `AI_FILL_RATE`. The rate limits and budget are kept in memory and reset when the API restarts.
- **Isolation:** `/assess/simulate` and `/assess/counterfactual` run the same pipeline in memory and never write audit records.

### In production

```mermaid
flowchart LR
    Dev(["Push to main"]) --> GH["GitHub<br/>sanjay7978/credit-risk-engine"]
    GH -->|every push and PR| CI["GitHub Actions<br/>pytest · oxlint · Vitest · build"]
    GH -->|auto-deploy, render.yaml| Render

    subgraph Render["Render"]
        direction LR
        Web["credit-risk-web<br/>static site · CDN"] -->|HTTPS · CORS-allowed origin| Api["credit-risk-api<br/>Docker · FastAPI<br/>runs migrations on start"]
        Api --> Db[("credit-risk-db<br/>PostgreSQL")]
    end

    User(["Browser"]) --> Web
```

Each push to `main` runs CI and also redeploys on Render: the site is rebuilt with the API's address, and the API image bakes in the hash-verified model bundle. See [Deploy](#deploy).

---

## Quickstart

**Prerequisites:** Python 3.12+, Docker, Node.js 20+.

**1. Install Python dependencies**

```bash
git clone https://github.com/sanjay7978/credit-risk-engine.git && cd credit-risk-engine
```

```bash
python3 -m venv .venv && source .venv/bin/activate
```

```bash
pip install -r requirements.txt -r backend/requirements.txt
```

**2. Start PostgreSQL and apply migrations**

```bash
cp .env.example .env
```

```bash
docker compose up -d
```

```bash
PYTHONPATH=. python -m alembic upgrade head
```

> [!NOTE]
> Docker publishes Postgres on host port **5433**, and `.env.example` points `DATABASE_URL` there. Without a `.env`, `backend/database.py` falls back to port 5432.

**3. Run the API**

```bash
PYTHONPATH=. python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Interactive docs: <http://127.0.0.1:8000/docs> · Readiness: <http://127.0.0.1:8000/readiness>

**4. Run the workbench**

```bash
cd frontend && npm ci && npm run dev
```

Open <http://localhost:5173>.

The trained models, both bundles and aggregate reports are committed, so you don't need the dataset to run the app or the tests.

**Data and the competition rules.** The models are trained on the [Home Credit Default Risk](https://www.kaggle.com/competitions/home-credit-default-risk/data) competition data. The rules allow competition use only and forbid redistribution, so this repository contains **no rows of it**:
- The three samples on the intake form and `/presets` are synthetic applicants with invented values.
- Tests use synthetic applications (`tests/synthetic.py`).
- Only models and aggregates are committed: metrics, decile cut points, binned backtests and gate results.

To retrain or re-run the gates, accept the rules on Kaggle and put the download (`home-credit-default-risk.zip`) in `data/raw/`, which is gitignored. Then:

```bash
PYTHONPATH=. python scripts/build_benchmark.py      # rebuild the held-out benchmark (verified against the committed results)
```

```bash
PYTHONPATH=. python scripts/promote_model.py evaluate --bundle-path models/bundles/champion-v1.0.0 --write-summary
```

`PYTHONPATH=. python -m src.train` retrains the champion, and `scripts/train_challenger.py` retrains the challenger.

---

## Deploy

The repo deploys to [Render](https://render.com) from one blueprint, [`render.yaml`](render.yaml). It sets up three services:

| Service | What it is |
|---|---|
| `credit-risk-db` | PostgreSQL for the audit ledger |
| `credit-risk-api` | The decision engine, built from the [`Dockerfile`](Dockerfile). It applies the Alembic migrations on start, then serves on Render's port. |
| `credit-risk-web` | The React site as a static site, built with the API's address. Client-side routes rewrite to `index.html`. |

To deploy:
1. In the Render dashboard, choose **New → Blueprint** and connect this GitHub repository.
2. Apply the blueprint. Render creates the database and both services, and wires them together:
   - `DATABASE_URL` comes from the database.
   - `VITE_API_BASE_URL` points the site at the API.
   - `CORS_ORIGINS` lets only the site call the API from a browser.
3. Open the `credit-risk-web` URL. Every push to `main` redeploys.

The free plans are fine for trying it out, with two limits:
- The API sleeps after about 15 minutes idle, so the first request then takes up to a minute.
- A free database expires after 30 days.

Change `plan` in `render.yaml` to a paid plan to keep it always on.

### Configuration

All settings are environment variables. Only `DATABASE_URL` is required; the rest have defaults. Locally they go in `.env` (see `.env.example`); on Render, `render.yaml` sets them.

| Variable | Default | Effect |
|---|---|---|
| `DATABASE_URL` | local Postgres | Database connection; plain `postgres://` URLs are switched to the psycopg 3 driver |
| `DB_POOL_SIZE`, `DB_MAX_OVERFLOW` | `5`, `5` | Connection pool size; raise only on a bigger database plan |
| `CORS_ORIGINS` | local dev origins | Comma-separated browser origins allowed to call the API |
| `LOG_FORMAT` | `json` | `json` for one JSON object per log line, `text` for plain lines; both carry the request ID |
| `CHAMPION_BUNDLE_DIR` | `models/bundles/champion-v1.0.0` | The bundle that serves; changing it takes a restart |
| `ALLOW_LEGACY_ARTIFACTS` | unset | `1` lets the API fall back to the loose, unverified artifacts in `models/` when a bundle fails to load; otherwise it fails closed |
| `RATE_LIMIT_WRITE` | `20/60` | Ledger writes per client IP, as `<count>/<seconds>` |
| `RATE_LIMIT_HEAVY` | `10/60` | Risk map, counteroffer search and counterfactual search |
| `RATE_LIMIT_LIGHT` | `60/60` | Price quotes and what-if simulation |
| `RATE_LIMIT_ENABLED` | `1` | `0` turns the limits off |
| `CLIENT_IP_HEADER` | `cf-connecting-ip` | Header the trusted edge sets to the real client IP; it must be one the edge overwrites |
| `BATCH_MAX_APPLICANTS` | `25` | Most applicants in one `POST /assess/batch` |
| `ADMIN_TOKEN` | unset | Token for the `/mlops` write routes, sent as `X-Admin-Token`; unset keeps them disabled (503) |

The AI, shadow and uncertainty settings are described under Architecture notes above.

The API image installs only the runtime packages: the notebook and test tools in `requirements.txt` are left out. It works with any host that runs a container and supplies `DATABASE_URL` and `PORT`. Plain `postgres://` / `postgresql://` URLs are switched to the psycopg 3 driver automatically.

---

## API

| Method | Path | Purpose | Writes audit record |
|---|---|---|:---:|
| `GET` | `/liveness` | Process is alive | — |
| `GET` | `/readiness` | Database connected and champion bundle passes hash verification | — |
| `GET` | `/health` | Backward-compatible health alias | — |
| `GET` | `/presets` | Three synthetic sample applicants (invented values, not dataset rows) | — |
| `GET` | `/policy` | The decision policy in force: version, thresholds and hard rules | — |
| `POST` | `/assess` | Score, explain, decide, and record one application; optional credit-history fields are scored by the shadow challenger. `?source=tour` marks the guided-tour case, which is kept out of the aggregates | ✅ |
| `POST` | `/assess/batch` | Score up to `BATCH_MAX_APPLICANTS` (default 25) applications; one that fails is reported in `failures` and the rest are recorded | ✅ |
| `POST` | `/assess/simulate` | What-if: score modified inputs against the original | — |
| `POST` | `/assess/counterfactual` | Search minimal actionable changes to reach a target decision | — |
| `POST` | `/assess/price` | Break-even and suggested rate at the requested (or given) amount and term | — |
| `POST` | `/assess/counteroffers` | Priced terms the policy would approve, changing only amount and term | — |
| `GET` | `/pricing/policy` | The served (illustrative) pricing assumptions | — |
| `POST` | `/history/{id}/counteroffer` | Issue a counteroffer on a declined or referred case (re-priced server-side; one per case; 409 if already issued) | counteroffer |
| `GET` | `/history` | Paginated ledger, filterable by `decision`, `risk_category`, `review_status` (`pending` / `reviewed`) and `ambiguous=true` (PD range crossed a threshold); `sort=oldest` for the queue; `q` finds cases whose ID starts with the given text; `include_demo=true` also lists the guided-tour cases | — |
| `GET` | `/history/{id}` | Full audit snapshot for one assessment, including its OOD check, principal reasons, review and counteroffer | — |
| `POST` | `/history/{id}/review` | Record the underwriter's decision (one per case; 409 if already reviewed) | review |
| `GET` | `/reviews/summary` | Queue size, resolutions, overrides and override rate | — |
| `GET` | `/reviews` | Most recent reviewer decisions | — |
| `GET` | `/monitoring/summary` | Input and prediction drift of recent assessments, OOD rate, share near a policy threshold, realized performance | — |
| `GET` | `/ai/status` | Whether the AI features are on, the model, today's estimated spend, and the guide's suggested questions | — |
| `POST` | `/ai/fill-form` | Read a plain-text description of an applicant into New-assessment form fields (verified server-side; nothing recorded or stored; rate-limited) | — |
| `POST` | `/ai/guide` | Ask the project guide; answers come from the project documents (rate-limited). Answers to opening questions are saved and reused for repeats (`saved: true`). | guide answer |
| `POST` | `/history/{id}/letter` | Draft the applicant letter for a declined or counteroffered case (AI wording, validated, or the template) | letter |
| `GET` | `/mlops/champion` | Active champion metadata | — |
| `GET` | `/mlops/shadow/summary` | Champion vs shadow challenger: offline test metrics, gates, live agreement, disagreements, realized performance (`window` = recent cases) | — |
| `GET` | `/mlops/models` | Registered models in every lifecycle state | — |
| `POST` | `/mlops/promote` | Registry bookkeeping: record a candidate as the registry champion. Needs `X-Admin-Token`; does not change what serves | registry |
| `POST` | `/mlops/rollback` | Registry bookkeeping: roll the registry champion back. Needs `X-Admin-Token`; does not change what serves | registry |
| `POST` | `/mlops/outcomes` | Record a realized loan outcome. Needs `X-Admin-Token` | outcomes |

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

The full reference is in [`docs/api.md`](docs/api.md).

---

## Results

All figures come from files in [`reports/`](reports/). The held-out test split has 46,127 applications with an 8.07% default rate. It was not used for training, tuning, or fitting the calibrator.

### Discrimination

| Model | Split | ROC-AUC | PR-AUC | KS |
|---|---|---:|---:|---:|
| Logistic regression (baseline) | Test | 0.6570 | 0.1405 | 0.2364 |
| **XGBoost (selected)** | **Test** | **0.6813** | **0.1607** | **0.2636** |

### Calibration

| Split | Raw Brier | Calibrated Brier | Improvement |
|---|---:|---:|---:|
| Validation (calibrator fit) | 0.2188 | 0.0711 | −67.5% |
| **Test (untouched)** | **0.2186** | **0.0716** | **−67.2%** |

Expected calibration error on test is 0.0037. Mean calibrated PD (8.02%) is within 0.05 points of the observed default rate (8.07%). Platt scaling is monotonic, so ROC-AUC and PR-AUC don't change.

<p align="center">
  <img src="reports/validation/test_calibration_curve.png" alt="Reliability curve on the untouched test split" width="48%" />
  <img src="reports/calibration_shap/xgboost_shap_summary.png" alt="Global TreeSHAP summary" width="48%" />
</p>

### Challenger: credit history and monotonic constraints

The challenger was trained on the same split and seed as the champion and is evaluated on the same 46,127 test applications ([report](reports/challenger/REPORT.md)).

| Model | ROC-AUC | PR-AUC | KS | Brier | ECE | Mean PD |
|---|---:|---:|---:|---:|---:|---:|
| Champion v1 (application only) | 0.6813 | 0.1607 | 0.2636 | 0.0716 | 0.0037 | 8.02% |
| **Challenger v2, with credit history** | **0.7311** | **0.2068** | **0.3374** | **0.0695** | **0.0032** | **8.01%** |
| Challenger v2, history not provided | 0.6795 | 0.1610 | 0.2639 | 0.0716 | 0.0047 | 8.31% |

- The observed default rate is 8.07%.
- Without history, the challenger performs about as well as the champion, so an application sent without it is not penalised.
- On the 39,554 test applicants with a credit-bureau record, ROC-AUC is 0.677 for the champion and 0.730 for the challenger.
- The challenger passes all five promotion gates on a held-out benchmark that includes credit history. That benchmark is built locally and not committed; the gate results ship in the bundle.
- It is **not promoted**: it runs in shadow until live agreement and realized outcomes support a switch.

### PD range and band ambiguity
Each recorded assessment carries a plausible PD range and a flag for cases whose range crosses a policy threshold ([report](reports/uncertainty/UNCERTAINTY_REPORT.md), built from the untouched test split). The range is advisory and never changes the decision.

| Measure | Result |
|---|---|
| Test applications flagged as band-ambiguous | 12.1% (approve 2.8%, manual review 35.7%, reject 52.1%) |
| Median width: calibration interval / input sensitivity | 0.06% / 0.71% |
| Decision changes under ±5% on employment length (an input the flag never moves) | 6.1% of flagged cases vs 0.70% of unflagged |
| Served Platt PD vs the isotonic (Venn-Abers) estimate | 0.40% apart on average |
| Added cost per `/assess` | about 5.5 ms at p50 |

- The calibration interval alone is very narrow with 46k validation rows, so most of the range comes from input sensitivity.
- At ±1% on the reported amounts, about a third of manual-review cases and half of rejects are within reach of a neighbouring band. A flagged approval is the unusual case; a flagged manual-review case is common.
- It covers the calibration and small errors in four amounts, not risk the model cannot see. The profile is bound to the champion's bundle hash and is rebuilt with `scripts/build_uncertainty.py`; the challenger has no range yet.

### Policy outcomes (validation split)

| Band | Share of applicants | Observed default rate |
|---|---:|---:|
| Approve · PD < 10% | 73.5% | 5.39% |
| Manual review · 10% ≤ PD < 20% | 22.0% | 13.45% |
| Reject · PD ≥ 20% | 4.5% | 25.63% |

Default rates rise steadily across the bands.

<details>
<summary><b>Robustness, drift, and fairness</b></summary>

- **Input robustness:** 23/23 boundary and fail-closed checks pass. For ±1% perturbations of actionable inputs, median ΔPD is 0.000 and P95 ΔPD is 0.007 ([report](reports/robustness/ROBUSTNESS_REPORT.md)).
- **Decision-boundary sensitivity:** of the sampled applicants within ±1 point of a threshold (18 near 10%, 4 near 20%), ±1% input perturbations changed the decision in 2.78% and 4.17% of evaluations.
- **OOD safeguard:** 1.35% false-positive rate on test data, and 100% recall on extreme synthetic outliers. It is advisory and never changes the PD.
- **Drift:** prediction PSI between validation and test is 0.0002 (stable). A simulated stress batch (−25% income, +30% credit) gives PSI 0.59 and is flagged.
- **Fairness screening** on the test split ([report](reports/fairness/FAIRNESS_REPORT.md)): of 41 cohorts across 8 dimensions, 13 pass, 3 trigger warnings, 21 are flagged for investigation, and 4 are too small to assess. Applicants under 25 have an approval-rate ratio of 0.66 against the 35–49 reference, below the four-fifths screening level. Their observed default rate is also higher (12.2% against 8.1%). Age and gender are not model inputs. These are screening results for review, not findings of discrimination or proof of fairness.

</details>

---

## Testing and CI

| Suite | Command | Result |
|---|---|---|
| Backend (ML, API, database, MLOps, AI) | `PYTHONPATH=. python -m pytest` | **435 passed** |
| Frontend components, pages and logic (Vitest) | `cd frontend && npx vitest run` | **197 passed** |
| Frontend contract tests (node:test) | `cd frontend && node --test tests/applicantInputs.test.js` | **17 passed** |

`npm test` in `frontend/` runs both frontend suites. The API and database tests need Postgres running (step 2 of the quickstart) and `httpx` (`pip install httpx`). They run against a separate `<database>_test` database (created and migrated automatically; override with `TEST_DATABASE_URL`), so they never touch the workbench's audit ledger.

[GitHub Actions](.github/workflows/ci.yml) runs every push and pull request to `main`. It verifies both bundles' hashes, dry-runs them, and checks their recorded gate results. It then runs the backend suite against a Postgres 16 service on Python 3.12, followed by oxlint, both frontend suites, and a production build on Node 20. No competition data or API key is needed: tests use synthetic applications (`tests/synthetic.py`) and fake Claude and Gemini clients. A separate job scores the AI guide's retrieval on a 44-question eval set and fails below documented floors ([`evals/`](evals/README.md)).

---

## Project structure

```text
credit-risk-engine/
├── backend/            FastAPI app, Pydantic schemas, SQLAlchemy models, shadow scoring, presets
├── src/                The decision pipeline
│   ├── features.py       leakage-safe features and ratios; versioned pipelines
│   ├── history.py        time-safe credit-history summaries (challenger)
│   ├── train.py          baseline and XGBoost training
│   ├── calibration.py    Platt scaling
│   ├── explain.py        TreeSHAP
│   ├── reason_codes.py   non-causal reason codes
│   ├── decision.py       versioned DecisionPolicy
│   ├── predict.py        assess_applicant(), bundle loading
│   ├── counterfactual.py what-if and counterfactual search
│   ├── ood.py            out-of-distribution safeguard
│   ├── monitoring.py     PSI drift
│   ├── fairness.py       fairness audit engine
│   ├── robustness.py     robustness evaluation
│   └── mlops/            bundles, registry, promotion gates, outcomes
├── frontend/           React 19 + Vite workbench (see frontend/README.md)
├── models/             trained artifacts, bundles/champion-v1.0.0 and bundles/challenger-v2.0.0
├── alembic/            database migrations
├── scripts/            evaluation, fairness, robustness and promotion CLIs
├── reports/            generated metrics, plots and governance reports
├── notebooks/          exploration, training, calibration, SHAP
├── data/evaluation/    held-out benchmark, rebuilt locally and not committed (see its README)
├── tests/              backend test suite
└── docs/               technical and governance documentation
```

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
PYTHONPATH=. python scripts/build_pricing_backtest.py        # rebuild the Pricing & profit page's cutoff backtest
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

---

## Documentation

| Topic | Document |
|---|---|
| Problem framing and target | [`problem_definition.md`](docs/problem_definition.md) |
| Data dictionary | [`data_dictionary.md`](docs/data_dictionary.md) |
| Leakage review | [`leakage_analysis.md`](docs/leakage_analysis.md) |
| Modeling strategy and model selection | [`modeling_strategy.md`](docs/modeling_strategy.md) |
| Calibration | [`calibration.md`](docs/calibration.md) |
| Explainability and reason codes | [`explainability.md`](docs/explainability.md) |
| Decision engine design | [`decision_engine.md`](docs/decision_engine.md) |
| Threshold and policy analysis | [`decision_policy.md`](docs/decision_policy.md) |
| Error analysis | [`error_analysis.md`](docs/error_analysis.md) |
| AI guide evaluation (retrieval and answers) | [`evals/README.md`](evals/README.md) |
| Robustness and OOD | [`robustness.md`](docs/robustness.md) |
| MLOps lifecycle | [`mlops_lifecycle.md`](docs/mlops_lifecycle.md) |
| Model card | [`model_card.md`](docs/model_card.md) |
| API reference | [`api.md`](docs/api.md) |
| Full project state audit | [`PROJECT_STATE.md`](docs/PROJECT_STATE.md) |
| Frontend | [`frontend/README.md`](frontend/README.md) |

<details>
<summary><b>Project history by phase</b></summary>

| Phase | Delivered |
|---|---|
| 1 | Leakage review, stratified split, baseline vs XGBoost, held-out evaluation |
| 2A | Platt calibration on validation (Brier 0.219 → 0.071) |
| 2B | TreeSHAP, reason codes, versioned decision policy, `assess_applicant()` |
| 3 | FastAPI service, real-row presets, first React dashboard |
| 4 | Untouched-test calibration, threshold sweep, error analysis, PSI monitoring |
| 5 | PostgreSQL audit ledger, Alembic, 503 fail-safe, history and batch APIs, model card |
| 6 | What-if simulation and counterfactual search, isolated from the ledger |
| 7 | Robustness suite, edge-case benchmarks, dual-layer OOD safeguard |
| 8 | Fairness audit across 8 dimensions with guards and bootstrap CIs |
| 9 | Model bundles, registry, promotion gates, rollback, outcome tracking |
| UI | Analyst workbench, design system, landing and overview pages |

</details>

---

## Limitations and responsible use

> [!WARNING]
> This is a portfolio and research project, not a production lending system.

- **Illustrative policy.** The 10% and 20% thresholds and the cost assumptions are project settings, not an approved credit policy.
- **Proxy data.** Home Credit Default Risk is a public dataset. It is not bureau data (FICO, CIBIL, Experian) or any lender's records, and amounts have no currency.
- **Non-causal explanations.** SHAP describes the model's behavior. It does not identify causes, and reason codes have not been reviewed as adverse-action notices.
- **Calibration scope.** Calibration holds on held-out data from the same period. It is not protected against economic regime shifts.
- **Drift is not performance.** PSI detects distribution shift. Measuring real performance needs matured loan outcomes.
- **Fairness screening only.** Four-fifths-rule ratios are internal screening heuristics, not ECOA / Regulation B compliance findings.
- **Limited authentication.** The `/mlops/promote`, `/mlops/rollback` and `/mlops/outcomes` routes need the `X-Admin-Token` header (`ADMIN_TOKEN`), but the rest of the API is open: reviewer names on `/history/{id}/review` are self-declared and the rate limits are per client IP. Add real authentication before exposing the API beyond a demo. Promote and rollback only update the registry; the serving model changes through `CHAMPION_BUNDLE_DIR` and a restart.

---

<div align="center">

Built by **R. Sanjay** · Dataset: [Home Credit Default Risk](https://www.kaggle.com/competitions/home-credit-default-risk) (Kaggle)

</div>
