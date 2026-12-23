# Credit Risk Engine API Documentation

The API provides a RESTful interface for the **Explainable Credit Risk & Loan Default Decision Engine**, connecting client applications to the trained, calibrated, and explainable ML decision pipeline.

```text
HTTP Client (React UI / cURL)
        |
        v
FastAPI Backend (backend/main.py; routes in backend/routers/)
        |  Pydantic Validation (backend/schemas.py)
        v
Prediction Interface: assess_applicant() (src/predict.py)
        |
        +---> Preprocessing & Candidate XGBoost (Raw Score)
        +---> Platt Calibrator (Calibrated Probability of Default)
        +---> TreeSHAP Explainer (Local Feature Attributions)
        +---> Reason Code Layer (Human-Readable Explanations)
        +---> Decision Policy (Risk Category & Lending Action)
        |
        v
JSON Assessment Response
```

---

## 1. Base URL & Ports

* Default Local API Address: `http://localhost:8000`
* Interactive OpenAPI Documentation: `http://localhost:8000/docs`
* ReDoc Documentation: `http://localhost:8000/redoc`

---

## 2. Endpoints

### 2.1 Health Check

Verifies that the API service is alive and accessible.

* **Endpoint:** `GET /health`
* **Response Status:** `200 OK`
* **Response Body:**
  ```json
  {
    "status": "ok"
  }
  ```

---

### 2.2 Applicant Presets

Returns three synthetic sample applicants (invented values, not rows from the Home Credit data) representing distinct risk profiles. They are kept identical to the workbench's samples in `frontend/src/presets.js`.

* **Endpoint:** `GET /presets`
* **Response Status:** `200 OK`
* **Available Presets:**
  * `low_risk`: Row 1 (low default likelihood $\approx 4.45\%$ PD $\to$ `APPROVE`)
  * `medium_risk`: Row 0 (moderate default likelihood $\approx 15.43\%$ PD $\to$ `MANUAL_REVIEW`)
  * `high_risk`: Row 16 (high default likelihood $\approx 24.22\%$ PD $\to$ `REJECT`)

---

### 2.3 Decision policy

* **Endpoint:** `GET /policy`
* **Response Status:** `200 OK`
* Returns the policy `/assess` applies: `policy_version` (`illustrative_policy_v2`), the `thresholds` (`approve_threshold`, `review_threshold`), the `hard_rules` (`min_annual_income`, `max_credit_to_income`, `max_annuity_to_income`, `max_credit_amount`) and a `disclaimer`. The workbench draws its policy bands from this response.

### 2.4 Assess Applicant

Evaluates an applicant's raw application-time information, generating a calibrated Probability of Default (PD), risk category, illustrative lending decision, and non-causal adverse action reason codes.

* **Endpoint:** `POST /assess`
* **Request Content-Type:** `application/json`
* **Response Status:** `200 OK` (or `422 Unprocessable Entity` on validation failure, `429` over the rate limit, `503` if the audit record cannot be written)
* **Query parameter `source`:** `live` (default) or `tour`. `tour` marks the demo case (`/demo` and the guided tour); it is recorded, but kept out of the history list, counts, review queue and monitoring unless `GET /history?include_demo=true` is used.

#### Request Body Structure

The request payload accepts all 50 features defined in `RAW_FEATURES` plus an optional application ID:

