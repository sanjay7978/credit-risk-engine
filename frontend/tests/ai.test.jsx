/**
 * AI features: the AI guide page and the applicant letter on the case page.
 */
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';

import App from '../src/app/App';
import { letterKind } from '../src/lib/letters';
import { DEFAULT_PRESETS } from '../src/presets';

const POLICY = { policy_version: 'illustrative_policy_v1', thresholds: { approve_threshold: 0.1, review_threshold: 0.2 } };
const PRICING = { lgd: 0.6, funding_rate: 0.09, operating_rate: 0.03, target_margin: 0.04, max_apr: 0.36, reference_apr: 0.18, tenures: [12, 24, 36, 48, 60], min_amount_share: 0.4, max_amount_to_payment: 37.8, pricing_version: 'illustrative_pricing_v1' };
const CASE_ID = '9c1d2e3f-0000-4000-8000-0000000000aa';
const PRINCIPAL = {
  version: 'principal_reasons_v1',
  reasons: [
    { code: 'PR02', group: 'repayment_burden', statement: 'Size of loan repayments relative to income', contribution: 0.3, features: ['annuity_to_income'] },
    { code: 'PR07', group: 'employment', statement: 'Length of employment', contribution: 0.2, features: ['employment_years'] },
  ],
  excluded: [],
};
const RECORD = {
  id: 9, assessment_id: CASE_ID, created_at: '2026-10-11T08:00:00+00:00', applicant_data: DEFAULT_PRESETS.high_risk.data,
  raw_probability: 0.78, calibrated_pd: 0.2326, risk_category: 'HIGH', decision: 'REJECT', reason_codes: [],
  model_version: 'xgboost_calibrated_v1', calibration_version: 'platt_v1.0.0', feature_pipeline_version: 'features_v1.0.0',
  policy_version: 'illustrative_policy_v1', bundle_id: 'champion-v1.0.0', bundle_hash: 'abc', bundle_model_version: 'v1.0.0',
  principal_reasons: PRINCIPAL,
};
const SUMMARY = (pd, decision) => ({ pd, raw_probability: 0.7, risk_category: 'HIGH', decision });
const SIMULATE = { original: SUMMARY(0.2326, 'REJECT'), scenario: SUMMARY(0.2326, 'REJECT'), changes: [], threshold_crossed: false, decision_change: 'NONE', policy: POLICY, disclaimer: '' };
const NO_OFFERS = { status: 'no_feasible_offer', request: { amount: 675000, payment: 40500, months_inferred: 18, pd: 0.2326, decision: 'REJECT', risk_category: 'HIGH' }, offers: [], requested_pricing: null, pricing: PRICING, policy: POLICY, disclaimer: '' };

const LETTER = {
  kind: 'decline', subject: 'About your loan application', salutation: 'Dear applicant,',
  opening: 'Thank you for applying. We can’t approve your application right now.',
  reasons_heading: 'The main reasons for this decision',
  reasons: [
    { code: 'PR02', statement: 'Size of loan repayments relative to income', explanation: 'Repayments would take a large share of your income.' },
    { code: 'PR07', statement: 'Length of employment', explanation: 'Lenders look at how long you have been in work.' },
  ],
  requested_amount: 675000, offer: null, offer_summary: '',
  next_steps: 'Contact us with any questions.', closing: 'Thank you for considering us.',
  sign_off: 'Lending team (illustrative)', notice: 'Illustrative letter from a portfolio demo. It is not a real credit decision.',
  text: 'Subject: About your loan application\n...',
};
const LETTER_RECORD = (over = {}) => ({ letter_id: 'l-1', assessment_id: CASE_ID, created_at: '2026-10-11T08:05:00+00:00', kind: 'decline', generated_by: 'ai', model: 'claude-opus-5-5', prompt_version: 'letter_v1', fallback_reason: null, letter: LETTER, ...over });

