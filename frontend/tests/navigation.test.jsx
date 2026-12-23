/**
 * Navigation: the four sidebar entries, section tabs, header links, old addresses and search.
 */
import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useEffect } from 'react';
import { MemoryRouter, useLocation, useNavigate } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';

import App from '../src/app/App';
import { GITHUB_URL } from '../src/app/links';

afterEach(() => vi.unstubAllGlobals());

/** Page data is not under test: only the review count answers, everything else stays pending. */
function stubApi(pending = 0) {
  vi.stubGlobal('fetch', vi.fn((url) => (new URL(url).pathname === '/reviews/summary'
    ? Promise.resolve({ ok: true, status: 200, json: async () => ({ pending, manual_review_total: pending, automatic_decisions_total: 0, override_rate: null, resolved: { APPROVE: 0, REJECT: 0 }, overrides: { low_side: 0, high_side: 0 } }) })
    : new Promise(() => {}))));
}

let go;
function Probe() {
  const { pathname, search, hash } = useLocation();
  const navigate = useNavigate();
  useEffect(() => { go = navigate; }, [navigate]);
  return <div data-testid="location">{`${pathname}${search}${hash}`}</div>;
}

async function renderAt(...entries) {
  render(
    <MemoryRouter initialEntries={entries} initialIndex={entries.length - 1}>
      <App />
      <Probe />
    </MemoryRouter>,
  );
  await waitFor(() => expect(screen.queryByText('Loading page')).not.toBeInTheDocument(), { timeout: 5000 });
}

const at = () => screen.getByTestId('location').textContent;
const hrefs = (element) => within(element).getAllByRole('link').map((a) => a.getAttribute('href'));

describe('sidebar and header', () => {
  it('has exactly four entries, with the review count on Cases', async () => {
    stubApi(3);
    await renderAt('/assess');
    const nav = screen.getByRole('navigation', { name: 'Primary' });
    expect(hrefs(nav)).toEqual(['/assess', '/cases', '/model', '/business-impact']);
    expect(await within(nav).findByRole('link', { name: 'Cases, 3 waiting for review' })).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Product overview' })).toBeNull();
    expect(document.title).toBe('Assess · Credit Risk Workbench');
  });

  it('links to the tour and AI guide from workbench pages', async () => {
    stubApi();
    await renderAt('/assess');
    expect(hrefs(screen.getByRole('navigation', { name: 'Help' }))).toEqual(['/tour', '/guide']);
  });

  it('links to GitHub from the landing bar and footer', async () => {
    stubApi();
    await renderAt('/');
    const links = screen.getAllByRole('link', { name: 'GitHub' }).filter((a) => !screen.getByRole('main').contains(a));
    expect(links).toHaveLength(2);
    for (const link of links) {
      expect(link).toHaveAttribute('href', GITHUB_URL);
      expect(link).toHaveAttribute('target', '_blank');
      expect(link).toHaveAttribute('rel', 'noreferrer');
    }
    expect(hrefs(screen.getByRole('navigation', { name: 'Footer' }))).toEqual(['/assess', '/cases', '/model', '/tour', '/guide', GITHUB_URL]);
  });
});

describe('section tabs', () => {
  it('switches between cases and the review queue, which is not read as a case ID', async () => {
    stubApi();
    const user = userEvent.setup();
    await renderAt('/cases/review');
    expect(await screen.findByRole('heading', { level: 1, name: 'Review queue' })).toBeInTheDocument();
    expect(document.title).toBe('Review queue · Credit Risk Workbench');
    const tabs = screen.getByRole('navigation', { name: 'Cases sections' });
    expect(hrefs(tabs)).toEqual(['/cases', '/cases/review']);
    expect(within(tabs).getByRole('link', { name: 'Review queue' })).toHaveAttribute('aria-current', 'page');
    expect(within(tabs).getByRole('link', { name: 'All cases' })).not.toHaveAttribute('aria-current');
    await user.click(within(tabs).getByRole('link', { name: 'All cases' }));
    await waitFor(() => expect(at()).toBe('/cases'), { timeout: 5000 });
  });

  it('shows the three model tabs', async () => {
    stubApi();
    await renderAt('/model/challenger');
    const tabs = screen.getByRole('navigation', { name: 'Model sections' });
    expect(hrefs(tabs)).toEqual(['/model', '/model/challenger', '/model/monitoring']);
    expect(within(tabs).getByRole('link', { name: 'Challenger' })).toHaveAttribute('aria-current', 'page');
    expect(within(tabs).getByRole('link', { name: 'Overview' })).not.toHaveAttribute('aria-current');
  });

  it('shows no tabs on a single case', async () => {
    stubApi();
    await renderAt('/cases/802f9a9a-79d0-4811-84ee-3ec1084c1ce4');
    expect(screen.queryByRole('navigation', { name: 'Cases sections' })).toBeNull();
    expect(document.title).toBe('Case · Credit Risk Workbench');
  });
});

describe('old addresses', () => {
  it.each([
    ['/overview', '/cases'],
    ['/review?ambiguous=1', '/cases/review?ambiguous=1'],
    ['/challenger#gates', '/model/challenger#gates'],
    ['/monitoring', '/model/monitoring'],
    ['/pricing', '/business-impact'],
  ])('forwards %s to %s without trapping Back', async (from, to) => {
    stubApi();
    await renderAt('/assess', from);
    await waitFor(() => expect(at()).toBe(to));
    act(() => go(-1));
    await waitFor(() => expect(at()).toBe('/assess'));
  });
});

describe('page search', () => {
  it.each([
    ['pricing', /Business impact/],
    ['profit', /Business impact/],
    ['overview', /Cases/],
    ['champion', /Challenger/],
    ['drift', /Monitoring/],
    ['guide', /AI guide/],
    ['review', /Review queue/],
  ])('finds a page for "%s"', async (query, name) => {
    stubApi();
    const user = userEvent.setup();
    await renderAt('/assess');
    await user.type(screen.getByRole('combobox', { name: 'Search cases and pages' }), query);
    expect(screen.getByRole('option', { name })).toBeInTheDocument();
  });
});
