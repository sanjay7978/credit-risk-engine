/**
 * The Assess page: one-click sample cards above the full form.
 */
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';

import App from '../src/app/App';
import { DEFAULT_PRESETS } from '../src/presets';

const CASE_ID = '802f9a9a-79d0-4811-84ee-3ec1084c1ce4';
const POLICY = { policy_version: 'illustrative_policy_v1', thresholds: { approve_threshold: 0.1, review_threshold: 0.2 } };
const RECORD = {
  id: 1,
  assessment_id: CASE_ID,
  created_at: '2026-09-30T19:17:00+00:00',
  applicant_data: DEFAULT_PRESETS.medium_risk.data,
  raw_probability: 0.6531,
  calibrated_pd: 0.1543,
  risk_category: 'MEDIUM',
  decision: 'MANUAL_REVIEW',
  reason_codes: [],
  policy_version: 'illustrative_policy_v1',
  bundle_id: 'champion-v1.0.0',
  bundle_hash: '6638420e4c0522d5',
};

const json = (body, status = 200) => ({ ok: status < 300, status, json: async () => body });
const assessed = () => json({ ...RECORD, pd: 0.1543, policy: POLICY });

function mockApi(assessHandler = assessed) {
  const fetchMock = vi.fn(async (url, init = {}) => {
    const { pathname } = new URL(url);
    if (pathname === '/assess' && init.method === 'POST') return assessHandler();
    if (pathname === `/history/${CASE_ID}`) return json(RECORD);
    return json({ detail: 'not mocked' }, 404);
  });
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}

const posts = (api) => api.mock.calls.filter(([url, init]) => url.endsWith('/assess') && init?.method === 'POST');

function LocationProbe() {
  return <div data-testid="location">{useLocation().pathname}</div>;
}

async function renderAt(path = '/assess') {
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
      <LocationProbe />
    </MemoryRouter>,
  );
  await waitFor(() => expect(screen.queryByText('Loading page')).not.toBeInTheDocument());
}

const scoreButton = (sample) => screen.getByRole('button', { name: `Score this applicant: ${sample}` });

describe('Assess sample cards', () => {
  it('shows three made-up samples above the own-details form', async () => {
    mockApi();
    await renderAt();
    expect(screen.getByRole('heading', { level: 1, name: 'Assess an applicant' })).toBeInTheDocument();
    for (const sample of ['Sample A', 'Sample B', 'Sample C']) {
      expect(screen.getByRole('heading', { level: 3, name: sample })).toBeInTheDocument();
      expect(scoreButton(sample)).toBeEnabled();
    }
    expect(screen.getByText(/All three are made up/)).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 2, name: 'Enter your own details' })).toHaveAttribute('id', 'own-details');
  });

  it.each([['Sample A', 'low_risk'], ['Sample B', 'medium_risk'], ['Sample C', 'high_risk']])(
    '%s scores its own preset and opens the case',
    async (sample, key) => {
      const api = mockApi();
      const user = userEvent.setup();
      await renderAt();
      await user.click(scoreButton(sample));
      await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent(`/cases/${CASE_ID}`));
      expect(posts(api)).toHaveLength(1);
      expect(JSON.parse(posts(api)[0][1].body)).toEqual(DEFAULT_PRESETS[key].data);
    },
  );

  it('blocks every other scoring button while one request is pending', async () => {
    let finish;
    const api = mockApi(() => new Promise((resolve) => { finish = resolve; }));
    const user = userEvent.setup();
    await renderAt();
    for (let i = 0; i < 4; i += 1) await user.click(screen.getByRole('button', { name: 'Continue' }));

    await user.dblClick(scoreButton('Sample A'));
    expect(scoreButton('Sample A')).toHaveAttribute('aria-busy', 'true');
    expect(scoreButton('Sample B')).toBeDisabled();
    expect(scoreButton('Sample C')).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Run assessment' })).toBeDisabled();
    expect(screen.getByText(/up to a minute/)).toHaveAttribute('role', 'status');
    expect(posts(api)).toHaveLength(1);

    finish(assessed());
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent(`/cases/${CASE_ID}`));
  });

  it('shows the failure by the cards and retries that sample', async () => {
    let fail = true;
    const api = mockApi(() => (fail ? json({ detail: 'Database audit persistence failed.' }, 503) : assessed()));
    const user = userEvent.setup();
    await renderAt();
    await user.click(scoreButton('Sample C'));

    const alert = await screen.findByRole('alert');
    expect(within(alert).getByText('Decision not recorded')).toBeInTheDocument();
    expect(scoreButton('Sample C')).toBeEnabled();
    fail = false;
    await user.click(within(alert).getByRole('button', { name: 'Retry Sample C' }));
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent(`/cases/${CASE_ID}`));
    expect(JSON.parse(posts(api)[1][1].body)).toEqual(DEFAULT_PRESETS.high_risk.data);
  });

  it('still scores the edited form, with the cards disabled meanwhile', async () => {
    let finish;
    const api = mockApi(() => new Promise((resolve) => { finish = resolve; }));
    const user = userEvent.setup();
    await renderAt();
    await user.click(screen.getByRole('radio', { name: 'Sample C' }));
    await user.click(screen.getByRole('button', { name: 'Continue' }));
    const income = screen.getByLabelText('Annual income');
    await user.clear(income);
    await user.type(income, '225000');
    for (let i = 0; i < 3; i += 1) await user.click(screen.getByRole('button', { name: 'Continue' }));
    await user.click(screen.getByRole('button', { name: 'Run assessment' }));

    expect(scoreButton('Sample A')).toBeDisabled();
    expect(JSON.parse(posts(api)[0][1].body)).toEqual({ ...DEFAULT_PRESETS.high_risk.data, AMT_INCOME_TOTAL: 225000 });
    finish(assessed());
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent(`/cases/${CASE_ID}`));
  });

  it('brings the own-details section into view from the hash', async () => {
    mockApi();
    const scrolled = vi.fn();
    Element.prototype.scrollIntoView = function scrollIntoView() { scrolled(this.id); };
    try {
      await renderAt('/assess#own-details');
      await waitFor(() => expect(scrolled).toHaveBeenCalledWith('own-details'));
    } finally {
      delete Element.prototype.scrollIntoView;
    }
  });
});
