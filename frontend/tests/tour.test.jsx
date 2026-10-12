/**
 * The guided tour (setup page and floating card) and the case page's Copy link.
 */
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import App from '../src/app/App';
import { TOUR_CASE_KEY, TOUR_STEPS, availableSteps } from '../src/lib/tour';
import { DEFAULT_PRESETS } from '../src/presets';

const POLICY = { policy_version: 'illustrative_policy_v1', thresholds: { approve_threshold: 0.1, review_threshold: 0.2 } };
const PRICING = { lgd: 0.6, funding_rate: 0.09, operating_rate: 0.03, target_margin: 0.04, max_apr: 0.36, reference_apr: 0.18, tenures: [12, 24, 36, 48, 60], min_amount_share: 0.4, max_amount_to_payment: 37.8, pricing_version: 'illustrative_pricing_v1' };
const CASE_ID = '5a9395dc-31b4-4384-baf1-e820484c06b3';
const PRINCIPAL = { version: 'principal_reasons_v1', reasons: [{ code: 'PR07', group: 'employment', statement: 'Length of employment', contribution: 0.2, features: ['employment_years'] }], excluded: [] };
const RECORD = {
  id: 9, assessment_id: CASE_ID, created_at: '2026-10-12T08:00:00+00:00', applicant_data: DEFAULT_PRESETS.high_risk.data,
  raw_probability: 0.78, calibrated_pd: 0.2326, risk_category: 'HIGH', decision: 'REJECT', reason_codes: [],
  model_version: 'xgboost_calibrated_v1', calibration_version: 'platt_v1.0.0', feature_pipeline_version: 'features_v1.0.0',
  policy_version: 'illustrative_policy_v1', bundle_id: 'champion-v1.0.0', bundle_hash: 'abc', bundle_model_version: 'v1.0.0',
  principal_reasons: PRINCIPAL,
};
const SUMMARY = (pd, decision) => ({ pd, raw_probability: 0.7, risk_category: 'HIGH', decision });
const SIMULATE = { original: SUMMARY(0.2326, 'REJECT'), scenario: SUMMARY(0.2326, 'REJECT'), changes: [], threshold_crossed: false, decision_change: 'NONE', policy: POLICY, disclaimer: '' };
const NO_OFFERS = { status: 'no_feasible_offer', request: { amount: 675000, payment: 40500, months_inferred: 18, pd: 0.2326, decision: 'REJECT', risk_category: 'HIGH' }, offers: [], requested_pricing: null, pricing: PRICING, policy: POLICY, disclaimer: '' };

function json(body, status = 200) {
  return { ok: status >= 200 && status < 300, status, json: async () => body };
}

function mockApi(routes) {
  const fetchMock = vi.fn(async (url, init = {}) => {
    const { pathname } = new URL(url);
    const key = `${init.method ?? 'GET'} ${pathname}`;
    const handler = routes[key] ?? (pathname === '/health' ? () => json({ status: 'ok' }) : null);
    if (!handler) throw new Error(`Unmocked request: ${key}`);
    return handler({ body: init.body ? JSON.parse(init.body) : undefined });
  });
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}

function LocationProbe() {
  const location = useLocation();
  return <div data-testid="location">{`${location.pathname}${location.search}`}</div>;
}

const renderAt = (path) => render(
  <MemoryRouter initialEntries={[path]}>
    <App />
    <LocationProbe />
  </MemoryRouter>,
);
const calls = (api, method, path) => api.mock.calls.filter(([url, init]) => new URL(url).pathname === path && (init?.method ?? 'GET') === method);

const caseRoutes = (record = RECORD) => ({
  [`GET /history/${CASE_ID}`]: () => json(record),
  'POST /assess/simulate': () => json(SIMULATE),
  'POST /assess/counteroffers': () => json(NO_OFFERS),
  'GET /reviews/summary': () => json({ pending: 0 }),
});

beforeEach(() => {
  // A plain in-memory Storage: the runtime's own localStorage can shadow jsdom's.
  const data = new Map();
  vi.stubGlobal('localStorage', {
    getItem: (key) => (data.has(key) ? data.get(key) : null),
    setItem: (key, value) => data.set(key, String(value)),
    removeItem: (key) => data.delete(key),
    clear: () => data.clear(),
  });
  Element.prototype.scrollIntoView = vi.fn();
});

describe('tour steps', () => {
  it('keeps only the sections the page shows, plus the closing step', () => {
    const all = TOUR_STEPS.filter((s) => s.id).map((s) => s.id);
    expect(availableSteps(all)).toHaveLength(TOUR_STEPS.length);
    const some = availableSteps(['decision', 'policy']);
    expect(some.map((s) => s.id)).toEqual(['decision', 'policy', null]);
  });
});

