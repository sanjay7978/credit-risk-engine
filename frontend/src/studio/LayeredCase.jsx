import { m, useReducedMotion, useScroll, useTransform } from 'motion/react';
import { useRef } from 'react';

import SectionHeading from '../design/components/SectionHeading';
import { useMediaQuery } from './hooks';

/**
 * "One application, layer by layer": the case view's panels float apart in 3D like an exploded
 * diagram of obsidian slabs and swing toward the viewer as the section scrolls past, while a
 * spotlight travels across them. Below 900px or under reduced motion the panels simply stack.
 */
export default function LayeredCase({ description, summary, note, layers, caption }) {
  const ref = useRef(null);
  const reduced = useReducedMotion();
  const wide = useMediaQuery('(min-width: 900px)');
  const animate = wide && !reduced;
  const { scrollYProgress } = useScroll({ target: ref, offset: ['start end', 'end start'] });
  const rotateY = useTransform(scrollYProgress, [0, 0.5, 1], [-28, -10, 6]);
  const rotateX = useTransform(scrollYProgress, [0, 0.5, 1], [18, 10, 4]);
  const spread = useTransform(scrollYProgress, [0.1, 0.5, 0.9], [0, 1, 0.35]);
  const spot = useTransform(scrollYProgress, [0.1, 0.9], ['8%', '92%']);
  const depths = [
    useTransform(spread, (s) => s * 70),
    useTransform(spread, () => 0),
    useTransform(spread, (s) => s * -70),
  ];
  const shifts = [
    useTransform(spread, (s) => s * -24),
    useTransform(spread, () => 0),
    useTransform(spread, (s) => s * 24),
  ];

  return (
    <section ref={ref} className="landing-section layered" aria-labelledby="layered-title">
      <SectionHeading
        id="layered-title"
        eyebrow="One application"
        title="Score, policy and explanation, layer by layer"
        description={description}
      />
      {summary && <p className="plain-decision">{summary}</p>}
      {note && <div className="layered__notes">{note}</div>}
      <figure className="layered__figure">
        <m.div
          className={`layered__stage ${animate ? 'is-3d' : ''}`}
          style={animate ? { rotateY, rotateX, transformPerspective: 1600, '--spot-x': spot } : undefined}
        >
          {layers.map((layer, i) => (
            <m.div key={layer.key} className="layered__layer" style={animate ? { z: depths[i], y: shifts[i] } : undefined}>
              <span className="layered__tag">{layer.label}</span>
              {layer.content}
            </m.div>
          ))}
        </m.div>
        <figcaption className="landing-caption">{caption}</figcaption>
      </figure>
    </section>
  );
}
