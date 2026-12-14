import { readFileSync } from 'node:fs';
import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';

import Shell from '../src/app/Shell';
import { categoryLabel, categoryOptions, MODEL_CATEGORIES } from '../src/lib/vocab';

afterEach(() => vi.unstubAllGlobals());

describe('mobile navigation', () => {
  it('marks which edges of the overflowing tab strip hide more tabs', () => {
    vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, status: 200, json: async () => ({ pending: 0 }) })));
    const sizes = vi.spyOn(HTMLElement.prototype, 'scrollWidth', 'get').mockReturnValue(900);
    const widths = vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockReturnValue(375);
    render(
      <MemoryRouter initialEntries={['/overview']}>
        <Routes><Route element={<Shell />}><Route path="overview" element={<p>page</p>} /></Route></Routes>
      </MemoryRouter>,
    );
    const nav = screen.getByRole('navigation', { name: 'Primary' });
    expect(nav.dataset.fadeEnd).toBe('true');
    expect(nav.dataset.fadeStart).toBe('false');
    nav.scrollLeft = 300;
    fireEvent.scroll(nav);
    expect(nav.dataset.fadeStart).toBe('true');
    // Every tab stays a real, focusable link.
    expect(screen.getAllByRole('link', { name: /Overview|Cases|Monitoring/ }).length).toBeGreaterThan(2);
    sizes.mockRestore();
    widths.mockRestore();
  });

  it('styles the strip with fades and scroll snapping on narrow screens', () => {
    const css = readFileSync('src/app/app.css', 'utf8');
    expect(css).toMatch(/scroll-snap-type: x proximity/);
    expect(css).toMatch(/\.app-nav\[data-fade-end='true'\]\s*\{\s*mask-image/);
  });
});

describe('risk map containment', () => {
  it('lets the map shrink inside its card so only the frame scrolls', () => {
    const css = readFileSync('src/design/design.css', 'utf8');
    expect(css).toMatch(/\.ds-riskmap \{[^}]*min-width: 0/);
    expect(css).toMatch(/\.ds-riskmap__scroll \{[^}]*min-width: 0[^}]*overflow-x: auto/);
  });
});

describe('dataset vocabulary labels', () => {
  it('relabels for display only and keeps the encoder values', () => {
    expect(categoryLabel('XNA')).toBe('Not specified');
    expect(categoryLabel('Business Entity Type 3')).toBe('Business entity (category 3)');
    expect(categoryLabel('Industry: type 10')).toBe('Industry (category 10)');
    expect(categoryLabel('School')).toBe('School');
    expect(categoryOptions('ORGANIZATION_TYPE').map((o) => o.value)).toEqual(MODEL_CATEGORIES.ORGANIZATION_TYPE);
  });
});
