import { useEffect, useRef } from 'react';

import { usePointerEffectsEnabled } from '../hooks/usePointerEffects';

/**
 * Page backdrop: a fine dot grid. Where the pointer is, nearby dots brighten and a very soft
 * glow follows, like a light passing over the page.
 *
 * Purely decorative (aria-hidden, no pointer events). One passive listener, throttled to
 * animation frames, writes CSS variables directly, so moving the mouse never re-renders
 * React. For touch pointers and reduced motion only the static grid is shown.
 */
export default function AmbientBackdrop({ intensity = 'full' }) {
  const ref = useRef(null);
  const enabled = usePointerEffectsEnabled();

  useEffect(() => {
    const el = ref.current;
    if (!el || !enabled) return undefined;
    let frame = 0;
    let x = 0;
    let y = 0;
    const apply = () => {
      frame = 0;
      el.style.setProperty('--mx', `${x}px`);
      el.style.setProperty('--my', `${y}px`);
    };
    const onMove = (event) => {
      x = event.clientX;
      y = event.clientY;
      el.dataset.active = 'true';
      if (!frame) frame = requestAnimationFrame(apply);
    };
    const onLeave = () => {
      el.dataset.active = 'false';
    };
    window.addEventListener('pointermove', onMove, { passive: true });
    document.documentElement.addEventListener('pointerleave', onLeave);
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener('pointermove', onMove);
      document.documentElement.removeEventListener('pointerleave', onLeave);
    };
  }, [enabled]);

  return (
    <div ref={ref} className={`ambient ambient--${intensity}`} data-interactive={enabled ? 'on' : 'off'} aria-hidden="true">
      <div className="ambient__dots" />
      {enabled && <div className="ambient__lit" />}
      {enabled && <div className="ambient__glow" />}
    </div>
  );
}
