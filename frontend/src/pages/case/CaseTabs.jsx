import { useEffect, useRef } from 'react';

import { REVEAL_EVENT } from '../../lib/scroll';
import { CASE_TABS } from './tabs';

/**
 * The case's detail panels as tabs. Every panel stays mounted (found offers feed the risk map, a
 * picked cell loads in the scenario lab), and a section asked for by id opens its own tab.
 */
export default function CaseTabs({ tab, onSelect, badges, panels }) {
  const rootRef = useRef(null);
  const listRef = useRef(null);

  useEffect(() => {
    const root = rootRef.current;
    const reveal = (event) => {
      const panel = event.target.closest('[role="tabpanel"]');
      if (panel) onSelect(panel.dataset.tab);
    };
    root.addEventListener(REVEAL_EVENT, reveal);
    return () => root.removeEventListener(REVEAL_EVENT, reveal);
  }, [onSelect]);

  // On a phone the row scrolls sideways: keep the open tab in view without moving the page.
  useEffect(() => {
    const list = listRef.current;
    const current = list.querySelector('[aria-selected="true"]');
    if (current && list.scrollWidth > list.clientWidth) list.scrollLeft = current.offsetLeft - (list.clientWidth - current.offsetWidth) / 2;
  }, [tab]);

  /** A tab chosen by hand: any #section left in the address no longer says where the reader is. */
  const choose = (next) => {
    const { pathname, search, hash } = window.location;
    if (hash) window.history.replaceState(window.history.state, '', pathname + search);
    onSelect(next);
  };

  const onKeyDown = (event) => {
    const at = CASE_TABS.findIndex(([key]) => key === tab);
    const to = { ArrowRight: at + 1, ArrowLeft: at - 1, Home: 0, End: CASE_TABS.length - 1 }[event.key];
    if (to === undefined || event.altKey || event.ctrlKey || event.metaKey) return;
    event.preventDefault();
    const [next] = CASE_TABS[(to + CASE_TABS.length) % CASE_TABS.length];
    choose(next);
    document.getElementById(`case-tab-${next}`).focus();
  };

  return (
    <div ref={rootRef} className="case-tabs">
      <div ref={listRef} id="case-tabs" className="case-tabs__list" role="tablist" aria-label="Case details">
        {CASE_TABS.map(([key, label]) => (
          <button
            key={key}
            type="button"
            role="tab"
            id={`case-tab-${key}`}
            className="case-tabs__tab"
            aria-selected={tab === key}
            aria-controls={`case-panel-${key}`}
            tabIndex={tab === key ? 0 : -1}
            onClick={() => choose(key)}
            onKeyDown={onKeyDown}
          >
            {label}
            {badges[key] && <> <span className="case-tabs__badge">{badges[key]}</span></>}
          </button>
        ))}
      </div>
      {CASE_TABS.map(([key]) => (
        <div key={key} role="tabpanel" id={`case-panel-${key}`} data-tab={key} aria-labelledby={`case-tab-${key}`} className="case-panel" hidden={tab !== key}>
          {panels[key]}
        </div>
      ))}
    </div>
  );
}
