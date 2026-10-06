import { m, useReducedMotion, useScroll, useTransform } from 'motion/react';
import { useRef } from 'react';

import SectionHeading from '../design/components/SectionHeading';

/**
 * "Under the lights": the real case-view components on a dark slab. As the section scrolls
 * past, the slab tips up to face the viewer, a spotlight travels across it, and a soft
 * reflection sits beneath. Static under reduced motion.
 */
export default function Showcase({ children, caption }) {
  const ref = useRef(null);
  const reduced = useReducedMotion();
  const { scrollYProgress } = useScroll({ target: ref, offset: ['start end', 'end start'] });
  const rotateX = useTransform(scrollYProgress, [0, 0.42, 1], [30, 0, -6]);
  const scale = useTransform(scrollYProgress, [0, 0.42], [0.9, 1]);
  const spot = useTransform(scrollYProgress, [0.1, 0.9], ['12%', '88%']);
  return (
    <section ref={ref} className="landing-section showcase" aria-labelledby="showcase-title">
      <SectionHeading
        id="showcase-title"
        eyebrow="One application"
        title="Under the lights"
        description="The case view an analyst opens: the decision and calibrated PD, where it sits in the policy, and which inputs moved the model."
      />
      <figure className="showcase__figure">
        <div className="showcase__stage">
          <m.div className="showcase__slab" style={reduced ? undefined : { rotateX, scale, transformPerspective: 1800, '--spot-x': spot }}>
            {children}
          </m.div>
        </div>
        <figcaption className="landing-caption">{caption}</figcaption>
      </figure>
    </section>
  );
}
