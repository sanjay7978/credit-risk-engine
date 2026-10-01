import { useEffect, useRef, useState } from 'react';

import { usePrefersReducedMotion } from './usePrefersReducedMotion';

const easeOutExpo = (t) => (t >= 1 ? 1 : 1 - 2 ** (-10 * t));

/**
 * Animate a number toward `target`. Returns the current display value.
 * With prefers-reduced-motion (or duration 0) the target is returned immediately.
 */
export function useTween(target, { duration = 420, from = 0 } = {}) {
  const reduced = usePrefersReducedMotion();
  const animate = !reduced && duration > 0;
  const [value, setValue] = useState(from);
  const valueRef = useRef(from);

  useEffect(() => {
    if (!animate) {
      valueRef.current = target;
      return undefined;
    }
    const start = valueRef.current;
    const startedAt = performance.now();
    let frame = requestAnimationFrame(function step(now) {
      const t = Math.min(1, (now - startedAt) / duration);
      const next = start + (target - start) * easeOutExpo(t);
      valueRef.current = next;
      setValue(next);
      if (t < 1) frame = requestAnimationFrame(step);
    });
    return () => cancelAnimationFrame(frame);
  }, [target, duration, animate]);

  return animate ? value : target;
}
