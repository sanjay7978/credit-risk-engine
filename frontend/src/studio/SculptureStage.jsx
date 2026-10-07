import { Suspense, lazy, useEffect, useRef, useState } from 'react';

import { usePrefersReducedMotion } from '../design/hooks/usePrefersReducedMotion';
import SculpturePoster from './SculpturePoster';
import { useMediaQuery } from './hooks';
import { supportsWebGL, useSculpture } from './sculpture';

const CrystalSculpture = lazy(() => import('./CrystalSculpture'));

const prefersReduced = () => typeof window !== 'undefined' && !!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
const clamp01 = (v) => Math.min(1, Math.max(0, v));

/**
 * The hero's stage: the realistic WebGL sculpture when the browser can draw it and motion is
 * welcome, otherwise a still of the same scene. The scene renders only while the hero is on
 * screen and the tab is visible.
 *
 * On wide screens with the live scene the hero zooms: `track` (the hero section) becomes a tall
 * scroll track whose stage pins, and progress through it (0 to 1) drives the camera into the
 * sculpture. `onZoomChange` tells the hero when to lay out as a track. Elsewhere progress is how
 * far the stage has scrolled off screen. Progress reaches the scene by ref (no re-renders) and
 * the page as --hero-progress on the track's parent (so the hero and the section after it can
 * both follow it); once the copy has faded, `data-zoomed` on the track marks it as gone.
 */
export default function SculptureStage({ track, onZoomChange }) {
  const ref = useRef(null);
  const scroll = useRef(0);
  const reduced = usePrefersReducedMotion();
  const [webgl] = useState(() => !prefersReduced() && supportsWebGL());
  const data = useSculpture();
  const [active, setActive] = useState(true);
  const wide = useMediaQuery('(min-width: 1024px)');
  const live = Boolean(webgl && !reduced && data);
  const zoom = live && wide;

  useEffect(() => {
    onZoomChange?.(zoom);
  }, [zoom, onZoomChange]);

  useEffect(() => {
    const el = ref.current;
    const host = track?.current ?? el;
    const page = host.parentElement ?? host;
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
        const rect = (zoom ? host : el).getBoundingClientRect();
        const range = zoom ? rect.height - window.innerHeight : rect.height;
        const progress = clamp01(-rect.top / Math.max(1, range));
        scroll.current = progress;
        page.style.setProperty('--hero-progress', progress.toFixed(3));
        host.toggleAttribute('data-zoomed', zoom && progress > 0.18);
      });
    };
    // The track grows once the hero lays out for zooming; measure again when it does.
    const resize = new ResizeObserver(onScroll);
    resize.observe(host);
    window.addEventListener('scroll', onScroll, { passive: true });
    document.addEventListener('visibilitychange', sync);
    onScroll();
    return () => {
      observer.disconnect();
      resize.disconnect();
      cancelAnimationFrame(frame);
      window.removeEventListener('scroll', onScroll);
      document.removeEventListener('visibilitychange', sync);
      page.style.removeProperty('--hero-progress');
      host.removeAttribute('data-zoomed');
    };
  }, [live, zoom, track]);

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
