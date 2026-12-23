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
| `/` | Landing page: what the engine does and one example decision (captured engine output, labelled). The pipeline, capabilities, sculpture key and limits are collapsed under "How it works"; `#workflow`, `#capabilities`, `#sculpture` and `#limits` open them. |
| `/demo` | `/tour` without the overlay; shows a saved example while waiting. |
| `/assess` | Three sample applicants, each scored with one click. Under "Enter your own details" (`#own-details`): the AI form fill and the form. Five-step intake. Category fields offer only the values the serving model's encoder knows (`src/lib/vocab.js`). Step 4, credit history, is optional and off by default: shares are entered as percentages and sent as fractions, empty fields mean "not known", and "No records on file" sends zero counts (`src/lib/history.js`). |
| `/cases/:id` | The case, read from the audit record. The first screen shows the decision, a plain sentence, the top 3 reasons and a **What if** button. Everything else is in four tabs: Explanation, Counteroffer, Letter and Audit record. A `#section` link opens the tab that holds it. The tabs show the out-of-distribution data check, the challenger's shadow score (marked as not used for the decision), a **Copy link** button (anyone with the link can view the case), the applicant letter for declined or counteroffered cases (AI-worded or template, always labelled), the principal reasons a decline would state, the reviewer-decision panel, the scenario lab and provenance. |
| `/cases` | The workbench audit ledger (tab: All cases). The decision filter and page number live in the URL. A PD histogram is built from the displayed rows, and each row has an inline PD meter. |
| `/model` | The champion bundle, its artifact hashes and gate results (when stored), the served policy, an on-demand readiness check, and governance limits. |
| `/cases/review` | A Cases tab: manual-review cases with no underwriter decision, oldest first, with each case's data check; workload and override-rate tiles; recent reviewer decisions. |
| `/model/monitoring` | A Model tab: drift of the most recent recorded assessments against the reference population (input and prediction PSI, decision mix), the OOD flag rate, and realized performance once enough outcomes are recorded. |
| `/model/challenger` | A Model tab: held-out test metrics for both models (the challenger with and without history), its promotion gates, the live decision agreement matrix, recent disagreements linked to cases, realized performance once outcomes mature, and how promotion works. |
| `/tour` | Sets up a demo case (Sample C, a decline; reused on later visits so the ledger doesn't fill up) and opens it with the guided tour: a floating card that walks eight sections of the case page. A spotlight dims everything but the current section and glides between them, step dots and ← → move around, the counteroffer step outlines the first offer, the what-if step moves the Scenario lab sliders by itself (it searches for the smallest change that improves the decision), and each step can open the AI guide with a question about it (`/guide?ask=`). The page stays usable; Esc or Skip closes it. |
| `/guide` | AI guide (also `?ask=<question>`, which asks that question once): a chat page with a welcome screen of topic cards, AI answers with Copy, an "Instant · saved answer" label when a repeated question is answered from storage, and a composer pinned to the bottom. Says plainly when the AI is switched off on the engine. |
| `/business-impact` | Loan-economics assumptions, a backtest of every approval cutoff on the held-out applications, and a rate ladder. |

## Navigation

**Desktop:** a slim 64 px icon rail (`src/app/Shell.jsx`).
- **Expanding:** hovering it, tabbing into it, or pressing ⌘K / Ctrl+K expands it over the page (the content doesn't shift). Esc closes it.
- **When expanded:** four page names (Tour and AI guide are header links); a search box (`SidebarSearch.jsx`) for page names and case-ID prefixes (`GET /history?q=`), with arrow keys and Enter; and a status card (`SidebarStatus.jsx`) showing engine liveness and the serving champion and policy. The card loads only once the rail has been opened.
- **Cases** shows how many cases are waiting for review: a dot on the rail, and a count when expanded. The count refreshes on navigation and when a review is recorded.

**Narrow screens** keep the horizontal top navigation, with the same count.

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

The saved engine examples in `src/lib/fixtures.js` are generated by [`scripts/capture_engine_fixtures.py`](../scripts/capture_engine_fixtures.py) and never hand-edited. The script runs the decision engine on the synthetic presets in `src/presets.js` and writes what it returns. Run it again, from the repo root, when the serving bundle or the policy changes (needs Node and the engine's Python packages):

```bash
PYTHONPATH=. python scripts/capture_engine_fixtures.py
```

## Old addresses and shortcuts

`/overview` (to `/cases`), `/review`, `/challenger`, `/monitoring` and `/pricing` redirect to the new addresses, keeping the query string and hash. "See a real decision" opens `/demo`; the landing bar and footer link to GitHub. On a case, a plain sentence compares the estimate with the threshold (hidden if thresholds are unknown or a hard rule decided).

## Design language

- **Type:** Geist for the UI, titles and headline figures (display text set tighter and heavier), Geist Mono for IDs and hashes. Body text is 16px; labels are at least 13px.
- **Color:** a "porcelain" light theme and a "graphite" dark theme. Primary actions are brushed metal (platinum on dark, graphite on light). Color is reserved for meaning (decisions and data), and every text and data color is checked for contrast in both themes.
- **Studio surfaces:** cards, tiles, tables, dialogs and toasts are opaque slabs lit from above: a metallic hairline edge brighter at the top, an inner top light and deep soft shadows, so data stays crisp. Interactive slabs and primary buttons get a specular sweep on hover; decision pills have a lit facet; stat tiles show their tone as a glowing light strip. The backdrop is a studio stage (spotlight cone, floor glow, a fine dot grid, vignette, film grain); with a fine pointer, the dots around the cursor brighten toward white.
- **Motion in the workbench:** sections rise out of the dark when a page opens, stat values count up (the true value is always in the accessibility tree) and the PD marker travels with a small spring. Nothing animates on data refresh, and charts never tilt or go 3D.
- **Landing page (`src/studio/`):** a dark studio stage in every theme. The hero is a realistic obsidian-glass sculpture of all held-out applications (react-three-fiber with physically based glass, a reflective floor, procedural studio lights, bloom; data from `scripts/build_landing_sculpture.py`). It turns slowly on its own, leans toward the pointer and can be dragged to spin; its canvas is transparent, so the dotted backdrop shows around it. A floating obsidian-glass pill bar stays fixed above the page, and the headline sits centered above the sculpture. On wide screens the hero pins while you scroll: the camera glides in over the rings and dives into the glowing green crown, the scene fades out, and the next section emerges from it as the page carries on. Below it: the case view pulled apart into 3D layers, then four collapsed sections.
- **Reduced motion, touch and no WebGL:** reduced motion gets the static end state everywhere and a still captured from the real scene (transparent WebP, with a portrait framing for portrait screens, and a text summary) instead of the 3D sculpture; so do browsers without WebGL. Pointer effects are off for touch pointers. The 3D chunk loads only on the landing page and pauses when offscreen.
- **Shared components:** `SectionHeading`, `StatTile`, `StatusDot` / `StatusBadge`, the `.ds-table-card` table container, and the charts in `src/design/viz/`.

## Presentation rules

These are enforced in code and covered by tests:

- **Calibrated PD is the headline.** The raw model score appears only under technical details, labelled as uncalibrated.
- **Policy bands are drawn only from thresholds the API returned for that exact policy version.** Audit records don't store thresholds, so the case view re-reads them from `GET /policy`, which writes nothing to the audit ledger. If the recorded policy is no longer served, the bands are not drawn.
- **Driver values are never invented.** A value is shown only when the feature maps to a submitted input. Derived features are tagged; one-hot categories say whether they match the applicant.
- **Explanations and scenarios use non-causal language.** Scenarios are never written to the audit ledger.
- **Reviews sit beside the model assessment, never over it.** The recorded decision and PD stay as they were; a review adds the final decision, reason and note, and is recorded once.
- **AI text is labelled and bounded.** Guide answers say when they were answered from a saved answer; letters say whether the AI or the template wrote the wording, and their reason statements and amounts always come from the case record.
- **The shadow model never decides.** The challenger's PD and decision are shown beside the recorded champion decision and labelled as not used. Cases without a shadow score say so.
- **Advisory checks stay advisory.** The out-of-distribution check never changes the PD or decision, and cases recorded before it existed say "Not checked" rather than implying a pass.
- **Drift is shown with its sample size.** PSI is withheld below 50 cases and labelled indicative below 200; the 0.10 / 0.20 marks are described as rules of thumb.
- **Failures say what happened to the record.** A 503 from `/assess` means nothing was recorded. When the result is unknown, the UI says to check Cases before retrying.
- **Amounts are currency-neutral.** The source data has no currency.
- **Historical charts never re-apply today's policy.** Histogram bars use each case's recorded decision. Threshold lines appear only for a single shared policy version the engine returned. The row meter clamps PDs above 30% visually but always states the true value.
