/**
 * The case page's first screen and its tabs.
 */
import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import App from '../src/app/App';
import { DEFAULT_PRESETS } from '../src/presets';

const POLICY = { policy_version: 'illustrative_policy_v1', thresholds: { approve_threshold: 0.1, review_threshold: 0.2 } };
const CASE_ID = '5a9395dc-31b4-4384-baf1-e820484c06b3';
const code = (feature, value) => ({ feature, shap_value: value, direction: value > 0 ? 'increases' : 'decreases' });
const RECORD = {
  id: 9, assessment_id: CASE_ID, created_at: '2026-10-12T08:00:00+00:00', applicant_data: DEFAULT_PRESETS.high_risk.data,
  raw_probability: 0.78, calibrated_pd: 0.2326, risk_category: 'HIGH', decision: 'REJECT',
  reason_codes: [code('AMT_CREDIT', 0.3), code('AMT_INCOME_TOTAL', 0.2), code('AMT_ANNUITY', 0.1), code('AMT_GOODS_PRICE', 0.05), code('CNT_CHILDREN', -0.4)],
  model_version: 'xgboost_calibrated_v1', calibration_version: 'platt_v1.0.0', feature_pipeline_version: 'features_v1.0.0',
  policy_version: 'illustrative_policy_v1', bundle_id: 'champion-v1.0.0', bundle_hash: 'abc', bundle_model_version: 'v1.0.0',
  principal_reasons: { version: 'principal_reasons_v1', reasons: [{ code: 'PR07', group: 'employment', statement: 'Length of employment', contribution: 0.2, features: ['employment_years'] }], excluded: [] },
};
const MANUAL = { ...RECORD, decision: 'MANUAL_REVIEW', calibrated_pd: 0.15 };
const SUMMARY = { pd: 0.2326, raw_probability: 0.7, risk_category: 'HIGH', decision: 'REJECT' };
const SIMULATE = { original: SUMMARY, scenario: SUMMARY, changes: [], threshold_crossed: false, decision_change: 'NONE', policy: POLICY, disclaimer: '' };
const PRICING = { lgd: 0.6, funding_rate: 0.09, operating_rate: 0.03, target_margin: 0.04, max_apr: 0.36, reference_apr: 0.18, tenures: [12, 24, 36, 48, 60], min_amount_share: 0.4, max_amount_to_payment: 37.8, pricing_version: 'illustrative_pricing_v1' };
const NO_OFFERS = { status: 'no_feasible_offer', request: { amount: 675000, payment: 40500, months_inferred: 18, pd: 0.2326, decision: 'REJECT', risk_category: 'HIGH', ...POLICY }, offers: [], requested_pricing: null, pricing: PRICING, policy: POLICY, disclaimer: '' };

const json = (body, status = 200) => ({ ok: status >= 200 && status < 300, status, json: async () => body });

function mockApi(record = RECORD) {
  const routes = {
    [`GET /history/${CASE_ID}`]: record,
    'POST /assess/simulate': SIMULATE,
    'POST /assess/counteroffers': NO_OFFERS,
    'GET /policy': POLICY,
    'GET /health': { status: 'ok' },
    'GET /reviews/summary': { pending: 0 },
  };
  vi.stubGlobal('fetch', vi.fn(async (url, init = {}) => {
    const key = `${init.method ?? 'GET'} ${new URL(url).pathname}`;
    return key in routes ? json(routes[key]) : json({ detail: 'unmocked' }, 404);
  }));
}

beforeEach(() => { Element.prototype.scrollIntoView = vi.fn(); });
afterEach(() => {
  vi.unstubAllGlobals();
  delete Element.prototype.scrollIntoView;
  window.history.replaceState(null, '', '/');
});

async function open({ record, suffix = '' } = {}) {
  mockApi(record);
  const user = userEvent.setup();
  render(<MemoryRouter initialEntries={[`/cases/${CASE_ID}${suffix}`]}><App /></MemoryRouter>);
  await screen.findByRole('tablist', { name: 'Case details' });
  return user;
}

const tab = (name) => screen.getByRole('tab', { name: new RegExp(`^${name}`) });
const selected = () => screen.getByRole('tab', { selected: true }).textContent;
const panelOf = (id) => document.getElementById(id)?.closest('[role="tabpanel"]');

const SECTIONS = {
  explanation: ['policy', 'drivers', 'reasons', 'decision-stability'],
  counteroffer: ['counteroffer', 'scenario-lab', 'risk-map'],
  letter: ['letter'],
  audit: ['review', 'record'],
};