const STATUS = (enabled) => ({
  enabled, model: 'claude-opus-5-5', budget: { day: '2026-10-11', spent_usd: 0, cap_usd: 2 },
  suggested_questions: ['How do you prevent data leakage?', 'What are the main limitations?'],
  documents: ['README: overview, features, results and architecture', 'Calibration', 'Model card'],
});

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

function LocationProbe() {
  const location = useLocation();
  return <div data-testid="location">{`${location.pathname}${location.search}`}</div>;
}
const renderAt = (path) => render(<MemoryRouter initialEntries={[path]}><App /><LocationProbe /></MemoryRouter>);
const posted = (api, path) => api.mock.calls.filter(([url, init]) => new URL(url).pathname === path && init?.method === 'POST').map(([, init]) => JSON.parse(init.body));

describe('AI guide', () => {
  it('answers suggested and follow-up questions, without listing sources', async () => {
    const answers = [
      { answer: 'Every feature is checked for **availability at origination**.\n\n- External scores are excluded\n- Dates are relative', parts: [{ text: 'Every feature…', citations: [{ document: 'Leakage analysis', path: 'docs/leakage_analysis.md', quote: 'EXT_SOURCE_* are excluded.' }] }], sources: [{ document: 'Leakage analysis', path: 'docs/leakage_analysis.md' }], model: 'claude-opus-5-5', prompt_version: 'guide_v1', usage: {} },
      { answer: 'It is a portfolio demo.', parts: [{ text: 'It is a portfolio demo.', citations: [] }], sources: [], model: 'gemini-3.5-flash-lite', prompt_version: 'guide_v2', usage: {}, saved: true },
    ];
    const api = mockApi({ 'GET /ai/status': () => json(STATUS(true)), 'POST /ai/guide': () => json(answers.shift()) });
    const user = userEvent.setup();
    renderAt('/guide');

    expect(await screen.findByRole('heading', { level: 1, name: 'AI guide' })).toBeInTheDocument();
    await user.click(await screen.findByRole('button', { name: 'How do you prevent data leakage?' }));

    const answer = await screen.findByRole('article', { name: 'Guide answer' });
    expect(within(answer).getByText('availability at origination').tagName).toBe('STRONG');
    expect(within(answer).getAllByRole('listitem').map((li) => li.textContent)).toContain('External scores are excluded');
    expect(within(answer).queryByText('Leakage analysis')).toBeNull();
    expect(within(answer).queryByText(/Sources/)).toBeNull();
    expect(within(answer).getByRole('button', { name: 'Copy' })).toBeInTheDocument();

    await user.type(screen.getByLabelText('Your question'), 'Is it a real lender?{Enter}');
    expect(await screen.findByText('It is a portfolio demo.')).toBeInTheDocument();
    expect(screen.queryByText(/saved answer/i)).toBeNull(); // saved answers look like any other answer
    const [, second] = posted(api, '/ai/guide');
    expect(second.messages.map((m) => m.role)).toEqual(['user', 'assistant', 'user']);
    expect(second.messages[2].content).toBe('Is it a real lender?');

    await user.click(screen.getByRole('button', { name: 'New chat' }));
    expect(screen.getByRole('heading', { name: 'Ask about the credit risk engine' })).toBeInTheDocument();
  });

  it('says plainly when the AI is switched off', async () => {
    mockApi({ 'GET /ai/status': () => json(STATUS(false)) });
    renderAt('/guide');
    expect(await screen.findByText('The AI guide is switched off on this server')).toBeInTheDocument();
    expect(screen.queryByLabelText('Your question')).toBeNull();
  });

  it('keeps the question when the guide is rate limited', async () => {
    mockApi({ 'GET /ai/status': () => json(STATUS(true)), 'POST /ai/guide': () => json({ detail: 'Too many requests. Try again in about 40 seconds.' }, 429) });
    const user = userEvent.setup();
    renderAt('/guide');
    await user.type(await screen.findByLabelText('Your question'), 'What is PD?{Enter}');
    expect(await screen.findByText('Slow down a little')).toBeInTheDocument();
    expect(screen.getByLabelText('Your question')).toHaveValue('What is PD?');
    expect(screen.queryByRole('article', { name: 'Guide answer' })).toBeNull();
  });
});

