/**
 * Characterization tests: they pin the CURRENT behavior of App.jsx so refactors can be
 * checked against it. They assert what the UI does today, not what it should do later.
 */
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';

import App from '../src/App.jsx';

const ASSESSMENT = {
  assessment_id: '11111111-2222-3333-4444-555555555555',
  model_version: 'xgboost_calibrated_v1',
  raw_probability: 0.6531,
  pd: 0.1543,
  risk_category: 'MEDIUM',
  decision: 'MANUAL_REVIEW',
  reason_codes: [
    {
      feature: 'employment_years',
      direction: 'increases_risk',
      shap_value: 0.2399,
      reason: 'Shorter employment tenure contributed to higher predicted risk.',
    },
    {
      feature: 'goods_to_credit',
      direction: 'decreases_risk',
      shap_value: -0.0745,
      reason: 'A higher goods-to-credit ratio contributed to lower predicted risk.',
    },
  ],
  policy: {
    policy_version: 'illustrative_policy_v1',
    thresholds: { approve_threshold: 0.1, review_threshold: 0.2 },
  },
  bundle_id: 'champion-v1.0.0',
  bundle_hash: 'abc123',
  bundle_model_version: 'v1.0.0',
  calibration_version: 'platt_v1.0.0',
  feature_pipeline_version: 'features_v1.0.0',
};

const HISTORY = {
  items: [
    {
      assessment_id: 'aaaaaaaa-0000-0000-0000-000000000001',
      created_at: '2026-09-30T17:57:56+00:00',
      raw_probability: 0.3586,
      calibrated_pd: 0.0445,
      risk_category: 'LOW',
      decision: 'APPROVE',
      model_version: 'xgboost_calibrated_v1',
      policy_version: 'illustrative_policy_v1',
      bundle_id: 'champion-v1.0.0',
    },
    {
      assessment_id: 'bbbbbbbb-0000-0000-0000-000000000002',
      created_at: '2026-09-30T17:58:10+00:00',
      raw_probability: 0.7294,
      calibrated_pd: 0.2145,
      risk_category: 'HIGH',
      decision: 'REJECT',
      model_version: 'xgboost_calibrated_v1',
      policy_version: 'illustrative_policy_v1',
      bundle_id: 'champion-v1.0.0',
    },
  ],
  total_count: 2,
  limit: 30,
  offset: 0,
};

function jsonResponse(body, status = 200) {
  return { ok: status >= 200 && status < 300, status, json: async () => body };
}

function mockFetch(routes) {
  const fetchMock = vi.fn(async (url) => {
    const path = new URL(url).pathname;
    const handler = routes[path];
    if (!handler) throw new Error(`Unexpected request to ${url}`);
    return handler();
  });
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}

async function submitCurrentForm(user) {
  for (let step = 0; step < 3; step += 1) {
    await user.click(screen.getByRole('button', { name: /Continue/ }));
  }
  await user.click(screen.getByRole('button', { name: 'Assess Credit Risk' }));
}

describe('App (current behavior)', () => {
  it('renders the four-step assessment stepper on the first step', () => {
    render(<App />);
    const stepper = screen.getByRole('navigation', { name: 'Assessment Form Progress' });
    for (const label of ['Applicant', 'Income & Work', 'Loan Details', 'Review']) {
      expect(within(stepper).getByText(label)).toBeInTheDocument();
    }
    expect(screen.getByText('Step 1 — Applicant Background & Demographics')).toBeInTheDocument();
  });

  it('fills the form from a dataset preset', async () => {
    const user = userEvent.setup();
    render(<App />);
    // Default preset is medium risk (household size 1); low risk has household size 2.
    expect(screen.getByLabelText(/Household Size/)).toHaveValue(1);
    await user.click(screen.getByRole('button', { name: 'Low Risk (Row 1)' }));
    expect(screen.getByLabelText(/Household Size/)).toHaveValue(2);
  });

  it('renders the decision banner and calibrated PD from a successful /assess response', async () => {
    const fetchMock = mockFetch({ '/assess': () => jsonResponse(ASSESSMENT) });
    const user = userEvent.setup();
    render(<App />);

    await submitCurrentForm(user);

    expect(await screen.findByText('MANUAL REVIEW', { selector: '#decision-val' })).toBeInTheDocument();
    expect(screen.getByText('MEDIUM Risk')).toBeInTheDocument();
    expect(document.getElementById('calibrated-pd')).toHaveTextContent('15.43%');
    expect(document.getElementById('raw-probability')).toHaveTextContent('65.31%');
    expect(screen.getByText(ASSESSMENT.assessment_id)).toBeInTheDocument();
    expect(screen.getByText(ASSESSMENT.reason_codes[0].reason)).toBeInTheDocument();

    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe('http://localhost:8000/assess');
    expect(init.method).toBe('POST');
    expect(JSON.parse(init.body).CNT_FAM_MEMBERS).toBe(1);
  });

  it('shows the backend detail message when /assess returns 503', async () => {
    const detail = 'Database audit persistence failed. The assessment could not be committed to audit logs: down';
    mockFetch({ '/assess': () => jsonResponse({ detail }, 503) });
    const user = userEvent.setup();
    render(<App />);

    await submitCurrentForm(user);

    const alert = await screen.findByText(detail);
    expect(alert).toHaveAttribute('id', 'error-alert');
    expect(document.getElementById('results-card')).toBeNull();
  });

  it('lists audit records on the history tab', async () => {
    const fetchMock = mockFetch({ '/history': () => jsonResponse(HISTORY) });
    const user = userEvent.setup();
    render(<App />);

    await user.click(screen.getByRole('button', { name: /Audit History Ledger/ }));

    const table = await screen.findByRole('table');
    const rows = within(table).getAllByRole('row').slice(1);
    expect(rows).toHaveLength(2);
    expect(within(rows[0]).getByText('4.45%')).toBeInTheDocument();
    expect(within(rows[1]).getByText('21.45%')).toBeInTheDocument();
    expect(fetchMock.mock.calls[0][0]).toBe('http://localhost:8000/history?limit=30');
  });
});
