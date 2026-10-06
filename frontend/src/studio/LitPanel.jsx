import { m, useReducedMotion, useScroll, useTransform } from 'motion/react';
import { useRef } from 'react';

/**
 * A panel that is lit as it scrolls into view: it starts in shadow and a studio light comes
 * up on it, with a slight rise. Static (fully lit) under reduced motion.
 */
export default function LitPanel({ children }) {
  const ref = useRef(null);
  const reduced = useReducedMotion();
  const { scrollYProgress } = useScroll({ target: ref, offset: ['start end', 'center 60%'] });
  const shade = useTransform(scrollYProgress, [0, 1], [0.92, 0]);
  const rise = useTransform(scrollYProgress, [0, 1], [48, 0]);
  return (
    <m.div ref={ref} className="lit" style={reduced ? undefined : { y: rise }}>
      {children}
      {!reduced && <m.div className="lit__shade" style={{ opacity: shade }} aria-hidden="true" />}
    </m.div>
  );
}
