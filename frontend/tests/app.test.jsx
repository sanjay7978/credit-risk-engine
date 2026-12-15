/**
 * Behavior tests for the workbench pages, rendered through the real router against a mocked API.
 */
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';

import App from '../src/app/App';
import { DEFAULT_PRESETS } from '../src/presets';

const POLICY = { policy_version: 'illustrative_policy_v1', thresholds: { approve_threshold: 0.1, review_threshold: 0.2 } };
const CASE_ID = '802f9a9a-79d0-4811-84ee-3ec1084c1ce4';
const APPLICANT = DEFAULT_PRESETS.medium_risk.data;

const REASON_CODES = [
  { feature: 'employment_years', direction: 'increases_risk', shap_value: 0.2399, reason: '' },
  { feature: 'AMT_GOODS_PRICE', direction: 'increases_risk', shap_value: 0.2279, reason: '' },
  { feature: 'goods_to_credit', direction: 'decreases_risk', shap_value: -0.0745, reason: '' },
];

const RECORD = {
  id: 1,
  assessment_id: CASE_ID,
  created_at: '2026-09-30T19:17:00+00:00',
  applicant_data: APPLICANT,
  raw_probability: 0.6531,
  calibrated_pd: 0.1543,
  risk_category: 'MEDIUM',
  decision: 'MANUAL_REVIEW',
  reason_codes: REASON_CODES,
  model_version: 'xgboost_calibrated_v1',
  calibration_version: 'platt_v1.0.0',
  feature_pipeline_version: 'features_v1.0.0',
  policy_version: 'illustrative_policy_v1',
  bundle_id: 'champion-v1.0.0',
  bundle_hash: '6638420e4c0522d5807f22eaddbbbce1f69295065ea8f363f077533e98e19270',
  bundle_model_version: 'v1.0.0',
};

const SUMMARY = (pd, decision) => ({ pd, raw_probability: 0.6, risk_category: 'MEDIUM', decision });
const SIMULATE_SAME = { original: SUMMARY(0.1543, 'MANUAL_REVIEW'), scenario: SUMMARY(0.1543, 'MANUAL_REVIEW'), changes: [], threshold_crossed: false, decision_change: 'NONE', policy: POLICY, disclaimer: '' };

/** GET /policy: the served thresholds and hard rules. */
const SERVED_POLICY = {
  policy_version: 'illustrative_policy_v1',
  thresholds: { approve_threshold: 0.1, review_threshold: 0.2 },
  hard_rules: { min_annual_income: 1000, max_credit_to_income: 20, max_annuity_to_income: 1, max_credit_amount: 5000000 },
  disclaimer: 'Illustrative project settings, not an approved credit policy.',
};

function json(body, status = 200) {
  return { ok: status >= 200 && status < 300, status, json: async () => body };
}

/** Route mocked fetch calls by "METHOD /path" (path without query). */
function mockApi(routes) {
  const fetchMock = vi.fn(async (url, init = {}) => {
    const { pathname, searchParams } = new URL(url);
    const key = `${init.method ?? 'GET'} ${pathname}`;
    const handler = routes[key]
      ?? (pathname === '/health' ? () => json({ status: 'ok' }) : null)
      ?? (key === 'GET /policy' ? () => json(SERVED_POLICY) : null);
    if (!handler) throw new Error(`Unmocked request: ${key}`);
    return handler({ searchParams, body: init.body ? JSON.parse(init.body) : undefined });
  });
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}

function LocationProbe() {
  const location = useLocation();
  return <div data-testid="location">{`${location.pathname}${location.search}`}</div>;
}

/** Renders the app and waits for the route's lazily loaded page code. */
async function renderAt(path) {
  const view = render(
    <MemoryRouter initialEntries={[path]}>
      <App />
      <LocationProbe />
    </MemoryRouter>,
  );
  await waitFor(() => expect(screen.queryByText('Loading page')).not.toBeInTheDocument());
  return view;
}