describe('Applicant letter', () => {
  const caseRoutes = (record) => ({
    [`GET /history/${CASE_ID}`]: () => json(record),
    'POST /assess/simulate': () => json(SIMULATE),
    'POST /assess/counteroffers': () => json(NO_OFFERS),
  });

  it('drafts a decline letter with the recorded reason statements', async () => {
    const api = mockApi({ ...caseRoutes(RECORD), [`POST /history/${CASE_ID}/letter`]: () => json(LETTER_RECORD(), 201) });
    const user = userEvent.setup();
    renderAt(`/cases/${CASE_ID}`);

    await userEvent.click(await screen.findByRole('tab', { name: /^Letter/ }));
    const panel = await screen.findByRole('region', { name: 'Letter to the applicant' });
    expect(within(panel).getByText('Decline letter')).toBeInTheDocument();
    await user.click(within(panel).getByRole('button', { name: 'Draft letter' }));

    const doc = await within(panel).findByRole('article', { name: 'Letter to the applicant' });
    expect(within(doc).getByText('Size of loan repayments relative to income.')).toBeInTheDocument();
    expect(within(doc).getByText('675,000')).toBeInTheDocument();
    expect(within(panel).getByText('AI-worded')).toBeInTheDocument();
    expect(panel).toHaveTextContent('claude-opus-5-5 wrote only the wording');
    expect(posted(api, `/history/${CASE_ID}/letter`)).toEqual([{ use_ai: true }]);
  });

  it('shows a recorded template letter and why the AI wording was not used', async () => {
    mockApi(caseRoutes({ ...RECORD, letter: LETTER_RECORD({ generated_by: 'template', model: null, fallback_reason: 'the draft contained numbers, which only the system may insert' }) }));
    renderAt(`/cases/${CASE_ID}`);
    await userEvent.click(await screen.findByRole('tab', { name: /^Letter/ }));
    const panel = await screen.findByRole('region', { name: 'Letter to the applicant' });
    expect(within(panel).getByText('Template')).toBeInTheDocument();
    expect(within(panel).getByText('Template used')).toBeInTheDocument();
    expect(panel).toHaveTextContent('the draft contained numbers');
  });

  it('is not offered for approvals or open manual reviews', () => {
    expect(letterKind({ decision: 'APPROVE', principal: PRINCIPAL })).toBeNull();
    expect(letterKind({ decision: 'MANUAL_REVIEW', principal: PRINCIPAL })).toBeNull();
    expect(letterKind({ decision: 'MANUAL_REVIEW', review: { final_decision: 'REJECT' }, principal: PRINCIPAL })).toBe('decline');
    expect(letterKind({ decision: 'REJECT', counteroffer: { offer_id: 'o' }, principal: PRINCIPAL })).toBe('counteroffer');
    expect(letterKind({ decision: 'REJECT', principal: { reasons: [] } })).toBeNull();
  });
});

describe('Guide deep link', () => {
  it('asks the question in ?ask= once and removes it from the address', async () => {
    const api = mockApi({
      'GET /ai/status': () => json(STATUS(true)),
      'POST /ai/guide': () => json({ answer: 'It searches for the smallest change.', parts: [], sources: [], model: 'gemini-3.5-flash-lite', prompt_version: 'guide_v2', usage: {}, saved: false }),
    });
    renderAt('/guide?ask=How%20does%20the%20what-if%20simulator%20work%3F');
    expect(await screen.findByText('It searches for the smallest change.')).toBeInTheDocument();
    expect(posted(api, '/ai/guide')).toHaveLength(1);
    expect(posted(api, '/ai/guide')[0].messages).toEqual([{ role: 'user', content: 'How does the what-if simulator work?' }]);
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent(/^\/guide$/));
  });
});
