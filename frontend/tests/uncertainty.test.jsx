import '@testing-library/jest-dom/vitest';
import { cleanup, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';

import App from '../src/app/App';
import PdBandBar from '../src/design/viz/PdBandBar';
import { boundsText, driversText, flipInputs, flipText, joinList, rangeText, reachableText, uncertaintyMeta } from '../src/lib/uncertainty';
import { DEFAULT_PRESETS } from '../src/presets';

const POLICY = { policy_version: 'illustrative_policy_v1', thresholds: { approve_threshold: 0.1, review_threshold: 0.2 } };
const CASE_ID = '802f9a9a-79d0-4811-84ee-3ec1084c1ce4';
const SUMMARY = (pd, decision) => ({ pd, raw_probability: 0.6, risk_category: 'MEDIUM', decision });
const SIMULATE_SAME = { original: SUMMARY(0.1953, 'MANUAL_REVIEW'), scenario: SUMMARY(0.1953, 'MANUAL_REVIEW'), changes: [], threshold_crossed: false, decision_change: 'NONE', policy: POLICY, disclaimer: '' };

const RECORD = {
  id: 1, assessment_id: CASE_ID, created_at: '2026-09-30T19:17:00+00:00', applicant_data: DEFAULT_PRESETS.medium_risk.data,
  raw_probability: 0.6531, calibrated_pd: 0.1953, risk_category: 'MEDIUM', decision: 'MANUAL_REVIEW',
  reason_codes: [{ feature: 'AMT_GOODS_PRICE', direction: 'increases_risk', shap_value: 0.2279, reason: '' }],
  model_version: 'xgboost_calibrated_v1', calibration_version: 'platt_v1.0.0', feature_pipeline_version: 'features_v1.0.0',
  policy_version: 'illustrative_policy_v1', bundle_id: 'champion-v1.0.0', bundle_hash: '6638420e4c05', bundle_model_version: 'v1.0.0',
};

const AMBIGUOUS = {
  status: 'ok', method_version: 'uncertainty_v1', band_ambiguous: true, drivers: ['input_sensitivity', 'calibration'],
  calibration: { low: 0.1931, high: 0.2062 },
  sensitivity: {
    low: 0.1884, high: 0.2184, inputs: ['income', 'credit amount', 'annuity', 'goods price'], steps: ['-1%', '+1%'],
    flips: [{ input: 'AMT_CREDIT', label: 'credit amount', change: '-1%', pd: 0.2031, decision: 'REJECT' }, { input: 'AMT_GOODS_PRICE', label: 'goods price', change: '+1%', pd: 0.2184, decision: 'REJECT' }],
  },
  range: { low: 0.1884, high: 0.2184, width: 0.03 }, thresholds_crossed: [0.2], decisions_reachable: ['MANUAL_REVIEW', 'REJECT'],
};
const STABLE = {
  status: 'ok', method_version: 'uncertainty_v1', band_ambiguous: false, drivers: [],
  calibration: { low: 0.1371, high: 0.1372 }, sensitivity: { low: 0.1371, high: 0.1429, inputs: ['income', 'credit amount'], steps: ['-1%', '+1%'], flips: [] },
  range: { low: 0.1371, high: 0.1429, width: 0.0058 }, thresholds_crossed: [], decisions_reachable: ['MANUAL_REVIEW'],
};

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

function renderAt(path) {
  return render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>);
}