| Field | Type | Required | Description / Constraints |
|---|---|---|---|
| `SK_ID_CURR` | `int` | Optional (default: `100000`) | Unique loan application identifier |
| `AMT_INCOME_TOTAL` | `float` | **Yes** | Total annual income ($> 0$) |
| `AMT_CREDIT` | `float` | **Yes** | Requested loan credit amount ($> 0$) |
| `AMT_ANNUITY` | `float` | Optional (`null`) | Monthly loan repayment (annuity, $\ge 0$) |
| `AMT_GOODS_PRICE` | `float` | Optional (`null`) | Price of consumer goods ($\ge 0$) |
| `NAME_CONTRACT_TYPE` | `string` | **Yes** | `"Cash loans"` or `"Revolving loans"` |
| `NAME_INCOME_TYPE` | `string` | **Yes** | `"Working"`, `"Commercial associate"`, `"Pensioner"`, etc. |
| `OCCUPATION_TYPE` | `string` | Optional (`null`) | Occupation category (e.g. `"Laborers"`, `"Core staff"`) |
| `ORGANIZATION_TYPE` | `string` | **Yes** | Employer organization category |
| `DAYS_EMPLOYED` | `float` | **Yes** | Negative days employed or `365243` sentinel |
| `CNT_CHILDREN` | `int` | Optional (default: `0`) | Number of children ($\ge 0$) |
| `CNT_FAM_MEMBERS` | `float` | Optional (default: `1.0`) | Family members count ($\ge 1.0$) |
| `FLAG_OWN_CAR` | `string` | **Yes** | `"Y"` or `"N"` |
| `OWN_CAR_AGE` | `float` | Optional (`null`) | Vehicle age in years ($\ge 0$) |
| `FLAG_OWN_REALTY` | `string` | **Yes** | `"Y"` or `"N"` |
| `NAME_HOUSING_TYPE` | `string` | **Yes** | Housing situation (e.g. `"House / apartment"`) |
| `NAME_TYPE_SUITE` | `string` | Optional (`null`) | Suite type (e.g. `"Unaccompanied"`) |
| `WEEKDAY_APPR_PROCESS_START` | `string` | **Yes** | Day application started (e.g. `"MONDAY"`) |
| `HOUR_APPR_PROCESS_START` | `int` | Optional (default: `10`) | Hour application started ($0 \le h \le 23$) |
| `REGION_POPULATION_RELATIVE` | `float` | Optional (default: `0.02`) | Population density ratio ($\ge 0$) |
| `DAYS_LAST_PHONE_CHANGE` | `float` | Optional (`null`) | Days since phone change ($\le 0$) |
| `FLAG_EMP_PHONE`, `FLAG_WORK_PHONE`, etc. | `int` | Optional (`0` or `1`) | Contact verification flags |
| `FLAG_DOCUMENT_2` through `21` | `int` | Optional (`0` or `1`) | Identity and document verification flags |
| `AMT_REQ_CREDIT_BUREAU_*` | `float` | Optional (`null`) | Bureau inquiry counts across hour, day, week, month, qtr, year |

#### Example cURL Request

```bash
curl -X POST http://localhost:8000/assess \
  -H "Content-Type: application/json" \
  -d '{
    "SK_ID_CURR": 900002,
    "NAME_CONTRACT_TYPE": "Cash loans",
    "AMT_INCOME_TOTAL": 180000.0,
    "AMT_CREDIT": 450000.0,
    "AMT_ANNUITY": 24750.0,
    "AMT_GOODS_PRICE": 405000.0,
    "NAME_INCOME_TYPE": "Working",
    "OCCUPATION_TYPE": "Laborers",
    "ORGANIZATION_TYPE": "Business Entity Type 3",
    "DAYS_EMPLOYED": -1460.0,
    "CNT_CHILDREN": 0,
    "CNT_FAM_MEMBERS": 1.0,
    "FLAG_OWN_CAR": "N",
    "OWN_CAR_AGE": null,
    "FLAG_OWN_REALTY": "Y",
    "NAME_HOUSING_TYPE": "House / apartment",
    "NAME_TYPE_SUITE": "Unaccompanied",
    "WEEKDAY_APPR_PROCESS_START": "TUESDAY",
    "HOUR_APPR_PROCESS_START": 10,
    "REGION_POPULATION_RELATIVE": 0.02,
    "FLAG_EMP_PHONE": 1,
    "FLAG_WORK_PHONE": 0,
    "FLAG_PHONE": 1,
    "FLAG_EMAIL": 0,
    "DAYS_LAST_PHONE_CHANGE": -900.0,
    "FLAG_DOCUMENT_3": 1
  }'
```

