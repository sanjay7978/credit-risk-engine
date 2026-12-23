/**
 * Counteroffers on the case page, the Business impact page, and the shared loan economics.
 */
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';

import App from '../src/app/App';
import { backtestCutoff, loanEconomics, lowestRate, monthlyPayment, profitCurve } from '../src/lib/pricing';
import { DEFAULT_PRESETS } from '../src/presets';
import backtest from '../src/pricing/backtest.json';

const POLICY = { policy_version: 'illustrative_policy_v1', thresholds: { approve_threshold: 0.1, review_threshold: 0.2 } };
const PRICING = { lgd: 0.6, funding_rate: 0.09, operating_rate: 0.03, target_margin: 0.04, max_apr: 0.36, reference_apr: 0.18, tenures: [12, 18, 24, 36, 48, 60], min_amount_share: 0.4, max_amount_to_payment: 37.8, pricing_version: 'illustrative_pricing_v1' };
const CASE_ID = '9c1d2e3f-0000-4000-8000-000000000001';
const APPLICANT = DEFAULT_PRESETS.high_risk.data;

const RECORD = {
  id: 7,
  assessment_id: CASE_ID,
  created_at: '2026-10-08T08:00:00+00:00',
  applicant_data: APPLICANT,
  raw_probability: 0.78,
  calibrated_pd: 0.2422,
  risk_category: 'HIGH',
  decision: 'REJECT',
  reason_codes: [],
  model_version: 'xgboost_calibrated_v1',
  calibration_version: 'platt_v1.0.0',
  feature_pipeline_version: 'features_v1.0.0',
  policy_version: 'illustrative_policy_v1',
  bundle_id: 'champion-v1.0.0',
  bundle_hash: '6638420e4c0522d5807f22eaddbbbce1f69295065ea8f363f077533e98e19270',
  bundle_model_version: 'v1.0.0',
};

const SUMMARY = (pd, decision) => ({ pd, raw_probability: 0.7, risk_category: 'HIGH', decision });
const SIMULATE_SAME = { original: SUMMARY(0.2422, 'REJECT'), scenario: SUMMARY(0.2422, 'REJECT'), changes: [], threshold_crossed: false, decision_change: 'NONE', policy: POLICY, disclaimer: '' };

const OFFER = (amount, share, apr, payment, pd) => ({
  amount, months: 48, apr, payment, pd, decision: 'APPROVE', risk_category: 'LOW', expected_profit: 36078, expected_loss: 1000,
  return_on_balance: 0.04, amount_to_payment: 33.7, within_training_range: true, amount_change: amount - 675000, amount_share: share, ood: { is_ood: false, severity: 'NORMAL' },
});
const SEARCH = {
  status: 'offers_found',
  request: { amount: 675000, payment: 40500, months_inferred: 24, pd: 0.2422, decision: 'REJECT', risk_category: 'HIGH', thresholds: POLICY.thresholds, policy_version: POLICY.policy_version },
  offers: [OFFER(573750, 0.85, 0.185, 12838, 0.0922), OFFER(540000, 0.8, 0.18, 11976, 0.0755)],
  requested_pricing: null,
  pricing: PRICING,
  policy: POLICY,
  disclaimer: 'Model-based scenario only.',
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
    const { pathname } = new URL(url);
    const key = `${init.method ?? 'GET'} ${pathname}`;
    const handler = routes[key]
      ?? (pathname === '/health' ? () => json({ status: 'ok' }) : null)
      ?? (key === 'GET /policy' ? () => json(SERVED_POLICY) : null);
    if (!handler) throw new Error(`Unmocked request: ${key}`);
    return handler({ body: init.body ? JSON.parse(init.body) : undefined });
  });
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}

function renderAt(path) {
  return render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>);
}

describe('loan economics', () => {
  it('matches standard amortisation and rises with the rate', () => {
    expect(monthlyPayment(100000, 0.12, 12)).toBeCloseTo(8884.88, 2);
    const base = { amount: 100000, months: 24, pd: 0.05, lgd: 0.6, fundingRate: 0.09, operatingRate: 0.03 };
    expect(loanEconomics({ ...base, apr: 0.25 }).profit).toBeGreaterThan(loanEconomics({ ...base, apr: 0.15 }).profit);
    const breakEven = (pd) => lowestRate((apr) => loanEconomics({ ...base, pd, apr }).profit >= 0);
    expect(breakEven(0.15)).toBeGreaterThan(breakEven(0.02));
  });

  it('backtests cutoffs over the held-out applications', () => {
    const assumptions = { apr: 0.2, months: 24, lgd: 0.6, fundingRate: 0.09, operatingRate: 0.03 };
    const all = backtestCutoff(backtest, 1, assumptions);
    expect(all.applications).toBe(backtest.meta.rows);
    expect(all.defaultRate).toBeCloseTo(backtest.meta.default_rate, 3);
    const strict = backtestCutoff(backtest, 0.05, assumptions);
    expect(strict.approvalRate).toBeLessThan(all.approvalRate);
    expect(strict.defaultRate).toBeLessThan(all.defaultRate);
    const { best, points } = profitCurve(backtest, assumptions);
    expect(points.every((p) => p.profit <= best.profit)).toBe(true);
  });
});

