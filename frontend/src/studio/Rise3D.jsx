import { m, useReducedMotion, useScroll, useTransform } from 'motion/react';
import { useRef } from 'react';

import { useMediaQuery } from './hooks';

/**
 * Rises out of depth as it scrolls into view: tipped back by `tilt` degrees and set behind the
 * page, it swings up to face the viewer. `index` staggers siblings. Narrow screens get a plain
 * rise (no rotation, nothing to overflow sideways); reduced motion renders it in place.
 */
export default function Rise3D({ as = 'div', index = 0, tilt = 28, className = '', style, children, ...rest }) {
  const ref = useRef(null);
  const reduced = useReducedMotion();
  const wide = useMediaQuery('(min-width: 900px)');
  const { scrollYProgress } = useScroll({ target: ref, offset: ['start end', 'start 55%'] });
  const start = Math.min(0.3, index * 0.08);
  const t = useTransform(scrollYProgress, [start, start + 0.7], [0, 1]);
  const rotateX = useTransform(t, [0, 1], [tilt, 0]);
  const z = useTransform(t, [0, 1], [-160, 0]);
  const y = useTransform(t, [0, 1], [60, 0]);
  const opacity = useTransform(t, [0, 0.6, 1], [0, 0.85, 1]);

  if (reduced) {
    const Static = as;
    return <Static ref={ref} className={className} style={style} {...rest}>{children}</Static>;
  }
  const Moving = m[as];
  const motion = wide ? { rotateX, z, y, opacity, transformPerspective: 1200 } : { y, opacity };
  return <Moving ref={ref} className={className} style={{ ...style, ...motion }} {...rest}>{children}</Moving>;
}
