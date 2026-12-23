/** Landing page: a short page with the technical detail behind closed disclosures. */
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import App from '../src/app/App';

const IDS = ['workflow', 'capabilities', 'sculpture', 'limits'];
const openIds = () => IDS.filter((id) => document.getElementById(id).open);

beforeEach(() => {
  vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, status: 200, json: async () => ({}) })));
  Element.prototype.scrollIntoView = vi.fn();
});
afterEach(() => {
  delete Element.prototype.scrollIntoView;
  window.history.replaceState(null, '', '/');
});

const renderLanding = () => render(<MemoryRouter><App /></MemoryRouter>);

describe('Landing page layout', () => {
  it('offers both hero actions, the example and the model link', () => {
    renderLanding();
    expect(screen.getByRole('link', { name: 'See a real decision' })).toHaveAttribute('href', '/demo');
    expect(screen.getByRole('link', { name: 'Try your own application' })).toHaveAttribute('href', '/assess#own-details');
    expect(screen.getByText(/Example output for a synthetic sample \(Sample B\)/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'See the model in detail' })).toHaveAttribute('href', '/model');
  });

  it('keeps the four disclosures closed, with their full content in the DOM', () => {
    renderLanding();
    expect(openIds()).toEqual([]);
    const inside = (id) => within(document.getElementById(id));
    expect(document.querySelectorAll('#workflow .workflow__step')).toHaveLength(8);
    expect(document.querySelectorAll('#capabilities .capability')).toHaveLength(4);
    expect(inside('sculpture').getByText('Distance from the center')).toBeInTheDocument();
    expect(document.querySelectorAll('#limits .limits__item').length).toBeGreaterThan(0);
  });

  it('opens the matching disclosure from a bar link', async () => {
    const user = userEvent.setup();
    renderLanding();
    await user.click(within(screen.getByRole('navigation', { name: 'Page sections' })).getByRole('link', { name: 'Limits' }));
    expect(openIds()).toEqual(['limits']);
    expect(Element.prototype.scrollIntoView).toHaveBeenCalled();
  });

  it('opens the disclosure named by the address, on load and on hashchange', async () => {
    window.history.replaceState(null, '', '/#capabilities');
    renderLanding();
    await waitFor(() => expect(openIds()).toEqual(['capabilities']));
    window.history.replaceState(null, '', '/#workflow');
    window.dispatchEvent(new HashChangeEvent('hashchange'));
    expect(openIds()).toEqual(['workflow', 'capabilities']);
  });
});
