import { useEffect, useRef, useState } from 'react';

import { usePrefersReducedMotion } from './usePrefersReducedMotion';

/**
 * One short fade-in when an element first enters the viewport (landing page only).
 * With reduced motion, or without IntersectionObserver, content is simply visible.
 */
export function useReveal() {
  const ref = useRef(null);
  const reduced = usePrefersReducedMotion();
  const [seen, setSeen] = useState(false);

  useEffect(() => {
    const el = ref.current;
    if (!el || reduced || typeof IntersectionObserver === 'undefined') return undefined;
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting) {
          setSeen(true);
          observer.disconnect();
        }
      },
      { rootMargin: '0px 0px -10% 0px' },
    );
    observer.observe(el);
    return () => observer.disconnect();
  }, [reduced]);

  const animate = !reduced && typeof IntersectionObserver !== 'undefined';
  return { ref, className: animate ? `reveal ${seen ? 'is-visible' : ''}` : '' };
}
