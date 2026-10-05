import { useCallback, useSyncExternalStore } from 'react';

import { usePrefersReducedMotion } from './usePrefersReducedMotion';

const FINE_POINTER = '(hover: hover) and (pointer: fine)';

function subscribe(onChange) {
  if (typeof window === 'undefined' || !window.matchMedia) return () => {};
  const mql = window.matchMedia(FINE_POINTER);
  mql.addEventListener('change', onChange);
  return () => mql.removeEventListener('change', onChange);
}

const getSnapshot = () => typeof window !== 'undefined' && !!window.matchMedia && window.matchMedia(FINE_POINTER).matches;

/** True when the primary input is a mouse/trackpad that can hover. */
export function useFinePointer() {
  return useSyncExternalStore(subscribe, getSnapshot, () => false);
}

/**
 * Pointer-driven effects are enabled only for fine pointers and when the user has not asked
 * for reduced motion. Touch users and reduced-motion users get the static design.
 */
export function usePointerEffectsEnabled() {
  const fine = useFinePointer();
  const reduced = usePrefersReducedMotion();
  return fine && !reduced;
}

/**
 * Subtle perspective tilt (decorative surfaces only, never data). Writes CSS variables
 * directly on the element, so pointer movement does not re-render React.
 * Pair with the `.ds-tilt` class.
 */
export function useTilt({ max = 3 } = {}) {
  const enabled = usePointerEffectsEnabled();
  const onPointerMove = useCallback((event) => {
    const el = event.currentTarget;
    const rect = el.getBoundingClientRect();
    const x = (event.clientX - rect.left) / rect.width - 0.5;
    const y = (event.clientY - rect.top) / rect.height - 0.5;
    el.style.setProperty('--tilt-x', `${(-y * max).toFixed(2)}deg`);
    el.style.setProperty('--tilt-y', `${(x * max).toFixed(2)}deg`);
  }, [max]);
  const onPointerLeave = useCallback((event) => {
    event.currentTarget.style.setProperty('--tilt-x', '0deg');
    event.currentTarget.style.setProperty('--tilt-y', '0deg');
  }, []);
  return enabled ? { onPointerMove, onPointerLeave, 'data-tilt': 'on' } : {};
}

/**
 * Soft highlight that follows the cursor. Pair with the `.ds-spotlight` class.
 */
export function useSpotlight() {
  const enabled = usePointerEffectsEnabled();
  const onPointerMove = useCallback((event) => {
    const el = event.currentTarget;
    const rect = el.getBoundingClientRect();
    el.style.setProperty('--spot-x', `${event.clientX - rect.left}px`);
    el.style.setProperty('--spot-y', `${event.clientY - rect.top}px`);
  }, []);
  return enabled ? { onPointerMove, 'data-spotlight': 'on' } : {};
}
