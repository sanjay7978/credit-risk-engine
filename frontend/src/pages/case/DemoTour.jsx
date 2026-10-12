import { useEffect, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { Link } from 'react-router-dom';

import Button from '../../design/components/Button';
import { scrollToId } from '../../lib/scroll';
import { availableSteps } from '../../lib/tour';

/**
 * The guided tour's floating card. It never dims or blocks the page: each step scrolls its
 * section into view and rings it, and visitors can keep using the page while it is open.
 * Esc or "Skip tour" closes it.
 */
export default function DemoTour({ sections, onClose }) {
  const steps = useMemo(() => availableSteps(sections), [sections]);
  const [index, setIndex] = useState(0);
  const nextRef = useRef(null);
  const step = steps[index];
  const last = index === steps.length - 1;

  // Ring and scroll to the current step's section.
  useEffect(() => {
    const target = step?.id ? document.getElementById(step.id) : null;
    if (!target) return undefined;
    target.setAttribute('data-tour-active', '');
    scrollToId(step.id, { updateHash: false });
    nextRef.current?.focus({ preventScroll: true });
    return () => target.removeAttribute('data-tour-active');
  }, [step]);

  useEffect(() => {
    const onKey = (event) => {
      if (event.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  if (!step) return null;
  // Rendered into <body> so no page ancestor can change what "fixed" is relative to.
  return createPortal(
    <section className="tour" role="region" aria-label="Guided tour">
      <div className="tour__body">
        <p className="tour__count" aria-live="polite">Step {index + 1} of {steps.length}</p>
        <h2 className="tour__title">{step.title}</h2>
        <p className="tour__text">{step.text}</p>
      </div>
      <div className="tour__actions">
        {last ? (
          <>
            <Link ref={nextRef} to="/guide" className="ds-button ds-button--primary ds-button--sm" onClick={onClose}>
              <span className="ds-button__content">Open the Project guide</span>
            </Link>
            <Link to="/assess" className="ds-button ds-button--secondary ds-button--sm" onClick={onClose}>
              <span className="ds-button__content">Run an assessment</span>
            </Link>
          </>
        ) : (
          <Button ref={nextRef} size="sm" variant="primary" onClick={() => setIndex((i) => i + 1)}>Next</Button>
        )}
        <Button size="sm" variant="ghost" disabled={index === 0} onClick={() => setIndex((i) => i - 1)}>Back</Button>
        <Button size="sm" variant="ghost" onClick={onClose}>{last ? 'Close' : 'Skip tour'}</Button>
      </div>
    </section>,
    document.body,
  );
}
