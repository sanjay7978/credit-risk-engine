import { forwardRef, useEffect, useId, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';

import { getHistory } from '../api/client';
import DecisionPill from '../design/components/DecisionPill';
import Icon from '../design/components/Icon';
import { formatDateTimeCompact, shortId } from '../lib/time';

const CASE_ID = /^[0-9a-f-]{4,36}$/i;
const IS_MAC = typeof navigator !== 'undefined' && /mac/i.test(navigator.platform || navigator.userAgent || '');
const SEARCH_SHORTCUT = IS_MAC ? '⌘K' : 'Ctrl K';

/** Pages whose name contains the query, or with a name word or keyword starting with it. */
function matchPages(pages, query) {
  const q = query.trim().toLowerCase();
  if (!q) return [];
  return pages
    .filter((page) => page.label.toLowerCase().includes(q) || `${page.label} ${page.keywords ?? ''}`.toLowerCase().split(/\s+/).some((w) => w.startsWith(q)))
    .slice(0, 5)
    .map((page) => ({ kind: 'page', key: page.to, to: page.to, label: page.label, icon: page.icon }));
}

/** Cases whose ID starts with the query, from GET /history?q= (debounced). */
function useCaseMatches(query) {
  const q = query.trim();
  const idLike = CASE_ID.test(q);
  const [state, setState] = useState({ q: '', items: [] });
  useEffect(() => {
    if (!idLike) return undefined;
    const controller = new AbortController();
    const timer = setTimeout(() => {
      getHistory({ q, limit: 5 }, { signal: controller.signal })
        .then((data) => setState({ q, items: data.items ?? [] }))
        .catch((error) => {
          if (error?.name !== 'AbortError') setState({ q, items: [] });
        });
    }, 200);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [q, idLike]);
  if (!idLike) return { loading: false, items: [] };
  return state.q === q ? { loading: false, items: state.items } : { loading: true, items: [] };
}

/**
 * Sidebar search over case IDs and page names. Arrow keys move through the results, Enter
 * opens the highlighted (or first) one, Escape clears the box.
 */
const SidebarSearch = forwardRef(function SidebarSearch({ pages, onDone }, inputRef) {
  const navigate = useNavigate();
  const listId = useId();
  const inputId = useId();
  const [query, setQuery] = useState('');
  const [active, setActive] = useState(0);
  const cases = useCaseMatches(query);

  const results = useMemo(() => [
    ...cases.items.map((item) => ({ kind: 'case', key: item.assessment_id, to: `/cases/${item.assessment_id}`, item })),
    ...matchPages(pages, query),
  ], [cases.items, pages, query]);
  const open = query.trim().length > 0;
  const current = Math.min(active, Math.max(results.length - 1, 0));

  const go = (result) => {
    if (!result) return;
    navigate(result.to);
    setQuery('');
    setActive(0);
    onDone?.();
  };

  const onKeyDown = (event) => {
    if (event.key === 'ArrowDown') {
      event.preventDefault();
      setActive((i) => Math.min(i + 1, results.length - 1));
    } else if (event.key === 'ArrowUp') {
      event.preventDefault();
      setActive((i) => Math.max(i - 1, 0));
    } else if (event.key === 'Enter') {
      event.preventDefault();
      go(results[current]);
    } else if (event.key === 'Escape') {
      if (query) {
        event.stopPropagation();
        setQuery('');
      }
    }
  };

  return (
    <div className="rail-search">
      <div className="rail-search__box">
        <label htmlFor={inputId} className="rail-search__icon" title="Search">
          <Icon name="search" size={18} />
        </label>
        <input
          id={inputId}
          ref={inputRef}
          className="rail-search__input"
          type="search"
          role="combobox"
          aria-label="Search cases and pages"
          aria-expanded={open}
          aria-controls={listId}
          aria-autocomplete="list"
          aria-activedescendant={open && results.length ? `${listId}-${current}` : undefined}
          placeholder="Search cases or pages"
          value={query}
          onChange={(event) => { setQuery(event.target.value); setActive(0); }}
          onKeyDown={onKeyDown}
          autoComplete="off"
          spellCheck={false}
        />
        <kbd className="rail-search__kbd" aria-hidden="true">{SEARCH_SHORTCUT}</kbd>
      </div>
      {open && (
        <ul id={listId} className="rail-search__results" role="listbox" aria-label="Search results">
          {results.map((result, index) => (
            <li
              key={result.key}
              id={`${listId}-${index}`}
              role="option"
              aria-selected={index === current}
              className={`rail-search__result ${index === current ? 'is-active' : ''}`}
              onMouseEnter={() => setActive(index)}
              onMouseDown={(event) => { event.preventDefault(); go(result); }}
            >
              {result.kind === 'case' ? (
                <>
                  <span className="rail-search__case">
                    <code className="mono">{shortId(result.item.assessment_id)}</code>
                    <span className="rail-search__meta">{formatDateTimeCompact(result.item.created_at)}</span>
                  </span>
                  <DecisionPill decision={result.item.decision} size="sm" />
                </>
              ) : (
                <>
                  <Icon name={result.icon} size={14} />
                  <span className="rail-search__page">{result.label}</span>
                </>
              )}
            </li>
          ))}
          {cases.loading && <li className="rail-search__note" role="presentation">Searching cases…</li>}
          {!cases.loading && results.length === 0 && (
            <li className="rail-search__note" role="presentation">No case or page matches &ldquo;{query.trim()}&rdquo;</li>
          )}
        </ul>
      )}
    </div>
  );
});

export default SidebarSearch;
