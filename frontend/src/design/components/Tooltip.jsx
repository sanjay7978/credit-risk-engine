import { cloneElement, useId, useLayoutEffect, useRef, useState } from 'react';
import { edgeShift } from './edgeShift.js';

/**
 * Tooltip for supplementary detail. Opens on hover (after a short delay) and on keyboard
 * focus, closes on Escape / blur / mouse leave. The trigger is linked with
 * aria-describedby. Never put essential information only in a tooltip.
 */
export default function Tooltip({ content, children, placement = 'top', delay = 250, className = '', style }) {
  const id = useId();
  const [open, setOpen] = useState(false);
  const timer = useRef(null);
  const bubble = useRef(null);

  useLayoutEffect(() => {
    const node = bubble.current;
    if (!open || !node) return;
    const anchor = node.parentElement.getBoundingClientRect();
    const shift = edgeShift(anchor.left + anchor.width / 2, node.offsetWidth, document.documentElement.clientWidth);
    node.style.setProperty('--shift', `${shift}px`);
  }, [open, content]);

  const show = (withDelay) => {
    clearTimeout(timer.current);
    if (withDelay) timer.current = setTimeout(() => setOpen(true), delay);
    else setOpen(true);
  };
  const hide = () => {
    clearTimeout(timer.current);
    setOpen(false);
  };

  return (
    <span
      className={`ds-tooltip-anchor ${className}`}
      style={style}
      onMouseEnter={() => show(true)}
      onMouseLeave={hide}
      onFocus={() => show(false)}
      onBlur={hide}
      onKeyDown={(event) => {
        if (event.key === 'Escape') hide();
      }}
    >
      {cloneElement(children, { 'aria-describedby': id })}
      <span
        ref={bubble}
        role="tooltip"
        id={id}
        className={`ds-tooltip ds-tooltip--${placement} ${open ? 'is-open' : ''}`}
      >
        {content}
      </span>
    </span>
  );
}
