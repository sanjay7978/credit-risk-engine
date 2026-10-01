import { useEffect, useRef, useState } from 'react';

import Icon from './Icon';

/** Copies `value` to the clipboard with an inline, announced confirmation. */
export default function CopyButton({ value, label = 'Copy' }) {
  const [state, setState] = useState('idle');
  const timer = useRef(null);

  useEffect(() => () => clearTimeout(timer.current), []);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(value);
      setState('copied');
    } catch {
      setState('failed');
    }
    clearTimeout(timer.current);
    timer.current = setTimeout(() => setState('idle'), 1600);
  };

  return (
    <button type="button" className={`ds-copy ${state === 'copied' ? 'is-copied' : ''}`} onClick={copy} aria-label={`${label}: ${value}`}>
      <Icon name={state === 'copied' ? 'check' : 'copy'} size={14} />
      <span className="ds-visually-hidden" role="status">
        {state === 'copied' ? 'Copied' : state === 'failed' ? 'Copy failed' : ''}
      </span>
    </button>
  );
}
