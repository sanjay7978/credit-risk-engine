import { Suspense, lazy, useEffect, useRef, useState } from 'react';

import { usePrefersReducedMotion } from '../design/hooks/usePrefersReducedMotion';
import SculpturePoster from './SculpturePoster';
import { supportsWebGL, useSculpture } from './sculpture';

const CrystalSculpture = lazy(() => import('./CrystalSculpture'));

const prefersReduced = () => typeof window !== 'undefined' && !!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

/**
 * The hero's stage: the realistic WebGL sculpture when the browser can draw it and motion is
 * welcome, otherwise a still of the same scene. The scene renders only while the hero is on
 * screen and the tab is visible; scroll progress is passed by ref (no re-renders) and exposed
 * as --hero-progress for the CSS fade.
 */
export default function SculptureStage() {
  const ref = useRef(null);
  const scroll = useRef(0);
  const reduced = usePrefersReducedMotion();
  const [webgl] = useState(() => !prefersReduced() && supportsWebGL());
  const data = useSculpture();
  const [active, setActive] = useState(true);
  const live = webgl && !reduced && data;

  useEffect(() => {
    const el = ref.current;
    if (!el || !live) return undefined;
    let onScreen = true;
    const sync = () => setActive(onScreen && !document.hidden);
    const observer = new IntersectionObserver(([entry]) => { onScreen = entry.isIntersecting; sync(); });
    observer.observe(el);
    let frame = 0;
    const onScroll = () => {
      if (frame) return;
      frame = requestAnimationFrame(() => {
        frame = 0;
        const rect = el.getBoundingClientRect();
        const progress = Math.min(1, Math.max(0, -rect.top / Math.max(1, rect.height)));
        scroll.current = progress;
        el.style.setProperty('--hero-progress', progress.toFixed(3));
      });
    };
    window.addEventListener('scroll', onScroll, { passive: true });
    document.addEventListener('visibilitychange', sync);
    onScroll();
    return () => {
      observer.disconnect();
      cancelAnimationFrame(frame);
      window.removeEventListener('scroll', onScroll);
      document.removeEventListener('visibilitychange', sync);
    };
  }, [live]);

  const poster = <SculpturePoster data={data} />;
  return (
    <div ref={ref} className={`sculpture ${live ? 'sculpture--live' : 'sculpture--still'}`}>
      {live ? (
        <Suspense fallback={poster}>
          <CrystalSculpture data={data} active={active} scroll={scroll} />
        </Suspense>
      ) : poster}
    </div>
  );
}
