import { m, useReducedMotion, useScroll, useTransform } from 'motion/react';
import { useRef } from 'react';

import { useMediaQuery } from './hooks';

/**
 * A panel that is lit as it scrolls into view: it starts in shadow, turned away and set back
 * in depth, then swings round to face the viewer as a studio light comes up on it. `flip`
 * swings it in from the other side. Narrow screens get only the rise and the light; reduced
 * motion shows it static and fully lit.
 */
export default function LitPanel({ children, flip = false }) {
  const ref = useRef(null);
  const reduced = useReducedMotion();
  const wide = useMediaQuery('(min-width: 900px)');
  const { scrollYProgress } = useScroll({ target: ref, offset: ['start end', 'center 60%'] });
  const shade = useTransform(scrollYProgress, [0, 1], [0.92, 0]);
  const rise = useTransform(scrollYProgress, [0, 1], [48, 0]);
  const rotateX = useTransform(scrollYProgress, [0, 1], [22, 0]);
  const rotateY = useTransform(scrollYProgress, [0, 1], [flip ? 18 : -18, 0]);
  const z = useTransform(scrollYProgress, [0, 1], [-200, 0]);
  const swing = wide ? { y: rise, rotateX, rotateY, z, transformPerspective: 1400 } : { y: rise };
  return (
    <m.div ref={ref} className="lit" style={reduced ? undefined : swing}>
      {children}
      {!reduced && <m.div className="lit__shade" style={{ opacity: shade }} aria-hidden="true" />}
    </m.div>
  );
}
