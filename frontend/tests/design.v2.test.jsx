import { render, renderHook, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import StatTile from '../src/design/components/StatTile';
import StatusBadge, { StatusDot } from '../src/design/components/StatusBadge';
import { useSpotlight, useTilt } from '../src/design/hooks/usePointerEffects';

function mockMedia({ fine, reduced }) {
  vi.stubGlobal('matchMedia', (query) => ({
    matches: query.includes('pointer: fine') ? fine : query.includes('reduced-motion') ? reduced : false,
    media: query,
    addEventListener: () => {},
    removeEventListener: () => {},
  }));
}

describe('pointer effects gating', () => {
  it('is active for a fine pointer without reduced motion', () => {
    mockMedia({ fine: true, reduced: false });
    expect(renderHook(() => useTilt()).result.current).toMatchObject({ 'data-tilt': 'on' });
    expect(renderHook(() => useSpotlight()).result.current).toMatchObject({ 'data-spotlight': 'on' });
  });

  it('is off under reduced motion', () => {
    mockMedia({ fine: true, reduced: true });
    expect(renderHook(() => useTilt()).result.current).toEqual({});
    expect(renderHook(() => useSpotlight()).result.current).toEqual({});
  });

  it('is off for touch / coarse pointers', () => {
    mockMedia({ fine: false, reduced: false });
    expect(renderHook(() => useTilt()).result.current).toEqual({});
  });
});

describe('status vocabulary', () => {
  it('always pairs status with text', () => {
    render(<><StatusDot status="error" label="Engine unreachable" /><StatusBadge status="ok">Passed</StatusBadge></>);
    expect(screen.getByText('Engine unreachable')).toBeInTheDocument();
    expect(screen.getByText('Passed')).toBeInTheDocument();
  });

  it('StatTile shows a busy placeholder instead of a fake value while loading', () => {
    render(<StatTile label="Approve" loading />);
    expect(screen.getByText('Approve').nextSibling).toHaveAttribute('aria-busy', 'true');
  });
});

describe('AmbientBackdrop', async () => {
  const { default: AmbientBackdrop } = await import('../src/design/components/AmbientBackdrop');

  it('lights the dots near the pointer only for fine pointers without reduced motion', () => {
    mockMedia({ fine: true, reduced: false });
    const { container, unmount } = render(<AmbientBackdrop />);
    const root = container.querySelector('.ambient');
    expect(root).toHaveAttribute('aria-hidden', 'true');
    expect(root).toHaveAttribute('data-interactive', 'on');
    expect(container.querySelector('.ambient__lit')).not.toBeNull();
    expect(container.querySelector('.ambient__torch')).not.toBeNull();
    unmount();
  });

  it('is a static studio stage with a dot grid under reduced motion or touch', () => {
    mockMedia({ fine: true, reduced: true });
    const { container } = render(<AmbientBackdrop />);
    expect(container.querySelector('.ambient')).toHaveAttribute('data-interactive', 'off');
    expect(container.querySelector('.ambient__lit')).toBeNull();
    expect(container.querySelector('.ambient__torch')).toBeNull();
    for (const layer of ['spot', 'floor', 'dots', 'vignette', 'grain']) expect(container.querySelector(`.ambient__${layer}`)).not.toBeNull();
  });
});

describe('stat tile count-up', () => {
  it('keeps the true value for assistive technology while the digits count up, then settles on it', async () => {
    mockMedia({ fine: true, reduced: false });
    const { container } = render(<StatTile label="Recorded cases" value="1,234" />);
    const value = container.querySelector('.ds-stat-tile__value');
    expect(value.querySelector('.ds-visually-hidden')).toHaveTextContent('1,234');
    expect(value.querySelector('[aria-hidden="true"]')).not.toHaveTextContent('1,234');
    // The count-up takes 0.7s; allow headroom for a busy machine.
    await vi.waitFor(() => expect(value.textContent).toBe('1,234'), { timeout: 6000 });
    expect(value.querySelector('[aria-hidden="true"]')).toBeNull();
  });

  it('shows the value at once under reduced motion and leaves non-numbers alone', () => {
    mockMedia({ fine: true, reduced: true });
    const { container, rerender } = render(<StatTile label="Override rate" value="5.0%" />);
    expect(container.querySelector('.ds-stat-tile__value').textContent).toBe('5.0%');
    rerender(<StatTile label="Override rate" value="—" />);
    expect(container.querySelector('.ds-stat-tile__value').textContent).toBe('—');
  });
});