describe('New assessment', () => {
  it('validates each step and navigates to the recorded case on success', async () => {
    const api = mockApi({
      'POST /assess': ({ body }) => json({ ...RECORD, ...{ pd: 0.1543, policy: POLICY, assessment_id: CASE_ID, reason_codes: REASON_CODES }, applicant_echo: body }),
      [`GET /history/${CASE_ID}`]: () => json(RECORD),
      'POST /assess/simulate': () => json(SIMULATE_SAME),
    });
    const user = userEvent.setup();
    await renderAt('/assess');

    expect(screen.getByRole('heading', { level: 1, name: 'New assessment' })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Continue' }));

    // Step 2: an invalid income blocks progress and is announced on the field.
    const income = screen.getByLabelText('Annual income');
    await user.clear(income);
    await user.click(screen.getByRole('button', { name: 'Continue' }));
    expect(income).toHaveAttribute('aria-invalid', 'true');
    expect(screen.getByText('Annual income must be greater than zero.')).toBeInTheDocument();
    await user.type(income, '225000');
    await user.click(screen.getByRole('button', { name: 'Continue' }));
    await user.click(screen.getByRole('button', { name: 'Continue' }));
    // Step 4 (credit history) is optional and off by default.
    expect(screen.getByLabelText('No credit history available')).toBeChecked();
    await user.click(screen.getByRole('button', { name: 'Continue' }));

    expect(screen.getByText('These are the exact inputs sent to the model.')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Run assessment' }));

    expect(await screen.findByText('Recorded in the audit ledger')).toBeInTheDocument();
    expect(screen.getByTestId('location')).toHaveTextContent(`/cases/${CASE_ID}`);
    const sent = api.mock.calls.find(([url, init]) => url.endsWith('/assess') && init?.method === 'POST');
    expect(JSON.parse(sent[1].body).AMT_INCOME_TOTAL).toBe(225000);
  });

  it('sends a credit-history summary only when one is entered', async () => {
    const api = mockApi({
      'POST /assess': () => json({ ...RECORD, pd: 0.1543, policy: POLICY }),
      [`GET /history/${CASE_ID}`]: () => json(RECORD),
      'POST /assess/simulate': () => json(SIMULATE_SAME),
    });
    const user = userEvent.setup();
    await renderAt('/assess');
    for (let i = 0; i < 3; i += 1) await user.click(screen.getByRole('button', { name: 'Continue' }));

    await user.click(screen.getByLabelText('No credit history available'));
    await user.click(screen.getByRole('button', { name: 'No records on file' }));
    expect(screen.getByLabelText('Credit bureau loans')).toHaveValue(0);
    const late = screen.getByLabelText('Instalments paid late');
    await user.type(late, '150');
    await user.click(screen.getByRole('button', { name: 'Continue' }));
    expect(late).toHaveAttribute('aria-invalid', 'true');
    expect(screen.getByText('Must be at most 100%.')).toBeInTheDocument();
    await user.clear(late);
    await user.type(late, '25');
    await user.click(screen.getByRole('button', { name: 'Continue' }));

    const review = screen.getByRole('heading', { name: 'Credit history', level: 3 }).closest('section');
    expect(review).toHaveTextContent('Instalments paid late25%');
    expect(review).toHaveTextContent('Average card utilisationNot provided');
    await user.click(screen.getByRole('button', { name: 'Run assessment' }));
    await screen.findByText('Recorded in the audit ledger');

    const sent = JSON.parse(api.mock.calls.find(([url, init]) => url.endsWith('/assess') && init?.method === 'POST')[1].body);
    expect(sent).toMatchObject({ inst_late_share: 0.25, bureau_loans: 0, bureau_active_loans: 0, prev_applications: 0 });
    expect(sent).not.toHaveProperty('cc_mean_utilisation');
  });

  it('sends no history fields when the history step is skipped', async () => {
    const api = mockApi({ 'POST /assess': () => json({ detail: 'Database audit persistence failed.' }, 503) });
    const user = userEvent.setup();
    await renderAt('/assess');
    for (let i = 0; i < 4; i += 1) await user.click(screen.getByRole('button', { name: 'Continue' }));
    await user.click(screen.getByRole('button', { name: 'Run assessment' }));
    await screen.findByRole('alert');
    const sent = JSON.parse(api.mock.calls.find(([url, init]) => url.endsWith('/assess') && init?.method === 'POST')[1].body);
    expect(Object.keys(sent).filter((key) => /^(bureau|prev|inst|pos|cc)_/.test(key))).toEqual([]);
  });

  it('says plainly that nothing was recorded when the audit write fails (503)', async () => {
    mockApi({ 'POST /assess': () => json({ detail: 'Database audit persistence failed.' }, 503) });
    const user = userEvent.setup();
    await renderAt('/assess');
    for (let i = 0; i < 4; i += 1) await user.click(screen.getByRole('button', { name: 'Continue' }));
    await user.click(screen.getByRole('button', { name: 'Run assessment' }));

    const alert = await screen.findByRole('alert');
    expect(within(alert).getByText('Decision not recorded')).toBeInTheDocument();
    expect(alert).toHaveTextContent('Nothing was recorded');
    expect(screen.getByTestId('location')).toHaveTextContent('/assess');
  });

  it('offers only categories the serving model knows', async () => {
    mockApi({});
    await renderAt('/assess');
    const options = within(screen.getByLabelText('Housing')).getAllByRole('option').map((o) => o.textContent);
    expect(options).toEqual(['Co-op apartment', 'House / apartment', 'Municipal apartment', 'Office apartment', 'Rented apartment', 'With parents']);
  });
});

describe('Case view', () => {
  it('answers decision, PD, drivers and next step from the audit record', async () => {
    mockApi({
      [`GET /history/${CASE_ID}`]: () => json(RECORD),
      'POST /assess/simulate': () => json(SIMULATE_SAME),
    });
    await renderAt(`/cases/${CASE_ID}`);

    expect(await screen.findByRole('heading', { level: 1, name: 'Case 802f9a9a' })).toBeInTheDocument();
    // The heading also shows while the record loads, so wait for the outcome itself.
    const hero = await screen.findByRole('region', { name: 'Assessment outcome' });
    expect(within(hero).getByText('Manual review')).toBeInTheDocument();
    expect(within(hero).getByText('MEDIUM')).toBeInTheDocument();

    expect(await screen.findByText(/within the manual review band \(10%–20%\)/)).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Route to an underwriter' })).toBeInTheDocument();
    expect(screen.getByText(/between the 10% approve and 20% review thresholds/)).toBeInTheDocument();
    expect(screen.getByText('Calibrated PD 15.43% falls in the manual review band (10% ≤ PD < 20%) under illustrative_policy_v1.')).toBeInTheDocument();
    expect(await screen.findByText('matches the recorded PD')).toBeInTheDocument();
    expect(screen.queryByText(/is not stored/)).toBeNull();
  });

  it('does not draw bands when the recorded policy is no longer served', async () => {
    mockApi({
      [`GET /history/${CASE_ID}`]: () => json({ ...RECORD, policy_version: 'retired_policy_v0' }),
      'POST /assess/simulate': () => json(SIMULATE_SAME),
    });
    await renderAt(`/cases/${CASE_ID}`);
    expect(await screen.findByText('Policy thresholds unavailable')).toBeInTheDocument();
    expect(screen.queryByText(/falls in the manual review band/)).toBeNull();
  });

  it('explains a policy rule that routed the case to manual review', async () => {
    const rules = [{ rule_id: 'MAX_ANNUITY_TO_INCOME', description: 'Repayment is above 1x annual income.', value: 37, limit: 1 }];
    mockApi({
      [`GET /history/${CASE_ID}`]: () => json({ ...RECORD, calibrated_pd: 0.05, policy_rules: rules }),
      'POST /assess/simulate': () => json(SIMULATE_SAME),
    });
    await renderAt(`/cases/${CASE_ID}`);
    expect(await screen.findByText('Policy rule applied')).toBeInTheDocument();
    expect(screen.getByText(/Repayment is above 1x annual income\./)).toBeInTheDocument();
    expect(screen.getByText(/The model alone would have approved/)).toBeInTheDocument();
  });

  it('shows no policy rule notice when none fired', async () => {
    mockApi({ [`GET /history/${CASE_ID}`]: () => json({ ...RECORD, policy_rules: [] }), 'POST /assess/simulate': () => json(SIMULATE_SAME) });
    await renderAt(`/cases/${CASE_ID}`);
    await screen.findByText('Recorded in the audit ledger').catch(() => null);
    expect(screen.queryByText('Policy rule applied')).not.toBeInTheDocument();
  });

  it('flags a recorded PD the current engine no longer reproduces', async () => {
    mockApi({
      [`GET /history/${CASE_ID}`]: () => json(RECORD),
      'POST /assess/simulate': () => json({ ...SIMULATE_SAME, original: SUMMARY(0.171, 'MANUAL_REVIEW') }),
    });
    await renderAt(`/cases/${CASE_ID}`);
    expect(await screen.findByText('differs from the recorded 15.43%')).toBeInTheDocument();
  });

  it('shows a not-found state for an unknown case', async () => {
    mockApi({ [`GET /history/${CASE_ID}`]: () => json({ detail: 'not found' }, 404) });
    await renderAt(`/cases/${CASE_ID}`);
    expect(await screen.findByRole('heading', { level: 1, name: 'Case not found' })).toBeInTheDocument();
  });

  it('lists the inputs an out-of-distribution check flagged, as advisory', async () => {
    const ood = {
      is_ood: true,
      ood_score: 0.8262,
      severity: 'HIGH',
      flagged_features: [
        { feature: 'AMT_INCOME_TOTAL', value: 50000000, lower_bound: 31500, upper_bound: 1222454.32, direction: 'ABOVE_MAXIMUM', description: '' },
        { feature: 'credit_to_income', value: 0.08, lower_bound: 0.24, upper_bound: 20.1, direction: 'BELOW_MINIMUM', description: '' },
      ],
      recommended_action: 'UNDERWRITER_REVIEW_REQUIRED',
      method: 'empirical_quantile_envelope_and_isolation_forest',
      disclaimer: '',
    };
    mockApi({ [`GET /history/${CASE_ID}`]: () => json({ ...RECORD, ood_assessment: ood }), 'POST /assess/simulate': () => json(SIMULATE_SAME) });
    await renderAt(`/cases/${CASE_ID}`);

    const panel = await screen.findByRole('region', { name: 'Far outside training range' });
    expect(within(panel).getByText('Annual income')).toBeInTheDocument();
    expect(within(panel).getByText('50,000,000')).toBeInTheDocument();
    expect(within(panel).getByText('above the training range of 31,500 – 1,222,454')).toBeInTheDocument();
    expect(within(panel).getByText('0.08×')).toBeInTheDocument();
    expect(within(panel).getByText(/does not change the PD/)).toBeInTheDocument();
  });

  it('previews the principal reasons a decline would state, and what was left out and why', async () => {
    const principal = {
      version: 'principal_reasons_v1',
      reasons: [
        { code: 'PR06', group: 'goods', statement: 'Price of goods financed relative to the credit amount', contribution: 0.497, features: ['AMT_GOODS_PRICE'] },
        { code: 'PR07', group: 'employment', statement: 'Length of employment', contribution: 0.206, features: ['employment_years'] },
      ],
      excluded: [{ group: 'region', label: 'Region population density', rationale: 'A geographic characteristic; not stated as a reason because of fair-lending sensitivity.', contribution: 0.3 }],
    };
    mockApi({ [`GET /history/${CASE_ID}`]: () => json({ ...RECORD, decision: 'REJECT', calibrated_pd: 0.2422, principal_reasons: principal }), 'POST /assess/simulate': () => json(SIMULATE_SAME) });
    await renderAt(`/cases/${CASE_ID}`);

    const card = await screen.findByRole('region', { name: 'Principal reasons' });
    const statements = within(card).getAllByRole('listitem').map((li) => li.textContent);
    expect(statements[0]).toContain('Price of goods financed relative to the credit amount');
    expect(statements[1]).toContain('Length of employment');
    expect(within(card).getByText('Region population density')).toBeInTheDocument();
    expect(within(card).getByText(/fair-lending sensitivity/)).toBeInTheDocument();
    expect(within(card).getByText(/have not had legal review/)).toBeInTheDocument();
  });

  it('shows no adverse-action preview for an approval, and explains when an older record has none', async () => {
    mockApi({ [`GET /history/${CASE_ID}`]: () => json({ ...RECORD, decision: 'APPROVE', calibrated_pd: 0.05 }), 'POST /assess/simulate': () => json(SIMULATE_SAME) });
    const { unmount } = await renderAt(`/cases/${CASE_ID}`);
    expect(await screen.findByRole('heading', { name: 'Approve under policy' })).toBeInTheDocument();
    expect(screen.queryByRole('region', { name: 'Principal reasons' })).toBeNull();
    unmount();

    mockApi({ [`GET /history/${CASE_ID}`]: () => json(RECORD), 'POST /assess/simulate': () => json(SIMULATE_SAME) });
    await renderAt(`/cases/${CASE_ID}`);
    const card = await screen.findByRole('region', { name: 'Principal reasons' });
    expect(within(card).getByText(/recorded before principal reasons were generated/)).toBeInTheDocument();
  });

  it('says a case recorded before the check was not checked, instead of implying a pass', async () => {
    mockApi({ [`GET /history/${CASE_ID}`]: () => json(RECORD), 'POST /assess/simulate': () => json(SIMULATE_SAME) });
    await renderAt(`/cases/${CASE_ID}`);
    const panel = await screen.findByRole('region', { name: 'Not checked' });
    expect(within(panel).getByText(/recorded before out-of-distribution checks/)).toBeInTheDocument();
    expect(screen.queryByText('Within training range')).toBeNull();
  });
});

describe('Cases ledger', () => {
  const item = (n, decision) => ({
    assessment_id: `${String(n).padStart(8, '0')}-0000-0000-0000-000000000000`,
    created_at: '2026-09-30T19:17:00+00:00',
    raw_probability: 0.4,
    calibrated_pd: 0.05 + n / 1000,
    risk_category: 'LOW',
    decision,
    model_version: 'xgboost_calibrated_v1',
    policy_version: 'illustrative_policy_v1',
    bundle_id: 'champion-v1.0.0',
  });

  it('lists cases, keeps the filter in the URL and pages through results', async () => {
    const fetchMock = mockApi({
      'POST /assess/simulate': () => json(SIMULATE_SAME),
      'GET /history': ({ searchParams }) => {
        const decision = searchParams.get('decision');
        const limit = Number(searchParams.get('limit'));
        const offset = Number(searchParams.get('offset') ?? 0);
        if (limit === 1) return json({ items: [], total_count: { APPROVE: 26, MANUAL_REVIEW: 13, REJECT: 3 }[decision], limit, offset });
        const total = decision === 'REJECT' ? 3 : 42;
        const count = Math.max(0, Math.min(limit, total - offset));
        return json({ items: Array.from({ length: count }, (_, i) => item(offset + i, decision ?? 'APPROVE')), total_count: total, limit, offset });
      },
    });
    const user = userEvent.setup();
    await renderAt('/cases');

    expect(await screen.findByText('1–25 of 42')).toBeInTheDocument();
    const ledgerTable = screen.getByRole('table', { name: 'Recorded assessments' });
    expect(within(ledgerTable).getAllByRole('row')).toHaveLength(26);
    expect(await screen.findByText('62% of 42 recorded')).toBeInTheDocument();
    // The histogram is built from the displayed page: no extra /history request for it.
    const pageRequests = fetchMock.mock.calls.filter(([url]) => /\/history\?limit=25/.test(url));
    expect(pageRequests).toHaveLength(1);
    expect(screen.getByText('PD distribution of the 25 cases on this page', { selector: '.ds-histo__title' })).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Next' }));
    expect(await screen.findByText('26–42 of 42')).toBeInTheDocument();
    expect(screen.getByTestId('location')).toHaveTextContent('/cases?page=2');

    await user.click(screen.getByRole('radio', { name: 'Reject' }));
    expect(await screen.findByText('1–3 of 3')).toBeInTheDocument();
    expect(screen.getByTestId('location')).toHaveTextContent('/cases?decision=REJECT');
  });

  it('explains an unavailable ledger', async () => {
    mockApi({ 'GET /history': () => json({ detail: 'db down' }, 503), 'POST /assess/simulate': () => json(SIMULATE_SAME) });
    await renderAt('/cases');
    expect(await screen.findByText('Audit ledger unavailable')).toBeInTheDocument();
  });
});

describe('Model & system', () => {
  it('shows the champion, artifacts, served policy and an on-demand readiness check', async () => {
    mockApi({
      'GET /mlops/champion': () => json({
        status: 'champion_active_unregistered_db',
        bundle_id: 'champion-v1.0.0',
        bundle_hash: RECORD.bundle_hash,
        manifest: {
          model_version: 'v1.0.0', calibration_version: 'platt_v1.0.0', feature_pipeline_version: 'features_v1.0.0', policy_version: 'illustrative_policy_v1',
          created_at: '2026-09-16T15:11:41+00:00', git_commit: 'f7f095be1559b8c72b7514dd3f554102877b1255', feature_columns: Array(55).fill('f'),
          artifacts: { 'model.joblib': { sha256: 'bcb386f61d56c5d1afecc7141299da550133445e666dde6c9090d20cdd6b671a', size_bytes: 590027 } },
        },
      }),
      'POST /assess/simulate': () => json(SIMULATE_SAME),
      'GET /readiness': () => json({ status: 'ready', database: 'connected', champion_bundle: 'healthy', details: {} }),
    });
    const user = userEvent.setup();
    await renderAt('/model');

    expect(await screen.findByText('Unregistered')).toBeInTheDocument();
    expect(screen.getByText('model.joblib')).toBeInTheDocument();
    expect(screen.getByText(/55 features/)).toBeInTheDocument();
    expect(await screen.findByText('PD < 10%')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Run check' }));
    expect(await screen.findByText('Ready')).toBeInTheDocument();
    expect(screen.getByText('connected')).toBeInTheDocument();
  });
});

describe('Landing page', () => {
  it('explains the engine with links into the workbench and a labelled example', async () => {
    mockApi({});
    await renderAt('/');
    expect(screen.getByRole('heading', { level: 1, name: /calibrated, explained and on the record/ })).toBeInTheDocument();
    const main = screen.getByRole('main');
    expect(within(main).getAllByRole('link', { name: /Open workbench/ })[0]).toHaveAttribute('href', '/overview');
    expect(within(main).getAllByRole('link', { name: 'Run an assessment' })[0]).toHaveAttribute('href', '/assess');
    expect(screen.getByText(/Example output for a synthetic sample \(Sample B\)/)).toBeInTheDocument();
    // The real pipeline, in order.
    const steps = within(screen.getByRole('list', { name: 'Assessment workflow steps' })).getAllByRole('heading', { level: 3 }).map((h) => h.textContent);
    expect(steps).toEqual(['Application', 'Validation', 'Feature pipeline', 'Model score', 'Calibration', 'Explanation', 'Decision policy', 'Audit record']);
    expect(screen.getByRole('heading', { name: 'What this system does not claim' })).toBeInTheDocument();
  });

  it('shows a still of the sculpture with a text summary under reduced motion, and no theme switch', async () => {
    mockApi({});
    await renderAt('/');
    const still = await screen.findByRole('img', { name: /^Crystal sculpture of 46,127 held-out applications scored by champion-v1\.0\.0/ });
    expect(still.getAttribute('aria-label')).toMatch(/73\.9% fall inside the 10% ring \(approve\)/);
    expect(document.querySelector('canvas')).toBeNull();
    // The landing page is a dark stage in every theme; the switch lives in the workbench.
    expect(screen.queryByRole('radiogroup', { name: 'Color theme' })).toBeNull();
    expect(await screen.findByText('73.9%')).toBeInTheDocument();
    // Reduced motion keeps the plain workflow list instead of the pinned light rail.
    expect(document.querySelector('.rail')).toBeNull();
  });

  it('keeps the floating header to the logo, section links and the workbench button', async () => {
    mockApi({});
    await renderAt('/');
    const header = screen.getByRole('banner');
    expect(within(header).getByRole('link', { name: 'Open workbench' })).toHaveAttribute('href', '/overview');
    const sections = within(within(header).getByRole('navigation', { name: 'Page sections' })).getAllByRole('link');
    expect(sections.map((link) => link.textContent)).toEqual(['Workflow', 'Capabilities', 'Limits']);
    // No engine status on the landing page, so a failed health check never puts a red chip there.
    expect(within(header).queryByRole('status')).toBeNull();
  });

  it('names the dataset behind the sculpture in the section that explains it', async () => {
    mockApi({});
    await renderAt('/');
    const section = screen.getByRole('region', { name: 'Every held-out application, in glass' });
    expect(await within(section).findByText(/46,127 applications from the public Home Credit Default Risk dataset/)).toBeInTheDocument();
    expect(within(section).getByText(/Thresholds are illustrative project settings/)).toBeInTheDocument();
  });

  it('pulls the example case view apart into labelled layers', async () => {
    mockApi({});
    await renderAt('/');
    const section = screen.getByRole('region', { name: 'Score, policy and explanation, layer by layer' });
    expect([...section.querySelectorAll('.layered__tag')].map((tag) => tag.textContent)).toEqual(['Decision', 'Policy bands', 'Explanation']);
    expect(within(section).getByText(/Example output for a synthetic sample \(Sample B\)/)).toBeInTheDocument();
    // Under reduced motion (the test default) the layers simply stack.
    expect(section.querySelector('.layered__stage')).not.toHaveClass('is-3d');
  });
});

describe('Overview', () => {
  it('shows recorded decision counts, recent cases and the served policy from existing endpoints', async () => {
    mockApi({
      'GET /history': ({ searchParams }) => {
        const limit = Number(searchParams.get('limit'));
        const decision = searchParams.get('decision');
        if (limit === 1) return json({ items: [], total_count: { APPROVE: 84, MANUAL_REVIEW: 55, REJECT: 16 }[decision], limit, offset: 0 });
        return json({ items: [{ ...RECORD, calibrated_pd: 0.0549, decision: 'APPROVE', policy_version: 'illustrative_policy_v1' }], total_count: 155, limit, offset: 0 });
      },
      'POST /assess/simulate': () => json(SIMULATE_SAME),
      'GET /reviews/summary': () => json({ pending: 4, manual_review_total: 55, reviewed_total: 51, resolved: { APPROVE: 30, REJECT: 21 }, confirmed: 0, overrides: { low_side: 2, high_side: 1 }, automatic_decisions_total: 100, override_rate: 0.03, reason_categories: {} }),
    });
    await renderAt('/overview');
    expect(await screen.findByText('155')).toBeInTheDocument();
    expect(screen.getByText('54% of recorded decisions')).toBeInTheDocument();
    expect(await screen.findByText('5.49%')).toBeInTheDocument();
    expect(await screen.findByText('PD < 10%')).toBeInTheDocument();
    const reviews = screen.getByRole('region', { name: 'Underwriter decisions' });
    expect(await within(reviews).findByText('3.0%')).toBeInTheDocument();
    expect(within(reviews).getByRole('link', { name: 'Open queue' })).toHaveAttribute('href', '/review');
  });

  it('explains an unavailable ledger instead of showing zeros', async () => {
    mockApi({ 'GET /history': () => json({ detail: 'db down' }, 503), 'POST /assess/simulate': () => json(SIMULATE_SAME), 'GET /reviews/summary': () => json({ detail: 'db down' }, 503) });
    await renderAt('/overview');
    expect(await screen.findByText('Audit ledger unavailable')).toBeInTheDocument();
    expect(screen.queryByText('0')).toBeNull();
  });
});

describe('Cases visuals honesty', () => {
  const row = (n, pd, decision, policy_version) => ({
    assessment_id: `${String(n).padStart(8, '0')}-0000-0000-0000-000000000000`,
    created_at: '2026-09-30T19:17:00+00:00',
    raw_probability: 0.4,
    calibrated_pd: pd,
    risk_category: 'LOW',
    decision,
    model_version: 'xgboost_calibrated_v1',
    policy_version,
    bundle_id: 'champion-v1.0.0',
  });
  const historyWith = (items) => ({ searchParams }) => {
    const limit = Number(searchParams.get('limit'));
    if (limit === 1) return json({ items: [], total_count: 1, limit, offset: 0 });
    return json({ items, total_count: items.length, limit, offset: 0 });
  };

  it('draws threshold lines only for a single policy version the engine returned', async () => {
    mockApi({ 'GET /history': historyWith([row(1, 0.05, 'APPROVE', 'illustrative_policy_v1'), row(2, 0.15, 'MANUAL_REVIEW', 'illustrative_policy_v1')]), 'POST /assess/simulate': () => json(SIMULATE_SAME) });
    await renderAt('/cases');
    expect(await screen.findByText('Approve below 10%')).toBeInTheDocument();
  });

  it('shows no threshold lines for mixed policy versions', async () => {
    mockApi({ 'GET /history': historyWith([row(1, 0.05, 'APPROVE', 'illustrative_policy_v1'), row(2, 0.15, 'APPROVE', 'legacy_policy_v0')]), 'POST /assess/simulate': () => json(SIMULATE_SAME) });
    await renderAt('/cases');
    expect(await screen.findByText(/decided under different policy versions; thresholds not shown/)).toBeInTheDocument();
    expect(screen.queryByText('Approve below 10%')).toBeNull();
  });

  it('keeps the true PD when the meter clamps', async () => {
    mockApi({ 'GET /history': historyWith([row(1, 0.492, 'REJECT', 'illustrative_policy_v1')]), 'POST /assess/simulate': () => json(SIMULATE_SAME) });
    await renderAt('/cases');
    const table = await screen.findByRole('table', { name: 'Recorded assessments' });
    expect(await within(table).findByText('49.20%')).toBeInTheDocument();
    expect(within(table).getByRole('img', { name: '49.20%, beyond the 30% meter range' })).toBeInTheDocument();
  });
});

describe('Review workflow', () => {
  const SUMMARY_BODY = {
    pending: 7, manual_review_total: 12, reviewed_total: 9,
    resolved: { APPROVE: 3, REJECT: 2 }, confirmed: 2, overrides: { low_side: 1, high_side: 1 },
    automatic_decisions_total: 40, override_rate: 0.05, reason_categories: {},
  };
  const REVIEW = {
    review_id: 'r-1', assessment_id: CASE_ID, created_at: '2026-10-06T10:00:00+00:00', reviewer: 'a.underwriter',
    model_decision: 'MANUAL_REVIEW', final_decision: 'APPROVE', outcome_type: 'RESOLVED',
    reason_category: 'INCOME_VERIFIED', note: 'Payslips match the stated income.',
  };

  it('records the underwriter decision on a manual-review case after validating it', async () => {
    const api = mockApi({
      [`GET /history/${CASE_ID}`]: () => json(RECORD),
      'POST /assess/simulate': () => json(SIMULATE_SAME),
      [`POST /history/${CASE_ID}/review`]: ({ body }) => json({ ...REVIEW, ...body }, 201),
    });
    const user = userEvent.setup();
    await renderAt(`/cases/${CASE_ID}`);

    const panel = await screen.findByRole('region', { name: 'Record the underwriter’s decision' });
    await user.click(within(panel).getByRole('button', { name: 'Record decision' }));
    expect(within(panel).getByText('Choose the final decision.')).toBeInTheDocument();
    expect(within(panel).getByText(/Explain what you checked/)).toBeInTheDocument();
    expect(api.mock.calls.some(([url, init]) => url.endsWith('/review') && init?.method === 'POST')).toBe(false);

    await user.click(within(panel).getByRole('radio', { name: 'Approve' }));
    await user.selectOptions(within(panel).getByLabelText('Main reason'), 'INCOME_VERIFIED');
    await user.type(within(panel).getByLabelText('Note'), '  Payslips match the stated income.  ');
    await user.type(within(panel).getByLabelText('Reviewer'), 'a.underwriter');
    await user.click(within(panel).getByRole('button', { name: 'Record decision' }));

    const recorded = await screen.findByRole('region', { name: 'Reviewer decision' });
    expect(within(recorded).getByText('Resolved')).toBeInTheDocument();
    expect(within(recorded).getByText('Payslips match the stated income.')).toBeInTheDocument();
    expect(within(recorded).getByText('Income or employment verified')).toBeInTheDocument();
    const post = api.mock.calls.find(([url, init]) => url.endsWith(`/history/${CASE_ID}/review`) && init?.method === 'POST');
    expect(JSON.parse(post[1].body)).toEqual({ final_decision: 'APPROVE', reason_category: 'INCOME_VERIFIED', note: 'Payslips match the stated income.', reviewer: 'a.underwriter' });
    // The next step is done, and the model's recorded decision is still shown.
    expect(screen.queryByRole('heading', { name: 'Route to an underwriter' })).toBeNull();
    expect(within(screen.getByRole('region', { name: 'Assessment outcome' })).getByText('Manual review')).toBeInTheDocument();
  });

  it('keeps overrides of automatic decisions behind a button and names their direction', async () => {
    mockApi({ [`GET /history/${CASE_ID}`]: () => json({ ...RECORD, decision: 'APPROVE', calibrated_pd: 0.05 }), 'POST /assess/simulate': () => json(SIMULATE_SAME) });
    const user = userEvent.setup();
    await renderAt(`/cases/${CASE_ID}`);

    const panel = await screen.findByRole('region', { name: 'Reviewer decision' });
    expect(within(panel).queryByRole('button', { name: 'Record decision' })).toBeNull();
    await user.click(within(panel).getByRole('button', { name: 'Confirm or override' }));
    await user.click(within(panel).getByRole('radio', { name: 'Reject' }));
    expect(within(panel).getByText('High-side override')).toBeInTheDocument();
    expect(within(panel).getByText('Declined although the policy said approve.')).toBeInTheDocument();
  });

  it('shows a recorded review instead of the form, and explains a conflicting one', async () => {
    mockApi({ [`GET /history/${CASE_ID}`]: () => json({ ...RECORD, review: { ...REVIEW, final_decision: 'REJECT', reason_category: 'AFFORDABILITY' } }), 'POST /assess/simulate': () => json(SIMULATE_SAME) });
    await renderAt(`/cases/${CASE_ID}`);
    const panel = await screen.findByRole('region', { name: 'Reviewer decision' });
    expect(within(panel).getByText('Affordability concern')).toBeInTheDocument();
    expect(within(panel).getByText('a.underwriter')).toBeInTheDocument();
    expect(within(panel).queryByRole('button', { name: 'Record decision' })).toBeNull();
    // A decline by the underwriter shows the reasons the applicant would be given.
    expect(screen.getByRole('region', { name: 'Principal reasons' })).toBeInTheDocument();
  });

  it('says nothing was replaced when another reviewer got there first', async () => {
    mockApi({
      [`GET /history/${CASE_ID}`]: () => json(RECORD),
      'POST /assess/simulate': () => json(SIMULATE_SAME),
      [`POST /history/${CASE_ID}/review`]: () => json({ detail: 'A reviewer decision is already recorded for this case.' }, 409),
    });
    const user = userEvent.setup();
    await renderAt(`/cases/${CASE_ID}`);
    const panel = await screen.findByRole('region', { name: 'Record the underwriter’s decision' });
    await user.click(within(panel).getByRole('radio', { name: 'Reject' }));
    await user.selectOptions(within(panel).getByLabelText('Main reason'), 'AFFORDABILITY');
    await user.type(within(panel).getByLabelText('Note'), 'Repayments are too high for this income.');
    await user.type(within(panel).getByLabelText('Reviewer'), 'b.reviewer');
    await user.click(within(panel).getByRole('button', { name: 'Record decision' }));
    expect(await within(panel).findByText('Already reviewed')).toBeInTheDocument();
  });

  it('lists the queue oldest first with the data check, plus workload and recent decisions', async () => {
    const api = mockApi({
      'GET /reviews/summary': () => json(SUMMARY_BODY),
      'GET /reviews': () => json([{ ...REVIEW, model_decision: 'REJECT', final_decision: 'APPROVE', outcome_type: 'LOW_SIDE_OVERRIDE', calibrated_pd: 0.24, policy_version: 'illustrative_policy_v1' }]),
      'GET /history': ({ searchParams }) => json({
        items: [
          { ...RECORD, ood_severity: 'HIGH', review_final_decision: null, review_outcome_type: null },
          { ...RECORD, assessment_id: '11111111-0000-0000-0000-000000000000', ood_severity: null },
        ],
        total_count: 2, limit: Number(searchParams.get('limit')), offset: 0,
      }),
      'POST /assess/simulate': () => json(SIMULATE_SAME),
    });
    await renderAt('/review');

    expect(await screen.findByRole('heading', { level: 1, name: 'Review queue' })).toBeInTheDocument();
    expect(await screen.findByText('of 12 manual-review cases')).toBeInTheDocument();
    expect(screen.getByText('5.0%')).toBeInTheDocument();
    const queue = await screen.findByRole('table', { name: 'Cases waiting for review, oldest first' });
    expect(within(queue).getByText('Far outside')).toBeInTheDocument();
    expect(within(queue).getByText('Not checked')).toBeInTheDocument();
    const historyCall = api.mock.calls.find(([url]) => url.includes('/history?'));
    expect(historyCall[0]).toMatch(/review_status=pending/);
    expect(historyCall[0]).toMatch(/sort=oldest/);
    const recent = await screen.findByRole('table', { name: 'Most recent reviewer decisions' });
    expect(within(recent).getByText('Low-side override')).toBeInTheDocument();
  });

  it('says when the queue is clear', async () => {
    mockApi({
      'GET /reviews/summary': () => json({ ...SUMMARY_BODY, pending: 0 }),
      'GET /reviews': () => json([]),
      'GET /history': () => json({ items: [], total_count: 0, limit: 25, offset: 0 }),
      'POST /assess/simulate': () => json(SIMULATE_SAME),
    });
    await renderAt('/review');
    expect(await screen.findByText('The queue is clear')).toBeInTheDocument();
    expect(await screen.findByText('No reviews recorded yet')).toBeInTheDocument();
  });
});

describe('Monitoring', () => {
  const bins = Array.from({ length: 10 }, (_, i) => ({
    bin_index: i, lower_edge: i === 0 ? null : 0.02 + i * 0.01, upper_edge: i === 9 ? null : 0.03 + i * 0.01,
    expected_proportion: 0.1, actual_proportion: i === 9 ? 0.5 : 0.0556, psi_contribution: 0.01,
  }));
  const REPORT = {
    sample_size: 180, sample_status: 'indicative', min_sample: 50, indicative_below: 200, mean_pd: 0.1712,
    features: [
      { feature: 'credit_to_income', psi: 0.412, status: 'significant_shift', current_median: 5.1, reference_median: 3.26, current_count: 180 },
      { feature: 'AMT_INCOME_TOTAL', psi: 0.04, status: 'stable', current_median: 150000, reference_median: 147150, current_count: 180 },
    ],
    prediction: { psi: 0.31, status: 'significant_shift', interpretation: 'Significant distribution shift (PSI >= 0.20); investigation recommended.', reference_mean: 0.0802, reference_median: 0.07, bin_details: bins },
    decision_mix: { current: { APPROVE: 0.5, MANUAL_REVIEW: 0.37, REJECT: 0.13 }, reference: { APPROVE: 0.7388, MANUAL_REVIEW: 0.2171, REJECT: 0.0442 } },
    ood: { checked: 20, flagged: 3, rate: 0.15, by_severity: { NORMAL: 17, MODERATE: 2, HIGH: 1 } },
    window: { requested: 500, first_recorded_at: '2026-10-05T19:00:00+00:00', last_recorded_at: '2026-10-06T10:00:00+00:00' },
    reference: { version: 'monitoring_reference_v1', generated_at: '2026-10-06T03:11:00+00:00', source: { path: 'data/evaluation/test_benchmark.csv.gz', sha256: 'x', rows: 46127 }, bundle_id: 'champion-v1.0.0', policy_version: 'illustrative_policy_v1' },
    realized_performance: { status: 'INSUFFICIENT_DATA', sample_size: 4, min_required: 30, alert_level: 'INFO', message: '' },
  };

  it('shows input and prediction drift against the reference, with honest sample caveats', async () => {
    const api = mockApi({ 'GET /monitoring/summary': () => json(REPORT) });
    const user = userEvent.setup();
    await renderAt('/monitoring');

    expect(await screen.findByRole('heading', { level: 1, name: 'Monitoring' })).toBeInTheDocument();
    expect(await screen.findByText('Indicative only')).toBeInTheDocument();
    expect(screen.getByText('0.310')).toBeInTheDocument();
    expect(screen.getByText('Reference 8.02%')).toBeInTheDocument();
    expect(screen.getByText('3 of 20 checked cases')).toBeInTheDocument();

    const drift = screen.getByRole('table', { name: 'Input drift by feature' });
    const rows = within(drift).getAllByRole('row').slice(1).map((r) => r.textContent);
    expect(rows[0]).toContain('Credit-to-income ratio');
    expect(rows[0]).toContain('5.10×');
    expect(rows[0]).toContain('Significant shift');
    expect(within(drift).getByRole('img', { name: 'PSI 0.412, beyond the 0.4 axis' })).toBeInTheDocument();
    expect(screen.getByRole('table', { name: 'Reference vs recent cases by PD decile' })).toBeInTheDocument();
    expect(screen.getByRole('img', { name: /Recent cases: Approve 50.0%, Manual review 37.0%, Reject 13.0%/ })).toBeInTheDocument();
    expect(screen.getByText(/4/, { selector: '.monitor-progress .ds-num' })).toBeInTheDocument();
    expect(screen.getByText('46,127 held-out applications')).toBeInTheDocument();

    await user.click(screen.getByRole('radio', { name: 'Last 100' }));
    expect(api.mock.calls.some(([url]) => url.includes('/monitoring/summary?window=100'))).toBe(true);
  });

  it('withholds drift on a tiny sample instead of showing noisy PSI', async () => {
    mockApi({ 'GET /monitoring/summary': () => json({ ...REPORT, sample_size: 12, sample_status: 'insufficient', features: [], prediction: null }) });
    await renderAt('/monitoring');
    expect(await screen.findByText('Too few cases to measure drift')).toBeInTheDocument();
    expect(screen.getByText('Not computed for this sample.')).toBeInTheDocument();
    expect(screen.queryByRole('table', { name: 'Reference vs recent cases by PD decile' })).toBeNull();
  });

  it('explains when monitoring is unavailable', async () => {
    mockApi({ 'GET /monitoring/summary': () => json({ detail: 'Monitoring reference not found. Run: PYTHONPATH=. python scripts/build_monitoring_reference.py' }, 503) });
    await renderAt('/monitoring');
    expect(await screen.findByText('Monitoring unavailable')).toBeInTheDocument();
  });
});

describe('Champion vs challenger', () => {
  const SHADOW = {
    assessment_id: CASE_ID, created_at: '2026-09-30T19:17:01+00:00', bundle_id: 'challenger-v2.0.0', bundle_hash: '5d35146f5c53aa',
    raw_probability: 0.7, calibrated_pd: 0.2318, decision: 'REJECT', history_provided: true, latency_ms: 9.4,
  };
  const metric = (roc_auc, pr_auc) => ({ roc_auc, pr_auc, ks: 0.3, brier: 0.07, ece: 0.003, mean_pd: 0.08, observed_rate: 0.0807, rows: 46127 });
  const SUMMARY_OK = {
    enabled: true,
    status: 'ok',
    challenger: { bundle_id: 'challenger-v2.0.0', bundle_hash: '5d35146f5c53aa', model_version: 'xgboost_history_v2', feature_pipeline_version: 'features_v2.0.0' },
    offline: {
      metrics: {
        test_split: 'same 46,127 held-out applications as v1',
        champion_v1: metric(0.6813, 0.1607),
        challenger_v2_with_history: metric(0.7311, 0.2068),
        challenger_v2_history_not_provided: metric(0.6795, 0.161),
        subgroup_with_bureau_history: { champion_v1: metric(0.677, 0.15), challenger_v2: { ...metric(0.7304, 0.2), rows: 39554 } },
        training: { features: 70, history_features: Array(15).fill('x'), constrained: true, max_depth: 4, trees: 649, constraint_cost_validation_auc: 0.0014, monotone_constraints: { a: 1, b: 1 } },
      },
      gates: { all_passed: true, evaluated_at: '2026-10-10T20:04:57+00:00', gates: { 'Discrimination Performance Gate': { passed: true, reasons: ['ROC-AUC=0.7311 >= 0.6800'] } } },
    },
    live: {
      window: 1000, scored: 4, history_provided_share: 0.25, agreement_rate: 0.75,
      decision_matrix: { APPROVE: { APPROVE: 2, MANUAL_REVIEW: 0, REJECT: 0 }, MANUAL_REVIEW: { APPROVE: 0, MANUAL_REVIEW: 1, REJECT: 1 }, REJECT: { APPROVE: 0, MANUAL_REVIEW: 0, REJECT: 0 } },
      mean_pd: { champion: 0.1, challenger: 0.12 }, pd_difference: { p10: -0.01, p50: 0.02, p90: 0.08 }, latency_ms: { p50: 9.6, p95: 14.2 },
      disagreements: [{ assessment_id: CASE_ID, created_at: '2026-09-30T19:17:00+00:00', champion: { pd: 0.1543, decision: 'MANUAL_REVIEW' }, challenger: { pd: 0.2318, decision: 'REJECT' }, history_provided: true }],
      realized: { matured: 3, status: 'insufficient' },
    },
  };

  it('shows the shadow score on the case without changing the recorded decision', async () => {
    mockApi({ [`GET /history/${CASE_ID}`]: () => json({ ...RECORD, shadow: SHADOW }), 'POST /assess/simulate': () => json(SIMULATE_SAME) });
    await renderAt(`/cases/${CASE_ID}`);
    const panel = await screen.findByRole('region', { name: 'Challenger (shadow)' });
    expect(within(panel).getByText('Differs')).toBeInTheDocument();
    expect(within(panel).getByText('23.18%')).toBeInTheDocument();
    expect(within(panel).getByText('+7.75 pp')).toBeInTheDocument();
    expect(within(panel).getByText('Reject')).toBeInTheDocument();
    expect(panel).toHaveTextContent('Not used for this decision');
    expect(within(screen.getByRole('region', { name: 'Assessment outcome' })).getByText('Manual review')).toBeInTheDocument();
  });

  it('says so when a case was not shadow-scored', async () => {
    mockApi({ [`GET /history/${CASE_ID}`]: () => json({ ...RECORD, shadow: null }), 'POST /assess/simulate': () => json(SIMULATE_SAME) });
    await renderAt(`/cases/${CASE_ID}`);
    const panel = await screen.findByRole('region', { name: 'Challenger (shadow)' });
    expect(within(panel).getByText('Not shadow-scored')).toBeInTheDocument();
  });

  it('compares offline test metrics, live agreement and disagreements', async () => {
    const api = mockApi({ 'GET /mlops/shadow/summary': () => json(SUMMARY_OK) });
    const user = userEvent.setup();
    await renderAt('/challenger');

    expect(await screen.findByRole('heading', { level: 1, name: 'Champion vs challenger' })).toBeInTheDocument();
    expect(await screen.findByRole('table', { name: 'Test metrics by model' })).toBeInTheDocument();
    expect(screen.getByText('Champion 0.681 · same held-out test set')).toBeInTheDocument();
    expect(screen.getByText('75.0%')).toBeInTheDocument();

    const metrics = screen.getByRole('table', { name: 'Test metrics by model' });
    const auc = within(metrics).getByRole('row', { name: /ROC-AUC/ });
    expect(within(auc).getByText('0.731')).toHaveClass('is-better');

    const matrix = screen.getByRole('table', { name: 'Champion decision by challenger decision' });
    expect(within(matrix).getAllByRole('row')).toHaveLength(4);
    const disagreements = screen.getByRole('table', { name: 'Recent champion and challenger disagreements' });
    expect(within(disagreements).getByRole('link', { name: '802f9a9a' })).toHaveAttribute('href', `/cases/${CASE_ID}`);
    expect(screen.getByText('All gates passed')).toBeInTheDocument();
    expect(screen.getByText(/CHAMPION_BUNDLE_DIR=/)).toBeInTheDocument();

    await user.click(screen.getByRole('radio', { name: 'Last 100' }));
    await screen.findByRole('table', { name: 'Test metrics by model' });
    const windows = api.mock.calls.map(([url]) => new URL(url)).filter((u) => u.pathname === '/mlops/shadow/summary').map((u) => u.searchParams.get('window'));
    expect(windows).toEqual(['1000', '100']);
  });

  it('explains an empty comparison instead of showing zeros', async () => {
    mockApi({ 'GET /mlops/shadow/summary': () => json({ ...SUMMARY_OK, status: 'no_scores', live: { ...SUMMARY_OK.live, scored: 0, agreement_rate: null, history_provided_share: null, latency_ms: null, disagreements: [] } }) });
    await renderAt('/challenger');
    expect(await screen.findByText('No shadow scores yet')).toBeInTheDocument();
    expect(screen.queryByRole('table', { name: 'Champion decision by challenger decision' })).toBeNull();
  });
});

describe('Sidebar rail', () => {
  const CHAMPION = { status: 'champion_active_unregistered_db', bundle_id: 'champion-v1.0.0', bundle_hash: 'abc', manifest: { policy_version: 'illustrative_policy_v1' } };
  const FOUND = { assessment_id: '9a9a5862-37c9-4dee-83fc-fef5df7a011c', created_at: '2026-10-11T18:58:00+00:00', decision: 'REJECT', calibrated_pd: 0.23, risk_category: 'HIGH' };

  it('lists every page, shows the live review count, and expands on hover', async () => {
    mockApi({ 'GET /reviews/summary': () => json({ pending: 4 }), 'GET /mlops/champion': () => json(CHAMPION) });
    const user = userEvent.setup();
    await renderAt('/assess');

    const nav = screen.getByRole('navigation', { name: 'Primary' });
    expect(within(nav).getAllByRole('link').map((a) => a.getAttribute('href'))).toEqual(
      ['/overview', '/assess', '/cases', '/review', '/guide', '/model', '/monitoring', '/challenger', '/pricing'],
    );
    expect(await within(nav).findByRole('link', { name: 'Review queue, 4 waiting' })).toBeInTheDocument();

    const rail = screen.getByTestId('app-rail');
    expect(rail).not.toHaveClass('is-expanded');
    await user.hover(rail);
    expect(rail).toHaveClass('is-expanded');
    expect(await screen.findByText('champion-v1.0.0')).toBeInTheDocument();
    expect(screen.getByText('illustrative_policy_v1')).toBeInTheDocument();
  });

  it('hides the count when nothing is waiting and loads the status card only once opened', async () => {
    const api = mockApi({ 'GET /reviews/summary': () => json({ pending: 0 }), 'GET /mlops/champion': () => json(CHAMPION) });
    await renderAt('/assess');
    const nav = screen.getByRole('navigation', { name: 'Primary' });
    await vi.waitFor(() => expect(api.mock.calls.some(([url]) => url.includes('/reviews/summary'))).toBe(true));
    expect(within(nav).queryByRole('link', { name: /waiting/ })).toBeNull();
    expect(api.mock.calls.some(([url]) => url.includes('/mlops/champion'))).toBe(false);
  });

  it('searches pages and cases from ⌘K and opens the result', async () => {
    const api = mockApi({
      'GET /reviews/summary': () => json({ pending: 0 }),
      'GET /mlops/champion': () => json(CHAMPION),
      'GET /history': ({ searchParams }) => json({ items: searchParams.get('q') === '9a9a' ? [FOUND] : [], total_count: 1, limit: 5, offset: 0 }),
    });
    const user = userEvent.setup();
    await renderAt('/assess');

    await user.keyboard('{Meta>}k{/Meta}');
    const box = screen.getByRole('combobox', { name: 'Search cases and pages' });
    expect(box).toHaveFocus();
    expect(screen.getByTestId('app-rail')).toHaveClass('is-expanded');

    await user.type(box, 'moni');
    expect(screen.getByRole('option', { name: /Monitoring/ })).toBeInTheDocument();

    await user.clear(box);
    await user.type(box, '9a9a');
    expect(await screen.findByRole('option', { name: /9a9a5862/ })).toBeInTheDocument();
    expect(api.mock.calls.some(([url]) => url.includes('/history?') && url.includes('q=9a9a'))).toBe(true);
    await user.keyboard('{Enter}');
    expect(screen.getByTestId('location')).toHaveTextContent(`/cases/${FOUND.assessment_id}`);
    expect(box).toHaveValue('');
  });
});