describe('first screen', () => {
  it('shows the decision, the top three reasons, What if and the explanation tab', async () => {
    await open();
    const top = document.getElementById('decision');
    expect(within(top).getByRole('region', { name: 'Assessment outcome' })).toBeInTheDocument();
    expect(within(top).getByRole('link', { name: 'What if' })).toHaveAttribute('href', '#scenario-lab');
    const reasons = within(top).getByRole('heading', { name: 'Top 3 reasons the estimate is this high' }).closest('section');
    expect(within(reasons).getAllByRole('listitem')).toHaveLength(3);
    expect(within(reasons).getByText(/not causes/)).toBeInTheDocument();
    expect(selected()).toBe('Explanation');
    expect(screen.getAllByRole('tabpanel')).toHaveLength(1);
    expect(screen.queryByText('Review needed')).toBeNull();
  });

  it('lists what lowered the estimate on an approval, adapting the count', async () => {
    await open({ record: { ...RECORD, decision: 'APPROVE', calibrated_pd: 0.04, principal_reasons: null } });
    expect(screen.getByRole('heading', { name: 'Top reason the estimate is this low' })).toBeInTheDocument();
    expect(panelOf('letter')).toHaveTextContent('This application was approved.');
  });

  it('badges the audit record while a manual review is open', async () => {
    await open({ record: MANUAL });
    expect(tab('Audit record')).toHaveTextContent('Review needed');
  });
});

describe('tabs', () => {
  it('keeps every section mounted in its own tab and shows one at a time', async () => {
    const user = await open();
    for (const [key, ids] of Object.entries(SECTIONS)) {
      for (const id of ids) expect(panelOf(id)).toHaveAttribute('data-tab', key);
    }
    for (const [key, name] of [['counteroffer', 'Counteroffer'], ['letter', 'Letter'], ['audit', 'Audit record'], ['explanation', 'Explanation']]) {
      await user.click(tab(name));
      expect(tab(name)).toHaveAttribute('aria-controls', `case-panel-${key}`);
      expect(screen.getByRole('tabpanel')).toHaveAttribute('id', `case-panel-${key}`);
    }
  });

  it('moves with the arrow keys, Home and End', async () => {
    const user = await open();
    tab('Explanation').focus();
    await user.keyboard('{ArrowRight}');
    expect(selected()).toBe('Counteroffer');
    expect(tab('Counteroffer')).toHaveFocus();
    await user.keyboard('{End}');
    expect(selected()).toBe('Audit record');
    await user.keyboard('{ArrowRight}');
    expect(selected()).toBe('Explanation');
    await user.keyboard('{ArrowLeft}{Home}');
    expect(selected()).toBe('Explanation');
  });

  it('keeps what was typed while another tab is open', async () => {
    const user = await open({ record: MANUAL });
    await user.click(tab('Audit record'));
    await user.type(screen.getByLabelText('Reviewer'), 'R. Iyer');
    await user.click(tab('Letter'));
    await user.click(tab('Audit record'));
    expect(screen.getByLabelText('Reviewer')).toHaveValue('R. Iyer');
  });
});

describe('#section addresses', () => {
  it.each(Object.entries(SECTIONS).flatMap(([key, ids]) => ids.map((id) => [id, key])))('opens #%s in the %s tab', async (id, key) => {
    await open({ suffix: `#${id}` });
    await waitFor(() => expect(screen.getByRole('tabpanel')).toHaveAttribute('data-tab', key));
    // Loading placeholders are replaced once their data lands, so check what was scrolled to, not focus.
    await waitFor(() => expect(Element.prototype.scrollIntoView.mock.contexts.map((el) => el.id)).toContain(id));
  });

  it('follows a hash change', async () => {
    await open();
    await act(async () => {
      window.history.replaceState(null, '', '#record');
      window.dispatchEvent(new HashChangeEvent('hashchange'));
    });
    await waitFor(() => expect(selected()).toBe('Audit record'));
  });

  it('opens the tab for What if and for an in-page link, and a tab click clears the hash', async () => {
    const user = await open({ record: MANUAL });
    await user.click(screen.getByRole('link', { name: 'What if' }));
    await waitFor(() => expect(selected()).toBe('Counteroffer'));
    expect(window.location.hash).toBe('#scenario-lab');
    await waitFor(() => expect(document.getElementById('scenario-lab')).toHaveFocus());

    await user.click(tab('Explanation'));
    expect(window.location.hash).toBe('');
    await user.click(screen.getByRole('link', { name: 'Record the underwriter’s decision' }));
    await waitFor(() => expect(selected()).toMatch(/^Audit record/));
  });
});

describe('tour', () => {
  it('opens the tab holding every step’s section', async () => {
    const user = await open({ suffix: '?tour=1' });
    const tour = await screen.findByRole('region', { name: 'Guided tour' });
    for (const id of ['decision', 'policy', 'counteroffer', 'drivers', 'reasons', 'scenario-lab', 'letter']) {
      await waitFor(() => {
        const target = document.getElementById(id);
        expect(target).toHaveAttribute('data-tour-active');
        expect(target.closest('[hidden]')).toBeNull();
      });
      await user.click(within(tour).getByRole('button', { name: 'Next' }));
    }
    expect(within(tour).getByText('That’s the tour')).toBeInTheDocument();
  });
});