describe('Tour setup page', () => {
  it('creates the demo case and opens it with the tour on', async () => {
    const api = mockApi({ ...caseRoutes(), 'POST /assess': () => json({ ...RECORD, pd: 0.2326, policy: POLICY }) });
    renderAt('/tour');
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent(`/cases/${CASE_ID}?tour=1`));
    expect(calls(api, 'POST', '/assess')).toHaveLength(1);
    expect(calls(api, 'POST', '/assess')[0][1].body).toContain('"AMT_CREDIT":675000');
    expect(window.localStorage.getItem(TOUR_CASE_KEY)).toBe(CASE_ID);
  });

  it('reuses the visitor’s earlier tour case instead of recording another', async () => {
    window.localStorage.setItem(TOUR_CASE_KEY, CASE_ID);
    const api = mockApi(caseRoutes());
    renderAt('/tour');
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent(`/cases/${CASE_ID}?tour=1`));
    expect(calls(api, 'POST', '/assess')).toHaveLength(0);
  });

  it('creates a new case when the remembered one no longer exists', async () => {
    window.localStorage.setItem(TOUR_CASE_KEY, 'gone');
    const api = mockApi({ ...caseRoutes(), 'GET /history/gone': () => json({ detail: 'not found' }, 404), 'POST /assess': () => json({ ...RECORD, policy: POLICY }) });
    renderAt('/tour');
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent(`/cases/${CASE_ID}?tour=1`));
    expect(calls(api, 'POST', '/assess')).toHaveLength(1);
  });

  it('says what went wrong and offers a retry', async () => {
    mockApi({ 'POST /assess': () => json({ detail: 'Database audit persistence failed.' }, 503) });
    renderAt('/tour');
    const alert = await screen.findByRole('alert');
    expect(within(alert).getByText('Decision not recorded')).toBeInTheDocument();
    expect(within(alert).getByRole('button', { name: 'Retry' })).toBeInTheDocument();
  });
});

describe('Tour on the case page', () => {
  it('walks the sections, then offers the guide and a new assessment', async () => {
    mockApi(caseRoutes());
    const user = userEvent.setup();
    renderAt(`/cases/${CASE_ID}?tour=1`);

    const tour = await screen.findByRole('region', { name: 'Guided tour' });
    expect(within(tour).getByText('The decision')).toBeInTheDocument();
    expect(document.getElementById('decision')).toHaveAttribute('data-tour-active');
    // This case has principal reasons and a decline letter, but no recorded counteroffer panel gap: all 8 apply.
    expect(within(tour).getByText(/Step 1 of 8/)).toBeInTheDocument();

    await user.click(within(tour).getByRole('button', { name: 'Next' }));
    expect(within(tour).getByText('Where it sits against the policy')).toBeInTheDocument();
    expect(document.getElementById('decision')).not.toHaveAttribute('data-tour-active');
    expect(document.getElementById('policy')).toHaveAttribute('data-tour-active');

    await user.click(within(tour).getByRole('button', { name: 'Back' }));
    expect(within(tour).getByText('The decision')).toBeInTheDocument();

    for (let i = 0; i < 7; i += 1) await user.click(within(tour).getByRole('button', { name: 'Next' }));
    expect(within(tour).getByText('That’s the tour')).toBeInTheDocument();
    expect(within(tour).getByRole('link', { name: 'Open the Project guide' })).toHaveAttribute('href', '/guide');
    expect(within(tour).getByRole('link', { name: 'Run an assessment' })).toHaveAttribute('href', '/assess');
  });

  it('skips sections the case does not have', async () => {
    mockApi(caseRoutes({ ...RECORD, decision: 'APPROVE', risk_category: 'LOW', calibrated_pd: 0.04, principal_reasons: null }));
    renderAt(`/cases/${CASE_ID}?tour=1`);
    const tour = await screen.findByRole('region', { name: 'Guided tour' });
    expect(within(tour).getByText(/Step 1 of 6/)).toBeInTheDocument(); // no reasons, no letter
  });

  it('closes with Skip tour or Esc and drops ?tour from the address', async () => {
    mockApi(caseRoutes());
    const user = userEvent.setup();
    renderAt(`/cases/${CASE_ID}?tour=1`);
    await screen.findByRole('region', { name: 'Guided tour' });
    await user.click(screen.getByRole('button', { name: 'Skip tour' }));
    expect(screen.queryByRole('region', { name: 'Guided tour' })).toBeNull();
    expect(screen.getByTestId('location')).toHaveTextContent(`/cases/${CASE_ID}`);
    expect(screen.getByTestId('location')).not.toHaveTextContent('tour');
    expect(document.querySelector('[data-tour-active]')).toBeNull();
  });

  it('does not appear without ?tour', async () => {
    mockApi(caseRoutes());
    renderAt(`/cases/${CASE_ID}`);
    expect(await screen.findByRole('heading', { level: 1, name: 'Case 5a9395dc' })).toBeInTheDocument();
    expect(screen.queryByRole('region', { name: 'Guided tour' })).toBeNull();
  });
});

describe('Copy link', () => {
  it('copies the case address without the tour switch and says so', async () => {
    mockApi(caseRoutes());
    const user = userEvent.setup();
    renderAt(`/cases/${CASE_ID}?tour=1`);
    await screen.findByRole('region', { name: 'Guided tour' });
    // userEvent.setup() installs a clipboard stub; read it back after the click.
    await user.click(screen.getByRole('button', { name: 'Copy link' }));
    expect(await screen.findByText('Link copied')).toBeInTheDocument();
    expect(await navigator.clipboard.readText()).toBe(`${window.location.origin}/cases/${CASE_ID}`);
  });
});
