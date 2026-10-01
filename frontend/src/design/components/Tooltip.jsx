import { cloneElement, useId, useRef, useState } from 'react';

/**
 * Tooltip for supplementary detail. Opens on hover (after a short delay) and on keyboard
 * focus, closes on Escape / blur / mouse leave. The trigger is linked with
 * aria-describedby. Never put essential information only in a tooltip.
 */
export default function Tooltip({ content, children, placement = 'top', delay = 250, className = '', style }) {
  const id = useId();
  const [open, setOpen] = useState(false);
  const timer = useRef(null);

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
        role="tooltip"
        id={id}
        className={`ds-tooltip ds-tooltip--${placement} ${open ? 'is-open' : ''}`}
      >
        {content}
      </span>
    </span>
  );
}