function caseApi(uncertainty, overrides = {}) {
  return mockApi({
    [`GET /history/${CASE_ID}`]: () => json({ ...RECORD, ...overrides, ...(uncertainty === undefined ? {} : { uncertainty }) }),
    'POST /assess/simulate': () => json(SIMULATE_SAME),
    'GET /reviews/summary': () => json({ pending: 0 }),
  });
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe('range helpers', () => {
  it('describes the range, its sources and the inputs that would move the case', () => {
    expect(uncertaintyMeta(AMBIGUOUS)).toMatchObject({ status: 'warn', short: 'Near a threshold' });
    expect(uncertaintyMeta(STABLE)).toMatchObject({ status: 'ok', label: 'Stable within its band' });
    expect(uncertaintyMeta({ status: 'unavailable' })).toMatchObject({ status: 'neutral', short: 'Unavailable' });
    expect(uncertaintyMeta(null)).toBeNull();
    expect(rangeText(AMBIGUOUS)).toBe('18.8% to 21.8%');
    expect(driversText(AMBIGUOUS)).toBe('small errors in the reported amounts and how the calibration curve fits the validation data at this score');
    expect(driversText({ drivers: ['calibration'] })).toBe('how the calibration curve fits the validation data at this score');
    expect(driversText({ drivers: [] })).toBeNull();
    expect(flipText(AMBIGUOUS.sensitivity.flips[0])).toBe('A 1% lower credit amount gives a PD of 20.3% (reject).');
    expect(flipText(AMBIGUOUS.sensitivity.flips[1])).toBe('A 1% higher goods price gives a PD of 21.8% (reject).');
    expect(reachableText(AMBIGUOUS)).toBe('manual review or reject');
    expect(flipInputs(AMBIGUOUS)).toBe('credit amount and goods price');
    expect(flipInputs(STABLE)).toBeNull();
    expect(boundsText(0.2175, 0.2184)).toBe('21.8%');
    expect(boundsText(0.1884, 0.2144)).toBe('18.8% to 21.4%');
    expect(joinList(['income', 'credit amount', 'annuity'])).toBe('income, credit amount and annuity');
    expect(joinList(['income'])).toBe('income');
  });
});

describe('PdBandBar range', () => {
  it('draws the range on the track and says it in the description', () => {
    render(<PdBandBar pd={0.1953} thresholds={POLICY.thresholds} policyVersion="illustrative_policy_v1" range={{ low: 0.1884, high: 0.2184 }} />);
    expect(screen.getByTestId('pd-range')).toBeInTheDocument();
    expect(screen.getByText(/Plausible range 18\.8% to 21\.8%\./)).toBeInTheDocument();
  });

  it('draws nothing extra without a range', () => {
    render(<PdBandBar pd={0.1953} thresholds={POLICY.thresholds} policyVersion="illustrative_policy_v1" />);
    expect(screen.queryByTestId('pd-range')).toBeNull();
    expect(screen.queryByText(/Plausible range/)).toBeNull();
  });
});

describe('Case page: decision stability', () => {
  it('flags a case that could land in another band, with the figures to check first', async () => {
    caseApi(AMBIGUOUS);
    renderAt(`/cases/${CASE_ID}`);
    const panel = await screen.findByRole('region', { name: 'Decision stability' });
    expect(within(panel).getByText('Could land in another band')).toBeInTheDocument();
    expect(within(panel).getByText(/18\.8% to 21\.8%, which reaches manual review or reject/)).toBeInTheDocument();
    expect(within(panel).getByText('A 1% lower credit amount gives a PD of 20.3% (reject).')).toBeInTheDocument();
    expect(within(panel).getByText(/not risk the model can’t see/)).toBeInTheDocument();
    expect(within(panel).getByText(/small errors in income, credit amount, annuity and goods price/)).toBeInTheDocument();
    expect(await screen.findByTestId('pd-range')).toBeInTheDocument();
    expect(screen.getByText(/Close to a policy threshold: this case could land in manual review or reject\. Check the credit amount and goods price first/)).toBeInTheDocument();
  });

  it('says a steady case stays in its band and adds no warning', async () => {
    caseApi(STABLE);
    renderAt(`/cases/${CASE_ID}`);
    const panel = await screen.findByRole('region', { name: 'Decision stability' });
    expect(within(panel).getByText('Stable within its band')).toBeInTheDocument();
    expect(within(panel).getByText(/all within the same policy band/)).toBeInTheDocument();
    expect(within(panel).queryByText('Check these figures first')).toBeNull();
    expect(screen.queryByText(/Close to a policy threshold/)).toBeNull();
  });

  it('explains an unavailable range and an older case without one', async () => {
    caseApi({ status: 'unavailable', method_version: 'uncertainty_v1', band_ambiguous: false, reason: 'the profile was fitted against a different model bundle' });
    renderAt(`/cases/${CASE_ID}`);
    expect(await screen.findByText(/No range was computed: the profile was fitted against a different model bundle\./)).toBeInTheDocument();
    expect(screen.queryByTestId('pd-range')).toBeNull();
    cleanup();

    caseApi(null);
    renderAt(`/cases/${CASE_ID}`);
    expect(await screen.findByText('This case was recorded before PD ranges were added to assessments.')).toBeInTheDocument();
  });
});

describe('Review queue', () => {
  const ITEM = (id, ambiguous) => ({
    assessment_id: id, created_at: '2026-10-01T10:00:00+00:00', raw_probability: 0.6, calibrated_pd: 0.15, risk_category: 'MEDIUM',
    decision: 'MANUAL_REVIEW', model_version: 'x', policy_version: 'illustrative_policy_v1', bundle_id: 'b', ood_severity: 'NORMAL', ambiguous,
  });
  const SUMMARY_BODY = { pending: 2, manual_review_total: 2, reviewed_total: 0, resolved: { APPROVE: 0, REJECT: 0 }, confirmed: 0, overrides: { low_side: 0, high_side: 0 }, automatic_decisions_total: 0, override_rate: null, reason_categories: {} };

  it('marks near-threshold cases and can filter to them', async () => {
    const api = mockApi({
      'GET /reviews/summary': () => json(SUMMARY_BODY),
      'GET /reviews': () => json([]),
      'GET /history': ({ searchParams }) => {
        const only = searchParams.get('ambiguous') === 'true';
        const items = only ? [ITEM('aaaaaaaa-0000-0000-0000-000000000000', true)] : [ITEM('aaaaaaaa-0000-0000-0000-000000000000', true), ITEM('bbbbbbbb-0000-0000-0000-000000000000', false)];
        return json({ items, total_count: items.length, limit: 25, offset: 0 });
      },
      'POST /assess/simulate': () => json(SIMULATE_SAME),
    });
    const user = userEvent.setup();
    renderAt('/cases/review');
    const table = await screen.findByRole('table', { name: 'Cases waiting for review, oldest first' });
    // Wait for the loaded rows: while the queue loads, skeleton rows are in the table too.
    await vi.waitFor(() => expect(within(table).getAllByRole('row')).toHaveLength(3));
    expect(within(table).getAllByText('Near a threshold')).toHaveLength(1);

    await user.click(screen.getByRole('button', { name: 'Near a policy threshold only' }));
    await vi.waitFor(() => expect(within(screen.getByRole('table', { name: 'Cases waiting for review, oldest first' })).getAllByRole('row')).toHaveLength(2));
    expect(api.mock.calls.some(([url]) => url.includes('ambiguous=true'))).toBe(true);
    expect(screen.getByRole('button', { name: 'Near a policy threshold only' })).toHaveAttribute('aria-pressed', 'true');
  });
});

describe('Monitoring', () => {
  it('shows how many recent cases sit near a policy threshold', async () => {
    const report = {
      sample_size: 200, sample_status: 'ok', min_sample: 50, indicative_below: 100, mean_pd: 0.09, features: [], prediction: null,
      decision_mix: { current: { APPROVE: 0.7, MANUAL_REVIEW: 0.2, REJECT: 0.1 }, reference: { APPROVE: 0.7388, MANUAL_REVIEW: 0.2171, REJECT: 0.0442 } },
      ood: { checked: 200, flagged: 3, rate: 0.015, by_severity: { NORMAL: 197, MODERATE: 3, HIGH: 0 } },
      uncertainty: { assessed: 180, unavailable: 20, ambiguous: 27, ambiguous_rate: 0.15, median_width: 0.0094, p95_width: 0.0663, by_decision: { APPROVE: { assessed: 120, ambiguous: 5 }, MANUAL_REVIEW: { assessed: 40, ambiguous: 14 }, REJECT: { assessed: 20, ambiguous: 8 } } },
      window: { requested: 500, first_recorded_at: '2026-10-01T10:00:00+00:00', last_recorded_at: '2026-10-02T10:00:00+00:00' },
      reference: { version: 'monitoring_reference_v1', generated_at: '2026-10-06T03:11:00+00:00', source: { path: 'x', sha256: 'x', rows: 46127 }, bundle_id: 'champion-v1.0.0', policy_version: 'illustrative_policy_v1' },
      realized_performance: { status: 'INSUFFICIENT_DATA', sample_size: 4, min_required: 30, alert_level: 'INFO', message: '' },
    };
    mockApi({ 'GET /monitoring/summary': () => json(report), 'GET /reviews/summary': () => json({ pending: 0 }) });
    renderAt('/model/monitoring');
    expect(await screen.findByText('Near a policy threshold')).toBeInTheDocument();
    expect(await screen.findByText('15.0%')).toBeInTheDocument();
    expect(screen.getByText(/27 of 180 cases with a PD range · median width 0\.9%/)).toBeInTheDocument();
  });
});