#### Example Response Body

```json
{
  "model_version": "xgboost_calibrated_v1",
  "raw_probability": 0.6297232508659363,
  "pd": 0.13995083913555276,
  "risk_category": "MEDIUM",
  "decision": "MANUAL_REVIEW",
  "reason_codes": [
    {
      "feature": "AMT_GOODS_PRICE",
      "direction": "increases_risk",
      "shap_value": 0.24317336082458496,
      "reason": "The goods price of the loan contributed to higher predicted risk."
    },
    {
      "feature": "employment_years",
      "direction": "increases_risk",
      "shap_value": 0.1303717941045761,
      "reason": "Shorter employment tenure contributed to higher predicted risk."
    },
    {
      "feature": "REGION_POPULATION_RELATIVE",
      "direction": "increases_risk",
      "shap_value": 0.1012781485915184,
      "reason": "The applicant's region population density contributed to higher predicted risk."
    },
    {
      "feature": "goods_to_credit",
      "direction": "decreases_risk",
      "shap_value": -0.14260819554328918,
      "reason": "A higher goods-to-credit ratio contributed to lower predicted risk."
    },
    {
      "feature": "FLAG_PHONE",
      "direction": "decreases_risk",
      "shap_value": -0.0689300000667572,
      "reason": "The model associated this feature with lower predicted risk."
    },
    {
      "feature": "AMT_REQ_CREDIT_BUREAU_YEAR",
      "direction": "decreases_risk",
      "shap_value": -0.06867361068725586,
      "reason": "The model associated this feature with lower predicted risk."
    }
  ],
  "policy": {
    "policy_version": "illustrative_policy_v2",
    "thresholds": {
      "approve_threshold": 0.1,
      "review_threshold": 0.2
    }
  }
}
```

### 2.5 Batch assessment, history and reviews

* `POST /assess/batch`: up to `BATCH_MAX_APPLICANTS` applicants (default 25) in one request. An applicant that cannot be assessed does not fail the batch. The response lists it in `failures` (`[{"index": 3, "message": "..."}]`, with a safe message), counts it in `total_failed`, and commits only the successful assessments.
* `GET /history`: paginated ledger. Filters: `decision`, `risk_category`, `review_status` (`pending` / `reviewed`), `ambiguous=true`, `q` (case-ID prefix), `sort` (`newest` / `oldest`). `include_demo=true` also lists the guided-tour cases (`source` `tour`), which are otherwise left out.
* `GET /history/{id}`, `POST /history/{id}/review` (one decision per case; 409 if already reviewed), `GET /reviews`, `GET /reviews/summary`.

The audit ledger is append-only. A database trigger rejects any `UPDATE` or `DELETE` of an `assessment_audit` row, and the foreign keys from reviews, counteroffers, letters and shadow scores are `ON DELETE RESTRICT`, so a recorded case cannot be rewritten or removed.

### 2.6 Pricing and counteroffers

Illustrative risk-based pricing on top of the calibrated PD (`src/pricing.py`, `src/counteroffer.py`). The model is unchanged. Each interest rate is scored at the monthly payment it implies (`AMT_ANNUITY` is the monthly payment), so the PD behind every quote matches its price.

| Endpoint | Purpose |
|---|---|
| `GET /pricing/policy` | The served assumptions (`illustrative_pricing_v1`): LGD 60%, cost of funds 9%, operating cost 3%, target margin 4% (annual, on average balance), rate cap 36%, terms 12–60 months, a minimum of 40% of the request, and a maximum amount ÷ payment of 37.8 (the 99th percentile of held-out loans). |
| `POST /assess/price` | `{applicant, amount?, months?, assumptions?}` returns the break-even quote (lowest rate with expected profit ≥ 0) and the suggested quote (lowest rate whose return reaches the target margin), each with its PD, decision, payment and expected profit. The term defaults to the one the requested payment implies at an 18% reference rate. Not recorded. |
| `POST /assess/counteroffers` | `{applicant, assumptions?}` returns `already_approved` (with the requested pricing), `offers_found` or `no_feasible_offer`. See below. Not recorded. |
| `POST /history/{id}/counteroffer` | `{amount, months, issued_by, note?}`. See below. |

