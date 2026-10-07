import { m, useMotionValueEvent, useScroll, useTransform } from 'motion/react';
import { useLayoutEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';

import Icon from '../design/components/Icon';
import SectionHeading from '../design/components/SectionHeading';

/**
 * The assessment workflow as a light rail: the section pins and the eight steps glide past
 * horizontally as dark glass tiles while a beam of light runs along the rail beneath them.
 * The tiles sit in depth like a cover flow: the active step faces the viewer, its neighbours
 * turn away and sink back, all driven by one scroll-linked CSS variable.
 * Vertical scroll distance equals the horizontal travel, so it moves 1:1 with the wheel.
 * Every step stays in the DOM as a list item. Used on wide screens without reduced motion.
 */
export default function LightRail({ steps }) {
  const section = useRef(null);
  const viewport = useRef(null);
  const track = useRef(null);
  const [distance, setDistance] = useState(0);
  const [active, setActive] = useState(0);

  useLayoutEffect(() => {
    const measure = () => setDistance(Math.max(0, track.current.scrollWidth - viewport.current.clientWidth));
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(viewport.current);
    observer.observe(track.current);
    return () => observer.disconnect();
  }, []);

  const { scrollYProgress } = useScroll({ target: section, offset: ['start start', 'end end'] });
  const x = useTransform(scrollYProgress, (v) => -v * distance);
  const spark = useTransform(scrollYProgress, (v) => `${v * 100}%`);
  // Fractional position of the active step; each tile turns by its distance from it.
  const position = useTransform(scrollYProgress, (v) => v * (steps.length - 1));
  useMotionValueEvent(scrollYProgress, 'change', (v) => setActive(Math.min(steps.length - 1, Math.round(v * (steps.length - 1)))));

  return (
    <section ref={section} id="workflow" className="landing-section rail" aria-labelledby="workflow-title" style={{ height: `calc(100vh + ${distance}px)` }}>
      <div className="rail__sticky">
        <SectionHeading id="workflow-title" eyebrow="Workflow" title="From application to audit record" description="Every assessment runs the same pipeline, in this order. Keep scrolling to travel along it." />
        <div className="rail__stage">
          <div className="rail__viewport" ref={viewport}>
            <m.ol ref={track} className="rail__track" style={{ x, '--p': position }} aria-label="Assessment workflow steps">
              {steps.map(([title, icon, text, to, where], i) => (
                <li key={title} className={`rail__tile ds-slab ${i === active ? 'is-active' : ''} ${i < active ? 'is-done' : ''}`} style={{ '--i': i }}>
                  <div className="rail__head">
                    <span className="rail__icon" aria-hidden="true"><Icon name={icon} size={20} /></span>
                    <span className="rail__index" aria-hidden="true">{String(i + 1).padStart(2, '0')}</span>
                  </div>
                  <h3 className="rail__title">{title}</h3>
                  <p className="rail__text">{text}</p>
                  <Link to={to} className="workflow__link" tabIndex={i === active ? 0 : -1}>
                    <span>{where}</span>
                    <Icon name="arrowRight" size={14} />
                  </Link>
                </li>
              ))}
            </m.ol>
          </div>
          <div className="rail__line" aria-hidden="true">
            <m.span className="rail__beam" style={{ scaleX: scrollYProgress }} />
            <m.span className="rail__spark" style={{ left: spark }} />
          </div>
        </div>
      </div>
    </section>
  );
}
