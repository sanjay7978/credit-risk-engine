# Credit Risk Workbench (frontend)

The analyst-facing UI for the decision engine: score an application, read the recorded case, explore model-based scenarios, browse the audit ledger, and check what model is serving.

## Run it

```bash
npm ci
npm run dev            # http://localhost:5173 (expects the API at http://localhost:8000)
```

Point it at another API with `VITE_API_BASE_URL=https://… npm run dev`.

The design-system reference lives at `/styleguide/` in dev only. `vite build` ships just `index.html`.

| Script | What it does |
|---|---|
| `npm run dev` | Vite dev server |
| `npm test` | `node:test` helper suite, then Vitest (components, pages, contrast, logic) |
| `npm run lint` | oxlint |
| `npm run build` | Production bundle in `dist/` |

## Screens

| Route | Purpose |
|---|---|
| `/assess` | Four-step intake. Category fields offer only the values the serving model's encoder knows (`src/lib/vocab.js`). |
| `/cases/:id` | The case, read from the audit record. It answers four questions in order: the decision, the calibrated PD, why the model scored it that way, and the reviewer's next step. It also includes the scenario lab and provenance. |
| `/cases` | The audit ledger. The decision filter and page number live in the URL. |
| `/model` | The champion bundle, its artifact hashes and gate results (when stored), the served policy, an on-demand readiness check, and governance limits. |

## Layout

```
src/
  api/client.js        API calls; ApiError distinguishes "engine down" from an opaque failure
  app/                 Router, shell, page header, engine status
  pages/               One file per route; case/ holds the case-view panels
  design/              Tokens, components and visuals (scoped to .ds-root)
  lib/                 Pure logic: policy bands, feature labels, formatting, scenario mapping
  styleguide/          Dev-only design reference with captured engine output
```

## Presentation rules

These are enforced in code and covered by tests:

- **Calibrated PD is the headline.** The raw model score appears only under technical details, labelled as uncalibrated.
- **Policy bands are drawn only from thresholds the API returned for that exact policy version.** Audit records don't store thresholds, so the case view re-reads them through a scenario call that writes nothing to the audit ledger. If the recorded policy is no longer served, the bands are not drawn.
- **Driver values are never invented.** A value is shown only when the feature maps to a submitted input. Derived features are tagged; one-hot categories say whether they match the applicant.
- **Explanations and scenarios use non-causal language.** Scenarios are never written to the audit ledger.
- **Failures say what happened to the record.** A 503 from `/assess` means nothing was recorded. When the result is unknown, the UI says to check Cases before retrying.
- **Amounts are currency-neutral.** The source data has no currency.
