import '@testing-library/jest-dom/vitest';
import { cleanup, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';

import App from '../src/app/App';
import { BLANK_APPLICATION, applyFill } from '../src/lib/describe';
import { validateStep } from '../src/lib/applicantInputs';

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

const RESULT = {
  fields: { AMT_INCOME_TOTAL: 42000, DAYS_EMPLOYED: -1096, CNT_CHILDREN: 2, NAME_HOUSING_TYPE: 'Rented apartment', AMT_CREDIT: 300000, NAME_CONTRACT_TYPE: 'Cash loans', OCCUPATION_TYPE: 'Medicine staff' },
  evidence: {
    AMT_INCOME_TOTAL: 'earns 3,500 a month', DAYS_EMPLOYED: 'there 3 years', CNT_CHILDREN: 'two kids', NAME_HOUSING_TYPE: 'rents a flat',
    AMT_CREDIT: 'a 300k cash loan', NAME_CONTRACT_TYPE: 'cash loan', OCCUPATION_TYPE: 'nurse',
  },
  missing_required: ['NAME_INCOME_TYPE'],
  ignored: [{ topic: 'age', reason: 'Not used: age is not an input to the model.', evidence: '34' }],
  dropped: [{ field: 'AMT_GOODS_PRICE', reason: 'the words it came from are not in your text' }],
  notes: ['Income: 3,500 a month, entered as 42,000 a year.'],
  model: 'claude-opus-5-5',
  prompt_version: 'fill_v1',
};
const AI_ON = { 'GET /ai/status': () => json({ enabled: true, provider: 'claude', model: 'claude-opus-5-5' }), 'GET /reviews/summary': () => json({ pending: 0 }) };

function renderAssess() {
  return render(
    <MemoryRouter initialEntries={['/assess']}>
      <App />
    </MemoryRouter>,
  );
}

async function describeAndFill(user, text = 'Maria is a nurse who earns 3,500 a month and wants a 300k cash loan.') {
  await user.type(await screen.findByLabelText('Description'), text);
  const button = screen.getByRole('button', { name: 'Fill the form' });
  await vi.waitFor(() => expect(button).toBeEnabled());
  await user.click(button);
  return screen.findByRole('status', { name: 'What was read from your description' });
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe('applyFill', () => {
  it('replaces the sample with the API defaults plus what the text stated', () => {
    const summary = applyFill(RESULT);
    expect(summary.data.AMT_INCOME_TOTAL).toBe(42000);
    expect(summary.data.NAME_INCOME_TYPE).toBeNull();
    expect(summary.data.AMT_ANNUITY).toBeNull();
    expect(summary.data.FLAG_OWN_REALTY).toBe(BLANK_APPLICATION.FLAG_OWN_REALTY);
    expect(summary.filled).toHaveLength(7);
  });

  it('says what is missing, what fell back to a default, and where to fix it', () => {
    const summary = applyFill(RESULT);
    expect(summary.missing).toEqual([{ name: 'NAME_INCOME_TYPE', label: 'Income type', step: 2 }]);
    expect(summary.firstGapStep).toBe(2);
    const defaulted = Object.fromEntries(summary.defaulted.map((d) => [d.label, d.value]));
    expect(defaulted).toMatchObject({ 'Household size': '1', 'Owns real estate': 'Yes', 'Owns a car': 'No', 'Employer type': 'Business Entity Type 3' });
    expect(defaulted.Housing).toBeUndefined();
    expect(summary.understood.find((u) => u.name === 'DAYS_EMPLOYED').value).toBe('3 yrs');
  });

  it('reports a complete description as having no gaps', () => {
    const complete = { ...RESULT, missing_required: [], fields: { ...RESULT.fields, NAME_INCOME_TYPE: 'Working' } };
    expect(applyFill(complete).firstGapStep).toBeNull();
  });
});

describe('Describe the applicant', () => {
  it('fills the form from the text, shows the evidence and flags what the text left out', async () => {
    const api = mockApi({ ...AI_ON, 'POST /ai/fill-form': () => json(RESULT) });
    const user = userEvent.setup();
    renderAssess();
    const result = await describeAndFill(user);

    const post = api.mock.calls.find(([url]) => url.endsWith('/ai/fill-form'));
    expect(JSON.parse(post[1].body)).toEqual({ text: 'Maria is a nurse who earns 3,500 a month and wants a 300k cash loan.' });
    expect(within(result).getByText('Annual income')).toBeInTheDocument();
    expect(within(result).getByText('“earns 3,500 a month”')).toBeInTheDocument();
    expect(within(result).getByText('Needed, and not in your text')).toBeInTheDocument();
    expect(within(result).getByText(/Mentioned but not used: age/)).toBeInTheDocument();
    expect(within(result).getByText(/Couldn’t verify, so not filled: Goods price/)).toBeInTheDocument();
    expect(within(result).getByText(/Household size: 1/)).toBeInTheDocument();

    await user.click(within(result).getByRole('button', { name: 'Income type' }));
    expect(screen.getByLabelText(/Annual income/)).toHaveValue(42000);
    expect(screen.getAllByText('From your text').length).toBeGreaterThan(0);
    expect(screen.getByLabelText('Income type')).toHaveValue('');
  });

  it('blocks Continue on the missing required field, then lets the person fill it', async () => {
    mockApi({ ...AI_ON, 'POST /ai/fill-form': () => json(RESULT) });
    const user = userEvent.setup();
    renderAssess();
    const result = await describeAndFill(user);
    await user.click(within(result).getByRole('button', { name: 'Income type' }));
    await user.click(screen.getByRole('button', { name: 'Continue' }));
    expect(screen.getByText('Choose the income type.')).toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText('Income type'), 'Working');
    await user.click(screen.getByRole('button', { name: 'Continue' }));
    expect(screen.queryByText('Choose the income type.')).toBeNull();
    expect(screen.getByLabelText(/^Contract type/)).toHaveValue('Cash loans');
  });

  it('drops the “From your text” note when the person edits that field', async () => {
    mockApi({ ...AI_ON, 'POST /ai/fill-form': () => json(RESULT) });
    const user = userEvent.setup();
    renderAssess();
    const result = await describeAndFill(user);
    await user.click(within(result).getByRole('button', { name: 'Income type' }));
    const badges = () => document.querySelectorAll('.ds-field__badge').length;
    const before = badges();
    expect(before).toBeGreaterThan(0);
    const income = screen.getByLabelText(/^Annual income/);
    await user.clear(income);
    await user.type(income, '50000');
    expect(badges()).toBe(before - 1);
  });

  it('refuses to score a form that still lacks required values', () => {
    const blank = { ...BLANK_APPLICATION };
    expect(validateStep(2, blank)).toMatchObject({ NAME_INCOME_TYPE: 'Choose the income type.', DAYS_EMPLOYED: expect.stringMatching(/employment length/i), AMT_INCOME_TOTAL: expect.any(String) });
    expect(validateStep(3, blank)).toMatchObject({ NAME_CONTRACT_TYPE: 'Choose the contract type.', AMT_CREDIT: expect.any(String) });
    expect(validateStep(1, blank)).toEqual({});
    const sample = { ...blank, AMT_INCOME_TOTAL: 1, NAME_INCOME_TYPE: 'Working', DAYS_EMPLOYED: -100, NAME_CONTRACT_TYPE: 'Cash loans', AMT_CREDIT: 1 };
    expect([1, 2, 3].map((n) => validateStep(n, sample))).toEqual([{}, {}, {}]);
  });

  it('starts over from a sample when one is picked', async () => {
    mockApi({ ...AI_ON, 'POST /ai/fill-form': () => json(RESULT) });
    const user = userEvent.setup();
    renderAssess();
    await describeAndFill(user);
    expect(screen.getByText(/The form was filled from your description/)).toBeInTheDocument();
    await user.click(screen.getByRole('radio', { name: 'Sample A' }));
    expect(screen.queryByText(/The form was filled from your description/)).toBeNull();
    expect(screen.queryAllByText('From your text')).toHaveLength(0);
  });

  it('is switched off with a reason when the server has no AI key', async () => {
    const api = mockApi({ 'GET /ai/status': () => json({ enabled: false }), 'GET /reviews/summary': () => json({ pending: 0 }) });
    renderAssess();
    expect(await screen.findByText(/no AI key is set/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Fill the form' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Continue' })).toBeEnabled();
    expect(api.mock.calls.some(([url]) => url.endsWith('/ai/fill-form'))).toBe(false);
  });

  it('needs at least a short description before it will call the server', async () => {
    mockApi({ ...AI_ON });
    const user = userEvent.setup();
    renderAssess();
    const button = await screen.findByRole('button', { name: 'Fill the form' });
    await vi.waitFor(() => expect(button).toBeDisabled());
    await user.type(screen.getByLabelText('Description'), 'short');
    expect(button).toBeDisabled();
  });

  it('shows the server’s message when the AI is busy or fails, and keeps the form as it was', async () => {
    mockApi({ ...AI_ON, 'POST /ai/fill-form': () => json({ detail: 'Too many requests. Try again in about 40 seconds.' }, 429) });
    const user = userEvent.setup();
    renderAssess();
    await user.type(await screen.findByLabelText('Description'), 'A long enough description of an applicant.');
    await vi.waitFor(() => expect(screen.getByRole('button', { name: 'Fill the form' })).toBeEnabled());
    await user.click(screen.getByRole('button', { name: 'Fill the form' }));
    expect(await screen.findByText('Slow down a little')).toBeInTheDocument();
    expect(screen.getByText(/Try again in about 40 seconds/)).toBeInTheDocument();
    expect(screen.queryByText(/The form was filled from your description/)).toBeNull();
  });

  it('offers example descriptions that fill the box', async () => {
    mockApi({ ...AI_ON });
    const user = userEvent.setup();
    renderAssess();
    await user.click(await screen.findByRole('button', { name: 'Retired driver' }));
    expect(screen.getByLabelText('Description').value).toContain('Raj is a retired driver');
  });
});