describe('Counteroffers on the case page', () => {
  it('offers priced terms on a declined case and records the chosen one', async () => {
    const user = userEvent.setup();
    const issued = { offer_id: 'o-1', assessment_id: CASE_ID, created_at: '2026-10-08T08:05:00+00:00', issued_by: 'a.underwriter', note: '', model_decision: 'REJECT', requested_amount: 675000, offered_amount: 573750, months: 48, apr: 0.185, monthly_payment: 12838, offered_pd: 0.0922, offered_decision: 'APPROVE', expected_profit: 36078, policy_version: 'illustrative_policy_v1', pricing_version: 'illustrative_pricing_v1', pricing_assumptions: PRICING };
    const api = mockApi({
      [`GET /history/${CASE_ID}`]: () => json(RECORD),
      'POST /assess/simulate': () => json(SIMULATE_SAME),
      'POST /assess/counteroffers': () => json(SEARCH),
      [`POST /history/${CASE_ID}/counteroffer`]: () => json(issued, 201),
    });
    renderAt(`/cases/${CASE_ID}`);

    await userEvent.click(await screen.findByRole('tab', { name: /^Counteroffer/ }));
    const card = await screen.findByRole('region', { name: 'Counteroffers' });
    const options = within(within(card).getByRole('list', { name: 'Counteroffer options' })).getAllByRole('listitem');
    expect(options).toHaveLength(2);
    expect(within(options[0]).getByText('85% of request')).toBeInTheDocument();
    expect(within(options[0]).getByText('18.5% APR')).toBeInTheDocument();
    expect(within(card).getByText(/only the loan amount and term change/)).toBeInTheDocument();

    await user.click(within(options[0]).getByRole('button', { name: 'Issue offer' }));
    const dialog = await screen.findByRole('dialog');
    await user.click(within(dialog).getByRole('button', { name: 'Issue offer' }));
    expect(within(dialog).getByText(/at least 2 characters/)).toBeInTheDocument();
    await user.type(within(dialog).getByLabelText('Issued by'), 'a.underwriter');
    await user.click(within(dialog).getByRole('button', { name: 'Issue offer' }));

    expect(await screen.findByRole('region', { name: 'Counteroffer' })).toHaveTextContent('Counteroffer issued');
    const post = api.mock.calls.find(([url, init]) => url.endsWith(`/history/${CASE_ID}/counteroffer`) && init?.method === 'POST');
    expect(JSON.parse(post[1].body)).toEqual({ amount: 573750, months: 48, issued_by: 'a.underwriter', note: '' });
  });

  it('shows the risk-based price on an approved case', async () => {
    const approved = { ...RECORD, decision: 'APPROVE', calibrated_pd: 0.0445, risk_category: 'LOW' };
    const quote = { amount: 675000, months: 24, apr: 0.165, payment: 25000, pd: 0.0449, decision: 'APPROVE', risk_category: 'LOW', expected_profit: 108634, expected_loss: 900, return_on_balance: 0.041, amount_to_payment: 20.4, within_training_range: true };
    mockApi({
      [`GET /history/${CASE_ID}`]: () => json(approved),
      'POST /assess/simulate': () => json({ ...SIMULATE_SAME, original: SUMMARY(0.0445, 'APPROVE') }),
      'POST /assess/price': () => json({ amount: 675000, months: 24, break_even: { ...quote, apr: 0.13 }, suggested: quote, break_even_within_max_apr: true, suggested_within_max_apr: true, pricing: PRICING, notes: [] }),
    });
    renderAt(`/cases/${CASE_ID}`);
    await userEvent.click(await screen.findByRole('tab', { name: /^Counteroffer/ }));
    const card = await screen.findByRole('region', { name: 'Risk-based price' });
    expect(within(card).getByRole('heading', { name: 'Suggested rate 16.5% APR' })).toBeInTheDocument();
    expect(within(card).getByText(/Break-even at 13.0%/)).toBeInTheDocument();
  });
});

describe('Business impact page', () => {
  it('backtests the approval cutoff and marks the most profitable one', async () => {
    mockApi({ 'GET /pricing/policy': () => json(PRICING) });
    renderAt('/business-impact');
    expect(await screen.findByRole('heading', { level: 1, name: 'Business impact' })).toBeInTheDocument();
    const backtestCard = screen.getByRole('region', { name: 'Cutoff backtest' });
    expect(within(backtestCard).getByText('73.9%')).toBeInTheDocument();
    expect(within(backtestCard).getByRole('img', { name: /Highest at a cutoff of/ })).toBeInTheDocument();
    expect(within(screen.getByRole('region', { name: 'Rate ladder' })).getAllByRole('row')).toHaveLength(8);
  });

  it('still works from the illustrative defaults when the engine is unreachable', async () => {
    mockApi({ 'GET /pricing/policy': () => { throw new TypeError('Failed to fetch'); } });
    renderAt('/business-impact');
    expect(await screen.findByText('Using illustrative defaults')).toBeInTheDocument();
    expect(screen.getByRole('region', { name: 'Cutoff backtest' })).toBeInTheDocument();
  });
});
