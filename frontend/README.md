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
| `/` | Landing page: what the engine does, its pipeline in order, capabilities illustrated with captured engine output (labelled as examples), and what it does not claim. |
| `/overview` | Workbench home: recorded-decision counts, the most recent cases, the served policy and quick actions. Uses existing endpoints only. |
| `/assess` | Four-step intake. Category fields offer only the values the serving model's encoder knows (`src/lib/vocab.js`). |
| `/cases/:id` | The case, read from the audit record. It answers four questions in order: the decision, the calibrated PD, why the model scored it that way, and the reviewer's next step. It also shows the out-of-distribution data check, the principal reasons a decline would state, the reviewer-decision panel, the scenario lab and provenance. |
| `/cases` | The audit ledger. The decision filter and page number live in the URL. A PD histogram is built from the displayed rows, and each row has an inline PD meter. |
| `/model` | The champion bundle, its artifact hashes and gate results (when stored), the served policy, an on-demand readiness check, and governance limits. |
| `/review` | The review queue: manual-review cases with no underwriter decision, oldest first, with each case's data check; workload and override-rate tiles; recent reviewer decisions. |
| `/monitoring` | Drift of the most recent recorded assessments against the reference population (input and prediction PSI, decision mix), the OOD flag rate, and realized performance once enough outcomes are recorded. |

## Layout

```
src/
  api/client.js        API calls; ApiError distinguishes "engine down" from an opaque failure
  app/                 Router, shells (app sidebar and public landing layout), page header, engine status
  pages/               One file per route; case/ holds the case-view panels
  design/              Tokens, components and visuals (scoped to .ds-root)
  lib/                 Pure logic: policy bands, feature labels, formatting, scenario mapping
  styleguide/          Dev-only design reference with captured engine output
```

## Design language

- **Type:** IBM Plex Sans for the UI, IBM Plex Serif for page titles and headline figures, and IBM Plex Mono for IDs and hashes.
- **Color:** ink primary actions. Color is reserved for meaning (decisions and data), and decision and data colors are validated for color-vision deficiency and contrast in both themes.
- **Depth:** layered shadows, a faint dot-grid backdrop, and frosted sticky bars. Cursor effects (`useTilt`, at most 3°, and `useSpotlight`) appear only on decorative surfaces, and are off for touch pointers and reduced motion.
- **Shared components:** `SectionHeading`, `StatTile`, `StatusDot` / `StatusBadge`, the `.ds-table-card` table container, and the charts in `src/design/viz/`.

## Presentation rules

These are enforced in code and covered by tests:

- **Calibrated PD is the headline.** The raw model score appears only under technical details, labelled as uncalibrated.
- **Policy bands are drawn only from thresholds the API returned for that exact policy version.** Audit records don't store thresholds, so the case view re-reads them through a scenario call that writes nothing to the audit ledger. If the recorded policy is no longer served, the bands are not drawn.
- **Driver values are never invented.** A value is shown only when the feature maps to a submitted input. Derived features are tagged; one-hot categories say whether they match the applicant.
- **Explanations and scenarios use non-causal language.** Scenarios are never written to the audit ledger.
- **Reviews sit beside the model assessment, never over it.** The recorded decision and PD stay as they were; a review adds the final decision, reason and note, and is recorded once.
- **Advisory checks stay advisory.** The out-of-distribution check never changes the PD or decision, and cases recorded before it existed say "Not checked" rather than implying a pass.
- **Drift is shown with its sample size.** PSI is withheld below 50 cases and labelled indicative below 200; the 0.10 / 0.20 marks are described as rules of thumb.
- **Failures say what happened to the record.** A 503 from `/assess` means nothing was recorded. When the result is unknown, the UI says to check Cases before retrying.
- **Amounts are currency-neutral.** The source data has no currency.
- **Historical charts never re-apply today's policy.** Histogram bars use each case's recorded decision. Threshold lines appear only for a single shared policy version the engine returned. The row meter clamps PDs above 30% visually but always states the true value.
