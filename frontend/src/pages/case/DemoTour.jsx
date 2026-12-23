import { useEffect, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { Link, useNavigate } from 'react-router-dom';

import Button from '../../design/components/Button';
import { scrollToId } from '../../lib/scroll';
import { availableSteps } from '../../lib/tour';

const PAD = 10; // spotlight padding around the section, in px
const TYPING = 'input, textarea, select, [contenteditable="true"], [role="slider"], [role="tab"]';

/**
 * Keeps two fixed boxes (the spotlight and an optional inner ring) on their elements. It reads
 * the elements' rects every frame, so the boxes stay right during smooth scrolling and resizes;
 * CSS transitions on the boxes make them glide between steps.
 */
function useSpotlight(step, spotRef, subRef) {
  useEffect(() => {
    const spot = spotRef.current;
    const sub = subRef.current;
    if (!spot) return undefined;
    let frame;
    let first = true;
    const place = (box, el, pad) => {
      if (!box) return;
      if (!el) {
        box.style.opacity = '0';
        return;
      }
      const r = el.getBoundingClientRect();
      box.style.opacity = '1';
      box.style.transform = `translate(${Math.round(r.left - pad)}px, ${Math.round(r.top - pad)}px)`;
      box.style.width = `${Math.round(r.width + 2 * pad)}px`;
      box.style.height = `${Math.round(r.height + 2 * pad)}px`;
    };
    const tick = () => {
      const found = step?.id ? document.getElementById(step.id) : null;
      // A section in a closed tab has no box to outline: hide the spotlight until it is shown.
      const target = found && !found.closest('[hidden]') ? found : null;
      const inner = target && step.sub ? target.querySelector(step.sub) : null;
      place(spot, target, PAD);
      place(sub, inner, 4);
      if (first && target) {
        first = false;
        // Transitions switch on after the first placement, so the box doesn't fly in from the corner.
        requestAnimationFrame(() => {
          spot.classList.add('is-ready');
          sub?.classList.add('is-ready');
        });
      }
      frame = requestAnimationFrame(tick);
    };
    tick(); // place immediately, then keep following
    return () => cancelAnimationFrame(frame);
  }, [step, spotRef, subRef]);
}

/**
 * The guided tour's floating card and spotlight. The page behind is dimmed except for the
 * current section, but nothing is blocked: the spotlight ignores the pointer, so the section
 * stays usable. Arrow keys and the dots move between steps; Esc or "Skip tour" closes it.
 */
export default function DemoTour({ sections, onClose, onDemo }) {
  const navigate = useNavigate();
  const steps = useMemo(() => availableSteps(sections), [sections]);
  // The page hands over a new callback whenever its data changes. Read through a ref, so data
  // loading in behind the tour doesn't re-run the step effect: that would re-run a demo and pull
  // focus back to Next from a field the person is using.
  const onDemoRef = useRef(onDemo);
  useEffect(() => {
    onDemoRef.current = onDemo;
  });
  const [index, setIndex] = useState(0);
  const nextRef = useRef(null);
  const spotRef = useRef(null);
  const subRef = useRef(null);
  const step = steps[index];
  const last = index === steps.length - 1;
  const go = (to) => setIndex(Math.max(0, Math.min(steps.length - 1, to)));


  // Mark and scroll to the current step's section; run its live demo.
  useEffect(() => {
    const target = step?.id ? document.getElementById(step.id) : null;
    if (!target) return undefined;
    target.setAttribute('data-tour-active', '');
    scrollToId(step.id, { updateHash: false, focus: false }); // focus goes to Next
    nextRef.current?.focus({ preventScroll: true });
    if (step.demo) onDemoRef.current?.(step.demo);
    return () => target.removeAttribute('data-tour-active');
  }, [step]);

  // After the scroll above, so the first placement is already right.
  useSpotlight(step, spotRef, subRef);

  useEffect(() => {
    const onKey = (event) => {
      if (event.key === 'Escape') {
        onClose();
      } else if ((event.key === 'ArrowRight' || event.key === 'ArrowLeft') && !event.altKey && !event.metaKey && !event.ctrlKey && !event.target?.closest?.(TYPING)) {
        event.preventDefault();
        setIndex((i) => Math.max(0, Math.min(steps.length - 1, i + (event.key === 'ArrowRight' ? 1 : -1))));
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose, steps.length]);

  if (!step) return null;
  // Rendered into <body> so no page ancestor can change what "fixed" is relative to.
  return createPortal(
    <>
      <div ref={spotRef} className="tour-spot" aria-hidden="true" />
      <div ref={subRef} className="tour-sub" aria-hidden="true" />
      <section className="tour" role="region" aria-label="Guided tour">
        <div className="tour__progress" aria-hidden="true"><span style={{ width: `${((index + 1) / steps.length) * 100}%` }} /></div>
        <div className="tour__body">
          <p className="tour__count" aria-live="polite">Step {index + 1} of {steps.length}</p>
          <h2 className="tour__title">{step.title}</h2>
          <p className="tour__text">{step.text}</p>
        </div>
        <ol className="tour__dots" aria-label="Tour steps">
          {steps.map((s, i) => (
            <li key={s.title}>
              <button
                type="button"
                className={`tour__dot ${i === index ? 'is-current' : ''} ${i < index ? 'is-done' : ''}`}
                aria-label={`Step ${i + 1}: ${s.title}`}
                aria-current={i === index ? 'step' : undefined}
                onClick={() => go(i)}
              />
            </li>
          ))}
        </ol>
        <div className="tour__actions">
          {last ? (
            <>
              <Link ref={nextRef} to="/guide" className="ds-button ds-button--primary ds-button--sm" onClick={onClose}>
                <span className="ds-button__content">Open the AI guide</span>
              </Link>
              <Link to="/assess" className="ds-button ds-button--secondary ds-button--sm" onClick={onClose}>
                <span className="ds-button__content">Run an assessment</span>
              </Link>
            </>
          ) : (
            <Button ref={nextRef} size="sm" variant="primary" onClick={() => go(index + 1)}>Next</Button>
          )}
          <Button size="sm" variant="ghost" disabled={index === 0} onClick={() => go(index - 1)}>Back</Button>
          {step.ask && (
            <Button size="sm" variant="ghost" icon="chat" onClick={() => navigate(`/guide?ask=${encodeURIComponent(step.ask)}`)}>
              Ask the guide about this
            </Button>
          )}
          <Button size="sm" variant="ghost" onClick={onClose}>{last ? 'Close' : 'Skip tour'}</Button>
        </div>
        <p className="tour__hint" aria-hidden="true">← → to move · Esc to close</p>
      </section>
    </>,
    document.body,
  );
}