**Counteroffer search**
- The search changes only the loan amount and the term; every other input stays as submitted.
- Each offer is priced at its suggested rate and kept only if all of these hold:
  - the decision is APPROVE
  - the rate is within the cap
  - the term is within the range of loans the model has seen
  - expected profit is positive
- Up to three offers are returned, closest to the requested amount first. Each carries the advisory data check.

**Issuing a counteroffer**
- The server re-prices the terms with the served assumptions, then records one immutable offer per case.
- 404: no such case. 409: an offer has already been issued.
- 422 in any of these cases:
  - the case was approved
  - the amount exceeds the request
  - the term is not offered
  - the terms don't qualify
- 503: database error.
- The assessment itself is never modified.

Loan economics (per loan of amount A over n months at annual rate r):
- payment = A·m / (1 − (1 + m)^−n), with m = r/12
- interest = n·payment − A
- carrying cost = (funding + operating) · A·(n + 1)/24
- expected profit = (1 − PD)·interest − PD·LGD·A − carrying cost

These are illustrative assumptions, not an approved pricing policy. The dataset's `TARGET` marks payment difficulties, not necessarily a final loss.

---

## 3. Error Handling & Status Codes

| HTTP Status | Condition | Example Response |
|---|---|---|
| `200 OK` | Assessment completed successfully | Full `AssessmentResponse` JSON |
| `422 Unprocessable Entity` | Schema or domain constraint validation failed | `{"detail": "Validation failed for applicant data: AMT_INCOME_TOTAL must be positive"}` |
| `429 Too Many Requests` | Rate limit reached (see below); `Retry-After` gives the seconds to wait | `{"detail": "Too many requests. Try again in about 12 seconds."}` |
| `500 Internal Server Error` | Unexpected backend or engine exception | `{"detail": "An error occurred during risk assessment. (request ID: ...)"}` |
| `503 Service Unavailable` | A database error, or the admin routes are disabled | `{"detail": "A database error occurred. Nothing was changed. Try again shortly. (request ID: ...)"}` |

Every response carries an `X-Request-ID` header, and error messages quote the same ID, so a failure can be found in the server logs.

### 3.1 Rate limits

Limits are per client IP, as `<count>/<seconds>`, kept in memory (they reset when the API restarts). `RATE_LIMIT_ENABLED=0` turns them off.

| Env var | Default | Routes |
|---|---|---|
| `RATE_LIMIT_WRITE` | `20/60` | `POST /assess`, `/assess/batch`, `/history/{id}/review`, `/history/{id}/counteroffer`, `/history/{id}/letter` |
| `RATE_LIMIT_HEAVY` | `10/60` | `POST /assess/risk-map`, `/assess/counteroffers`, `/assess/counterfactual` |
| `RATE_LIMIT_LIGHT` | `60/60` | `POST /assess/price`, `/assess/simulate` |

The client IP comes from the header named by `CLIENT_IP_HEADER` (default `cf-connecting-ip`), which must be a header the trusted edge sets and overwrites; without it the rightmost `X-Forwarded-For` entry, then the socket address, is used. The AI routes have their own limits (`AI_GUIDE_RATE`, `AI_LETTER_RATE`, `AI_FILL_RATE`).

### 3.2 Model registry routes (`/mlops`)

`POST /mlops/promote`, `/mlops/rollback` and `/mlops/outcomes` change state and need the `X-Admin-Token` header, which must equal `ADMIN_TOKEN`. Without `ADMIN_TOKEN` set they answer 503; a missing or wrong token answers 401. The read routes (`GET /mlops/champion`, `/mlops/models`, `/mlops/shadow/summary`) are open.

Promote and rollback are registry bookkeeping only: they record which bundle is the registry champion, and their response says `"serving_changed": false`. The serving model changes only through the `CHAMPION_BUNDLE_DIR` setting and a restart.

