/**
 * Risk map: helpers, the case-page card, picking a cell into the scenario lab, and pins.
 */
import { fireEvent, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import App from '../src/app/App';
import { amountTicks, boundarySegments, cellStrength, compactAmount, mapHeadline, offerPins } from '../src/lib/riskMap';
import { inputsFromTerms } from '../src/lib/scenario';
import { DEFAULT_PRESETS } from '../src/presets';

const THRESHOLDS = { approve_threshold: 0.1, review_threshold: 0.2 };
const POLICY = { policy_version: 'illustrative_policy_v1', thresholds: THRESHOLDS };
const CASE_ID = '9c1d2e3f-0000-4000-8000-0000000000aa';
const APPLICANT = DEFAULT_PRESETS.high_risk.data;
const SHARES = Array.from({ length: 23 }, (_, i) => Number((0.4 + 0.05 * i).toFixed(2)));
const MONTHS = Array.from({ length: 12 }, (_, i) => 6 * (i + 1));

const decide = (pd) => (pd < 0.1 ? 'APPROVE' : pd < 0.2 ? 'MANUAL_REVIEW' : 'REJECT');

/** A synthetic map: PD rises with the amount and falls with the term. */
function makeMap() {
  const amounts = SHARES.map((s) => Math.round(675000 * s * 100) / 100);
  const cells = MONTHS.map((months) => amounts.map((amount) => {
    const pd = Math.round((0.02 + 0.2 * (amount / 675000) - 0.0012 * months) * 10000) / 10000;
    return { amount, months, payment: Math.round(amount / months), pd, decision: decide(pd), within_training_range: months <= 54 };
  }));
  const counts = { APPROVE: 0, MANUAL_REVIEW: 0, REJECT: 0 };
  cells.flat().forEach((c) => { counts[c.decision] += 1; });
  cells.forEach((row) => row.forEach((cell) => { cell.is_request = false; }));
  cells[2][12].is_request = true;
  const request = { amount: 675000, payment: 40500, months_inferred: 18, col: 12, row: 2, pd: cells[2][12].pd, decision: cells[2][12].decision };
  return {
    status: 'approval_found',
    amounts,
    amount_shares: SHARES,
    months: MONTHS,
    apr: 0.18,
    cells,
    counts,
    request,
    closest_approval: { ...cells[7][5], col: 5, row: 7 },
    policy: POLICY,
    disclaimer: 'Model-based scenario only.',
    notes: ['Each cell is priced at 18%.'],
  };
}

const RECORD = {
  id: 9,
  assessment_id: CASE_ID,
  created_at: '2026-11-04T08:00:00+00:00',
  applicant_data: APPLICANT,
  raw_probability: 0.78,
  calibrated_pd: 0.2326,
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
const SIMULATE = { original: SUMMARY(0.2326, 'REJECT'), scenario: SUMMARY(0.2326, 'REJECT'), changes: [], threshold_crossed: false, decision_change: 'NONE', policy: POLICY, disclaimer: '' };
const OFFERS = {
  status: 'offers_found',
  request: { amount: 675000, payment: 40500, months_inferred: 18, pd: 0.2326, decision: 'REJECT', risk_category: 'HIGH', ...POLICY },
  offers: [{ amount: 540000, months: 48, apr: 0.18, payment: 15863, pd: 0.09, decision: 'APPROVE', risk_category: 'LOW', expected_profit: 1, expected_loss: 1, return_on_balance: 0.04, amount_to_payment: 34, within_training_range: true, amount_change: -135000, amount_share: 0.8 }],
  requested_pricing: null,
  pricing: { lgd: 0.6, funding_rate: 0.09, operating_rate: 0.03, target_margin: 0.04, max_apr: 0.36, reference_apr: 0.18, tenures: [12, 18, 24, 36, 48, 60], min_amount_share: 0.4, max_amount_to_payment: 37.8, pricing_version: 'illustrative_pricing_v1' },
  policy: POLICY,
  disclaimer: '',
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

// The map sits in the Counteroffer tab, which its #section link opens.
const renderCase = () => render(<MemoryRouter initialEntries={[`/cases/${CASE_ID}#risk-map`]}><App /></MemoryRouter>);

// jsdom has no layout: picking a cell scrolls the scenario lab into view.
beforeEach(() => { Element.prototype.scrollIntoView = vi.fn(); });
afterEach(() => { vi.unstubAllGlobals(); delete Element.prototype.scrollIntoView; });

describe('risk map helpers', () => {
  it('draws an edge wherever neighbouring cells disagree', () => {
    const cells = [
      [{ decision: 'APPROVE' }, { decision: 'REJECT' }],
      [{ decision: 'APPROVE' }, { decision: 'APPROVE' }],
    ];
    expect(boundarySegments(cells)).toEqual([
      { x1: 1, y1: 0, x2: 1, y2: 1 },
      { x1: 1, y1: 1, x2: 2, y2: 1 },
    ]);
  });

  it('shades cells lighter near a threshold and deeper away from it', () => {
    expect(cellStrength(0.01, THRESHOLDS)).toBeGreaterThan(cellStrength(0.09, THRESHOLDS));
    expect(cellStrength(0.19, THRESHOLDS)).toBeGreaterThan(cellStrength(0.11, THRESHOLDS));
    expect(cellStrength(0.5, THRESHOLDS)).toBeGreaterThan(cellStrength(0.21, THRESHOLDS));
    for (const pd of [0, 0.05, 0.1, 0.15, 0.2, 0.6, 1]) {
      const k = cellStrength(pd, THRESHOLDS);
      expect(k).toBeGreaterThan(0);
      expect(k).toBeLessThanOrEqual(0.9);
    }
  });

  it('labels the axis compactly and always labels the request', () => {
    expect(compactAmount(607500)).toBe('608k');
    expect(compactAmount(1250000)).toBe('1.25M');
    const ticks = amountTicks(23, 12);
    expect(ticks).toContain(12);
    expect(ticks).not.toContain(11);
    expect(ticks).not.toContain(13);
  });

  it('pins only offers that sit on the grid', () => {
    const map = makeMap();
    const pins = offerPins([{ amount: 540000, months: 48 }, { amount: 123, months: 48 }, { amount: 540000, months: 50 }], map);
    expect(pins).toHaveLength(1);
    expect(pins[0]).toMatchObject({ col: 8, row: 7 });
  });

  it('headlines the closest approval', () => {
    const map = makeMap();
    expect(mapHeadline(map)).toMatch(/^Approvable at 438,750 over 48 months/);
    expect(mapHeadline({ ...map, status: 'no_approval_on_map', closest_approval: null })).toMatch(/No amount and term on this map is approved/);
  });

  it('shades a zero-width band without dividing by zero', () => {
    for (const pd of [0, 0.1, 0.5]) {
      expect(Number.isFinite(cellStrength(pd, { approve_threshold: 0, review_threshold: 0 }))).toBe(true);
      expect(Number.isFinite(cellStrength(pd, { approve_threshold: 0.1, review_threshold: 0.1 }))).toBe(true);
    }
  });

  it('loads a cell as amount, payment and goods price capped at the amount', () => {
    expect(inputsFromTerms({ goodsPrice: 540000 }, { amount: 438750, payment: 9000 })).toEqual({ credit: 438750, annuity: 9000, goodsPrice: 438750 });
    expect(inputsFromTerms({ goodsPrice: 300000 }, { amount: 438750, payment: 9000 })).toEqual({ credit: 438750, annuity: 9000, goodsPrice: 300000 });
    expect(inputsFromTerms({ goodsPrice: '' }, { amount: 438750, payment: 9000 })).toEqual({ credit: 438750, annuity: 9000, goodsPrice: 438750 });
  });
});

describe('Risk map on the case page', () => {
  it('shows the map, the closest approval and the counteroffer pin', async () => {
    mockApi({
      [`GET /history/${CASE_ID}`]: () => json(RECORD),
      'POST /assess/simulate': () => json(SIMULATE),
      'POST /assess/counteroffers': () => json(OFFERS),
      'POST /assess/risk-map': () => json(makeMap()),
    });
    renderCase();

    await screen.findByTestId('risk-map-headline');
    const card = screen.getByRole('region', { name: 'Risk map' });
    expect(within(card).getByTestId('risk-map-headline')).toHaveTextContent('Approvable at 438,750 over 48 months');
    const grid = within(card).getByRole('grid');
    expect(within(grid).getAllByRole('row')).toHaveLength(12);
    expect(within(grid).getAllByRole('gridcell')).toHaveLength(276);
    // The request cell is the only tab stop, and says what it is.
    const focusable = within(grid).getAllByRole('gridcell').filter((c) => c.tabIndex === 0);
    expect(focusable).toHaveLength(1);
    expect(focusable[0]).toHaveAccessibleName(/675,000 over 18 months.*The application as submitted/);
    expect(await within(card).findByText('Counteroffer')).toBeInTheDocument();
    expect(card.querySelectorAll('.ds-riskmap__pin')).toHaveLength(1);
    expect(card.querySelectorAll('.ds-riskmap__cell.is-extrapolated')).toHaveLength(23 * 3);
  });

  it('loads the closest approval into the scenario lab', async () => {
    const user = userEvent.setup();
    const api = mockApi({
      [`GET /history/${CASE_ID}`]: () => json(RECORD),
      'POST /assess/simulate': () => json(SIMULATE),
      'POST /assess/counteroffers': () => json(OFFERS),
      'POST /assess/risk-map': () => json(makeMap()),
    });
    renderCase();

    await screen.findByTestId('risk-map-headline');
    const card = screen.getByRole('region', { name: 'Risk map' });
    await user.click(within(card).getByRole('button', { name: 'Try in scenario lab' }));

    expect(await screen.findByTestId('lab-loaded')).toHaveTextContent('From the risk map: 438,750 over 48 months');
    await vi.waitFor(() => {
      const sims = api.mock.calls.filter(([url]) => url.endsWith('/assess/simulate')).map(([, init]) => JSON.parse(init.body));
      expect(sims.at(-1).modifications).toEqual({ AMT_CREDIT: 438750, AMT_ANNUITY: 9141, AMT_GOODS_PRICE: 438750 });
    }, { timeout: 2000 });
  });

  it('moves through cells with the arrow keys and loads one with Enter', async () => {
    mockApi({
      [`GET /history/${CASE_ID}`]: () => json(RECORD),
      'POST /assess/simulate': () => json(SIMULATE),
      'POST /assess/counteroffers': () => json(OFFERS),
      'POST /assess/risk-map': () => json(makeMap()),
    });
    renderCase();

    await screen.findByTestId('risk-map-headline');
    const card = screen.getByRole('region', { name: 'Risk map' });
    const grid = within(card).getByRole('grid');
    const start = within(grid).getAllByRole('gridcell').find((c) => c.tabIndex === 0);
    start.focus();
    fireEvent.keyDown(start, { key: 'ArrowDown' });
    fireEvent.keyDown(document.activeElement, { key: 'ArrowLeft' });
    expect(document.activeElement).toHaveAccessibleName(/641,250 over 24 months/);
    fireEvent.keyDown(document.activeElement, { key: 'Enter' });
    expect(await screen.findByTestId('lab-loaded')).toHaveTextContent('641,250 over 24 months');
  });

  it('shows the lab baseline, not a changed scenario, for the as-submitted cell', async () => {
    const user = userEvent.setup();
    const api = mockApi({
      [`GET /history/${CASE_ID}`]: () => json(RECORD),
      'POST /assess/simulate': () => json(SIMULATE),
      'POST /assess/counteroffers': () => json(OFFERS),
      'POST /assess/risk-map': () => json(makeMap()),
    });
    renderCase();

    await screen.findByTestId('risk-map-headline');
    const grid = screen.getByRole('grid');
    // Move the lab off its baseline first, then pick the request cell: the lab returns to baseline.
    await user.click(within(grid).getAllByRole('gridcell').find((c) => c.dataset.r === '7' && c.dataset.c === '5'));
    expect(await screen.findByTestId('lab-loaded')).toBeInTheDocument();
    await user.click(within(grid).getAllByRole('gridcell').find((c) => c.dataset.r === '2' && c.dataset.c === '12'));
    await vi.waitFor(() => expect(screen.queryByTestId('lab-loaded')).not.toBeInTheDocument());
    expect(await screen.findByText('Adjust an input to run a scenario')).toBeInTheDocument();
    const sims = api.mock.calls.filter(([url]) => url.endsWith('/assess/simulate')).map(([, init]) => JSON.parse(init.body));
    expect(sims.every((body) => !('AMT_GOODS_PRICE' in body.modifications) || body.modifications.AMT_CREDIT === 438750)).toBe(true);
  });

  it('applies a cell picked before the scenario lab has loaded', async () => {
    const user = userEvent.setup();
    let release;
    const first = new Promise((resolve) => { release = resolve; });
    let calls = 0;
    mockApi({
      [`GET /history/${CASE_ID}`]: () => json(RECORD),
      // The first simulate call (the lab's baseline recompute) waits until released.
      'POST /assess/simulate': async () => { calls += 1; if (calls === 1) await first; return json(SIMULATE); },
      'POST /assess/counteroffers': () => json(OFFERS),
      'POST /assess/risk-map': () => json(makeMap()),
    });
    renderCase();

    await screen.findByTestId('risk-map-headline');
    expect(screen.getByText('Preparing scenarios')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Try in scenario lab' }));
    release();
    expect(await screen.findByTestId('lab-loaded')).toHaveTextContent('438,750 over 48 months');
  });

  it('closes the tooltip when keyboard focus leaves the map', async () => {
    mockApi({
      [`GET /history/${CASE_ID}`]: () => json(RECORD),
      'POST /assess/simulate': () => json(SIMULATE),
      'POST /assess/counteroffers': () => json(OFFERS),
      'POST /assess/risk-map': () => json(makeMap()),
    });
    const { container } = renderCase();

    await screen.findByTestId('risk-map-headline');
    const start = within(screen.getByRole('grid')).getAllByRole('gridcell').find((c) => c.tabIndex === 0);
    fireEvent.focus(start);
    expect(container.querySelector('.ds-riskmap__tip')).toHaveTextContent('The application as submitted');
    fireEvent.blur(start, { relatedTarget: document.body });
    expect(container.querySelector('.ds-riskmap__tip')).toBeNull();
  });

  it('says when the submitted application had no payment', async () => {
    const map = makeMap();
    map.cells[2][12].payment = null;
    map.request.payment = null;
    mockApi({
      [`GET /history/${CASE_ID}`]: () => json(RECORD),
      'POST /assess/simulate': () => json(SIMULATE),
      'POST /assess/counteroffers': () => json(OFFERS),
      'POST /assess/risk-map': () => json(map),
    });
    const { container } = renderCase();

    await screen.findByTestId('risk-map-headline');
    fireEvent.focus(within(screen.getByRole('grid')).getAllByRole('gridcell').find((c) => c.tabIndex === 0));
    expect(container.querySelector('.ds-riskmap__tip')).toHaveTextContent('Payment not provided');
  });

  it('keeps the rest of the case when the map cannot load', async () => {
    mockApi({
      [`GET /history/${CASE_ID}`]: () => json(RECORD),
      'POST /assess/simulate': () => json(SIMULATE),
      'POST /assess/counteroffers': () => json(OFFERS),
      'POST /assess/risk-map': () => json({ detail: 'engine down' }, 503),
    });
    renderCase();

    expect(await screen.findByText('Risk map unavailable')).toBeInTheDocument();
    expect(screen.getByRole('region', { name: 'Counteroffers' })).toBeInTheDocument();
  });
});
