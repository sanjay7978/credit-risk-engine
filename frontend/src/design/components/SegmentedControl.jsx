import { useRef } from 'react';

import Icon from './Icon';

/**
 * Single-choice segmented control implemented as a radio group with a roving tabindex:
 * Tab enters the group once; arrow keys (and Home/End) move and select.
 */
export default function SegmentedControl({ label, options, value, onChange, size = 'md', className = '' }) {
  const refs = useRef([]);
  const index = Math.max(0, options.findIndex((o) => o.value === value));

  const select = (i) => {
    const next = (i + options.length) % options.length;
    onChange(options[next].value);
    refs.current[next]?.focus();
  };

  const onKeyDown = (event) => {
    const moves = { ArrowRight: index + 1, ArrowDown: index + 1, ArrowLeft: index - 1, ArrowUp: index - 1, Home: 0, End: options.length - 1 };
    if (event.key in moves) {
      event.preventDefault();
      select(moves[event.key]);
    }
  };

  return (
    <div role="radiogroup" aria-label={label} className={`ds-segmented ds-segmented--${size} ${className}`} onKeyDown={onKeyDown}>
      {options.map((option, i) => {
        const checked = option.value === value;
        return (
          <button
            key={option.value}
            ref={(el) => { refs.current[i] = el; }}
            type="button"
            role="radio"
            aria-checked={checked}
            tabIndex={checked ? 0 : -1}
            className={`ds-segmented__option ${checked ? 'is-checked' : ''}`}
            onClick={() => onChange(option.value)}
          >
            {option.icon && <Icon name={option.icon} size={14} />}
            <span>{option.label}</span>
          </button>
        );
      })}
    </div>
  );
}