### 3.3 Other configuration

`LOG_FORMAT` (`json` or `text`), `DB_POOL_SIZE` and `DB_MAX_OVERFLOW` (connection pool), `ALLOW_LEGACY_ARTIFACTS=1` (fall back to unverified loose artifacts if a bundle fails to load), `BATCH_MAX_APPLICANTS`, `CORS_ORIGINS`. See the README's Configuration table.

---

## 4. Architectural Safeguards

1. **Prediction != Explanation != Decision:** The API computes risk, calibration, and explainability in distinct layers. Decisions are determined exclusively by calibrated PD evaluated against policy thresholds.
2. **Strictly Non-Causal Explanations:** Reason codes articulate directional feature attributions (*"contributed to higher/lower predicted risk"*), avoiding invalid causal statements.
3. **Illustrative Governance:** Decision thresholds (`0.10` and `0.20`) are illustrative demonstration settings and not regulatory lending rules.


## Describe the applicant (`POST /ai/fill-form`)

Reads a plain-text description into the fields of the New-assessment form. It scores nothing, writes nothing and stores nothing.

Request: `{"text": "..."}` (10 to 1,500 characters).

Response:

| Field | Meaning |
|---|---|
| `fields` | Verified values keyed by `ApplicantRequest` field, ready for the form (income already annual, employment already in days) |
| `evidence` | For each field, the exact words in the text it came from |
| `missing_required` | Required fields the text did not state (`NAME_CONTRACT_TYPE`, `AMT_INCOME_TOTAL`, `AMT_CREDIT`, `NAME_INCOME_TYPE`, `DAYS_EMPLOYED`) |
| `ignored` | Topics the text mentions that the model does not use (age, gender, marital status, religion, ethnicity, nationality, disability, education, region, credit history), with the words and a reason |
| `dropped` | Values the AI proposed that failed a check, with the reason |
| `notes` | Conversions made, in plain words |
| `model`, `prompt_version` | What produced the extraction |

A value is kept only when the AI also quotes the words it came from and those words appear in the text; a number must be readable from the quote; a category must be one the serving model's encoder knows; and the value must pass the `ApplicantRequest` limits. Credit-history fields are not filled.

Errors: 422 (text too short or long, or the AI declined), 429 (rate limit, `AI_FILL_RATE`), 502 (the AI service failed or replied unreadably), 503 (no AI key is set).


## PD range (`uncertainty`)

`POST /assess`, `POST /assess/batch` and `GET /history/{id}` include an advisory `uncertainty` object (null for cases recorded before it existed, or when `ENABLE_UNCERTAINTY=0`). It never changes `pd`, `risk_category` or `decision`.

| Field | Meaning |
|---|---|
| `status` | `ok`, or `unavailable` with a `reason` (no profile for the serving bundle, or the range could not be computed). An unavailable range never fails the assessment |
| `range` | `{low, high, width}`: the combined plausible PD range. It always contains the served PD |
| `calibration` | `{low, high}`: the Venn-Abers interval at this score |
| `sensitivity` | `{low, high, inputs, steps, flips}`: the PD range when income, credit amount, annuity and goods price are each moved by ±1%, and the changes (`flips`) that would put the case in another decision band |
| `band_ambiguous` | The range crosses a policy threshold (`low < t <= high`, the decision rule's own boundary) |
| `drivers` | `calibration` and/or `input_sensitivity`: which signal reaches a threshold on its own |
| `thresholds_crossed`, `decisions_reachable` | Which thresholds, and which decisions the case could receive |

`GET /history` adds `ambiguous` to each item and an `ambiguous=true` filter. `GET /monitoring/summary` adds an `uncertainty` block: cases with a range, unavailable count, near-threshold count and rate, median and 95th-percentile width, and the split by decision.

The profile (`models/uncertainty/venn_abers_v1.json`) holds only precomputed grids, no applicant-level data, and is used only when it was fitted against the serving bundle's hash.
