/** /demo: a labelled saved example while the live case is set up, and the landing wake-up call. */
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { StrictMode } from 'react';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import App from '../src/app/App';
import { TOUR_CASE_KEY } from '../src/lib/tour';

const CASE_ID = '5a9395dc-31b4-4384-baf1-e820484c06b3';
const CREATED = { assessment_id: CASE_ID, policy: { policy_version: 'p', thresholds: { approve_threshold: 0.1, review_threshold: 0.2 } } };

function json(body, status = 200) {
  return { ok: status >= 200 && status < 300, status, json: async () => body };
}

// The case page is not under test: its own requests just stay pending.
function mockApi(routes) {
  const fetchMock = vi.fn(async (url, init = {}) => {
    const handler = routes[`${init.method ?? 'GET'} ${new URL(url).pathname}`];
    return handler ? handler() : new Promise(() => {});
  });
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}

function LocationProbe() {
  const location = useLocation();
  return <div data-testid="location">{`${location.pathname}${location.search}`}</div>;
}

const renderAt = (path) => render(
  <StrictMode>
    <MemoryRouter initialEntries={[path]}>
      <App />
      <LocationProbe />
    </MemoryRouter>
  </StrictMode>,
);
const posts = (api) => api.mock.calls.filter(([url, init]) => new URL(url).pathname === '/assess' && init?.method === 'POST');

beforeEach(() => {
  const data = new Map();
  vi.stubGlobal('localStorage', {
    getItem: (key) => (data.has(key) ? data.get(key) : null),
    setItem: (key, value) => data.set(key, String(value)),
    removeItem: (key) => data.delete(key),
  });
  Element.prototype.scrollIntoView = vi.fn();
});

describe('/demo', () => {
  it('labels the saved example while scoring, then opens the live case without the tour', async () => {
    let finish;
    const api = mockApi({ 'POST /assess': () => new Promise((resolve) => { finish = resolve; }) });
    renderAt('/demo');
    expect(await screen.findByRole('heading', { level: 1, name: 'A real decision' })).toBeInTheDocument();
    const example = screen.getByRole('region', { name: 'Saved example' });
    expect(within(example).getByText(/This is not a live result/)).toBeInTheDocument();
    expect(within(example).getByText(/chance that this applicant has trouble repaying/)).toBeInTheDocument();
    expect(screen.getByText(/Scoring this applicant live now/)).toHaveAttribute('role', 'status');

    finish(json(CREATED));
    await waitFor(() => expect(screen.getByTestId('location').textContent).toBe(`/cases/${CASE_ID}`));
    expect(posts(api)).toHaveLength(1);
    expect(posts(api)[0][0]).toContain('source=tour');
    expect(window.localStorage.getItem(TOUR_CASE_KEY)).toBe(CASE_ID);
  });

  it('reuses the remembered case instead of recording another', async () => {
    window.localStorage.setItem(TOUR_CASE_KEY, CASE_ID);
    // Found for the setup; the case page's own read of it then stays pending.
    let reads = 0;
    const api = mockApi({ [`GET /history/${CASE_ID}`]: () => (++reads === 1 ? json({ assessment_id: CASE_ID }) : new Promise(() => {})) });
    renderAt('/demo');
    await waitFor(() => expect(screen.getByTestId('location').textContent).toBe(`/cases/${CASE_ID}`));
    expect(posts(api)).toHaveLength(0);
  });

  it('keeps the example and offers a retry when scoring fails', async () => {
    let attempts = 0;
    const api = mockApi({ 'POST /assess': () => (++attempts === 1 ? json({ detail: 'down' }, 503) : json(CREATED)) });
    const user = userEvent.setup();
    renderAt('/demo');
    const alert = await screen.findByRole('alert');
    expect(within(alert).getByText('Decision not recorded')).toBeInTheDocument();
    expect(screen.getByRole('region', { name: 'Saved example' })).toBeInTheDocument();
    expect(screen.queryByText(/Scoring this applicant live now/)).toBeNull();

    await user.click(within(alert).getByRole('button', { name: 'Retry' }));
    await waitFor(() => expect(screen.getByTestId('location').textContent).toBe(`/cases/${CASE_ID}`));
    expect(posts(api)).toHaveLength(2);
  });
});

describe('Landing page', () => {
  it('leads with one click to a real decision and wakes the engine', async () => {
    const api = mockApi({ 'GET /health': () => { throw new TypeError('asleep'); } });
    renderAt('/');
    expect(screen.getByRole('link', { name: 'See a real decision' })).toHaveAttribute('href', '/demo');
    expect(screen.getByRole('link', { name: 'Try your own application' })).toHaveAttribute('href', '/assess#own-details');
    await waitFor(() => expect(api.mock.calls.some(([url]) => new URL(url).pathname === '/health')).toBe(true));
    expect(screen.queryByRole('alert')).toBeNull();
  });
});
