import { Suspense, lazy, useEffect, useRef, useState } from 'react';

import { usePrefersReducedMotion } from '../design/hooks/usePrefersReducedMotion';
import SculpturePoster from './SculpturePoster';
import { useMediaQuery } from './hooks';
import { supportsWebGL, useSculpture } from './sculpture';

const CrystalSculpture = lazy(() => import('./CrystalSculpture'));

const prefersReduced = () => typeof window !== 'undefined' && !!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
const clamp01 = (v) => Math.min(1, Math.max(0, v));
// 0 to 1 across [from, to] with zero speed at both ends, so fades ease in and out.
const smoothstep = (from, to, v) => {
  const t = clamp01((v - from) / (to - from));
  return t * t * (3 - 2 * t);
};
// Eased stages of the zoom, written as CSS variables: [name, from, to] in hero progress.
const STAGES = [['--hero-copy', 0, 0.28], ['--hero-fade', 0.82, 1], ['--hero-emerge', 0.78, 0.98]];
// How quickly the smoothed progress catches up with the scroll position (seconds).
const GLIDE = 0.16;

/**
 * The hero's stage: the realistic WebGL sculpture when the browser can draw it and motion is
 * welcome, otherwise a still of the same scene. The scene renders only while the hero is on
 * screen and the tab is visible.
 *
 * On wide screens with the live scene the hero zooms: `track` (the hero section) becomes a tall
 * scroll track whose stage pins, and progress through it (0 to 1) drives the camera into the
 * sculpture. `onZoomChange` tells the hero when to lay out as a track. Elsewhere progress is how
 * far the stage has scrolled off screen. Progress reaches the scene by ref (no re-renders) and
 * the page as CSS variables on the track's parent (so the hero and the section after it can both
 * follow it); once the copy has faded, `data-zoomed` on the track marks it as gone.
 *
 * Progress glides toward the scroll position instead of jumping with it, so wheel notches become
 * one smooth motion for the camera and every fade alike. The fades get eased stages
 * (--hero-copy, --hero-fade, --hero-emerge) rather than linear ramps.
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
    if (!el || !live) return undefined;
    const host = track?.current ?? el;
    const page = host.parentElement ?? host;
    let onScreen = true;
    const sync = () => setActive(onScreen && !document.hidden);
    const observer = new IntersectionObserver(([entry]) => { onScreen = entry.isIntersecting; sync(); });
    observer.observe(el);

    const measure = () => {
      const rect = (zoom ? host : el).getBoundingClientRect();
      const range = zoom ? rect.height - window.innerHeight : rect.height;
      return clamp01(-rect.top / Math.max(1, range));
    };
    const write = (progress) => {
      scroll.current = progress;
      page.style.setProperty('--hero-progress', progress.toFixed(4));
      if (zoom) for (const [name, from, to] of STAGES) page.style.setProperty(name, smoothstep(from, to, progress).toFixed(4));
      host.toggleAttribute('data-zoomed', zoom && progress > STAGES[0][2]);
    };
    let frame = 0;
    let last = 0;
    let smooth = null;
    const tick = (now) => {
      frame = 0;
      const target = measure();
      const dt = last ? Math.min(0.1, (now - last) / 1000) : 1 / 60;
      smooth = smooth === null ? target : smooth + (target - smooth) * (1 - Math.exp(-dt / GLIDE));
      if (Math.abs(target - smooth) < 0.0004) smooth = target;
      write(smooth);
      if (smooth !== target) {
        last = now;
        frame = requestAnimationFrame(tick);
      } else {
        last = 0;
      }
    };
    const onScroll = () => {
      if (!frame) frame = requestAnimationFrame(tick);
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
      for (const name of ['--hero-progress', ...STAGES.map(([n]) => n)]) page.style.removeProperty(name);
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
