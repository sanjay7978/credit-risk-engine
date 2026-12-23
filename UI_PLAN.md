# UI simplification plan (`ui-simplify`)

## Context
The workbench has 9 sidebar items in 3 groups, and the landing page opens with credit-risk jargon and 4 competing buttons. **Goal:** a recruiter with no finance background understands the project in 30 seconds and sees a real decision in one click.

**Fixed:** no backend or API changes; same colours, type, cards, rail and 3D sculpture.

**Status:** approved 2026-12-23, to be built in two stages. Stage 1 is committed to `ui-simplify` (not pushed), then work stops for review. Stage 2 starts only when the owner says go.

---

# Stage 1

## Your choices
- The main button scores a sample applicant live, and shows a labelled saved result while the server wakes.
- The landing page's top is rewritten; the technical sections stay, lower down.

## Step 0: branch
Update `main` from GitHub (PR #42 is merged), create `ui-simplify` from it, and save this plan as `UI_PLAN.md` in the repo root. `HANDOFF.md`, `REVIEW.md` and `brag-output/` stay untracked.

## New structure

| Sidebar | Address | Contains |
|---|---|---|
| Assess | `/assess` | Intake form, unchanged |
| Cases (review count badge) | `/cases`, `/cases/review` | Tabs: All cases, Review queue |
| Model | `/model`, `/model/challenger`, `/model/monitoring` | Tabs: Overview, Challenger, Monitoring |
| Business impact | `/business-impact` | Today's Pricing & profit page |

**Header links:** Tour and AI guide, small, top right on every workbench page and on the landing bar. `/tour` and `/guide` keep their addresses.

**Redirects** (keep the query string and hash, and replace history so Back works):

| Old | New |
|---|---|
| `/overview` | `/cases` |
| `/review` | `/cases/review` (keeps `?page=` and `?ambiguous=`) |
| `/challenger` | `/model/challenger` |
| `/monitoring` | `/model/monitoring` |
| `/pricing` | `/business-impact` |

**Removing Overview loses no information:** decision counts and the case list are on Cases, review totals on Review queue, policy thresholds on Model.

## The one-click decision
- New route `/demo` reuses the setup in `TourPage.jsx`: it scores Sample C (a decline) with `source: 'tour'`, remembers the case in this browser, and opens it **without** the tour overlay. `/tour` still opens it with the overlay.
- While waiting it shows `ENGINE_FIXTURES.high_risk` in the existing `DecisionHero`, labelled "Saved example. Scoring it live now, which can take up to a minute if the server was asleep." The live case then replaces it. On failure the example stays, with Retry.
- The landing page sends one silent `GET /health` on load so the server starts waking early. Errors are ignored.
- The case page gets one plain sentence above the technical detail, for example: "The model estimates a 23 in 100 chance that this applicant has trouble repaying. Automatic approval needs less than 10 in 100, so the application was declined." It uses only the recorded decision and the thresholds already loaded, and is hidden when thresholds are unknown or a hard rule decided the case.

## Landing page
- **Headline (draft):** "Should this loan be approved? See the decision, and why."
- **Lead (draft):** "This project scores a loan application, decides approve, review or reject, explains the reasons in plain words, and keeps a permanent record."
- **Buttons:** one primary, "See a real decision" (`/demo`), and one secondary, "Try your own application" (`/assess`). Tour and AI guide move to the bar.
- **Order:** hero, example decision, "read the sculpture", workflow, capabilities, limits, closing. Only the example decision moves up.
- "Open workbench" and the footer links point to `/assess`, `/cases` and `/model`.

## Stage 1 additions
- **Text size:** if the root font-size is 14px, set it to 16px. Body text at least 16px, labels at least 13px. Find hardcoded small sizes and fix any layout that breaks.
- **GitHub link** in the landing bar and footer.
- **Saved examples** (`/demo` and landing): if their policy version differs from the one the engine serves, refresh the fixture from real engine output. Never hand-edit the numbers or the version label.

## Files to change (all under `frontend/` unless noted)

| File | Change |
|---|---|
| `src/app/App.jsx` | Nested routes, redirects, `/demo`, page titles, 404 link |
| `src/app/Shell.jsx` | 4 nav items without group labels; badge on Cases; header links; drop the "Product overview" footer link (the logo already goes there) |
| `src/app/SectionTabs.jsx` (new) | Tab row of real links, used by Cases and Model |
| `src/app/SidebarSearch.jsx` | Searches a page list separate from the nav, so "monitoring", "challenger", "review" and "pricing" still find their pages |
| `src/app/PublicLayout.jsx` | Header and footer links |
| `src/app/app.css` | Tabs and header-link styles from existing tokens; remove styles only Overview used |
| `src/pages/LandingPage.jsx` | Copy, buttons, order, links, wake-up call |
| `src/pages/TourPage.jsx` | Shared setup for `/tour` and `/demo`, saved example while waiting |
| `src/pages/CasePage.jsx`, `src/lib/plain.js` (new) | Plain-language sentence |
| `src/pages/PricingPage.jsx` | Title "Business impact" and a plainer description |
| `src/pages/ModelPage.jsx`, `ReviewQueuePage.jsx`, `ChallengerPage.jsx`, `MonitoringPage.jsx` | Titles to match the tabs; content unchanged |
| `src/pages/case/ShadowPanel.jsx`, `src/lib/tour.js`, `src/pages/case/DemoTour.jsx`, `src/pages/GuidePage.jsx` | Links and names ("AI guide") |
| `src/pages/OverviewPage.jsx` | Delete, plus `useRecentCases` in `src/lib/hooks.js` if nothing else uses it |
| `tests/app`, `layout`, `pricing`, `ai`, `tour` `.test.jsx` | Update for the new structure; add redirect, tab, `/demo` and plain-sentence tests |
| `README.md` (root), `frontend/README.md` | Page descriptions, routes, navigation; drop the Overview screenshot |

## Risks

| Risk | Handling |
|---|---|
| **README edits change the AI guide's answers.** It reads both READMEs, and CI fails if retrieval drops or an eval question points at a missing heading. | Keep existing headings such as "The workbench"; run `evals/guide_eval.py --check`. No change to backend code or eval thresholds. |
| **`/demo` writes a permanent row** for each new browser. | Same as today's tour: marked `tour`, reused per browser, and left out of Cases and Monitoring. A bigger button means more rows; the API's rate limit still applies. |
| **Cold start** hides the live result for up to a minute. | Saved example, clearly labelled, plus the early wake-up call. |
| **`/cases/review` could be read as a case ID.** | A fixed path outranks `/cases/:id` in React Router; covered by a test. |
| **Old links and bookmarks** | Redirects run in the browser; Render already serves the app for every path. |
| **Phone layout regressions** (just fixed in PR #42) | Re-check every page at 375px. |
| **README screenshots go stale** (sidebar and landing changed). | Listed as a follow-up; needs new captures in light and dark. |
| **Plain wording could overclaim.** | It says "the model estimates", never gives a cause, and keeps the "illustrative thresholds" note. |

## Verification
1. `vitest` (run alone, because it times out on a busy machine), `node --test`, lint, production build, and the guide eval check.
2. In the browser, production build against the live API at 375px and 1280px:
   - exactly 4 sidebar items; tabs, badge and header links work by mouse and keyboard;
   - all 5 redirects work, including `/review?ambiguous=1`, and Back is not trapped;
   - ⌘K finds the moved pages;
   - no sideways scroll and no console errors.
3. `/demo`: check loading, failure and success with a mocked API. One real run would add a permanent demo row to the live ledger, so I'll ask before doing that.
4. 30-second test: reading only the first screen, can you say what it does and what to click?

5. Commit to `ui-simplify` (no push), show screenshots at 1280px and 375px, then stop.

---

# Stage 2 (only after the owner says go)
- **Case page:** the first screen shows only the decision, the plain sentence, the top 3 reasons and a "What if" button. The other panels move into tabs: Explanation, Counteroffer, Letter, Audit record. No information is removed. Existing `#hash` links and every tour step keep working by opening the right tab.
- **Assess:** the three samples sit at the top as cards, each with a one-line description and a "Score this applicant" button. AI assist and the full form go under "Enter your own details".
- **Landing:** at most 5 screens at 1280px. Technical sections are shortened or collapsed and link to the Model page for detail.
- **Model > Challenger:** 2-3 plain sentences on why the challenger (AUC 0.731) isn't serving while the champion (0.681) is, using only facts from the repo. If the reason isn't there, ask the owner.
- **Plain English:** explain PD, SHAP, PSI and AUC on first use.

---

## Not in this change
New README screenshots, challenger promotion, MLflow and load tests.
