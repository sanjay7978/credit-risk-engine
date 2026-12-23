import { Suspense, useCallback, useEffect, useRef, useState } from 'react';
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom';

import AmbientBackdrop from '../design/components/AmbientBackdrop';
import Icon from '../design/components/Icon';
import SegmentedControl from '../design/components/SegmentedControl';
import Skeleton from '../design/components/Skeleton';
import { useThemePreference } from '../design/hooks/useThemePreference';
import { useReviewPending } from '../lib/hooks';
import Mark from './Mark';
import SidebarSearch from './SidebarSearch';
import SidebarStatus from './SidebarStatus';
import { THEME_OPTIONS } from './theme';
import './nav.css';

const NAV_ITEMS = [
  { to: '/assess', label: 'Assess', icon: 'plus' },
  { to: '/cases', label: 'Cases', icon: 'list', badge: 'reviews', keywords: 'overview history' },
  { to: '/model', label: 'Model', icon: 'layers' },
  { to: '/business-impact', label: 'Business impact', icon: 'bars', keywords: 'pricing profit' },
];
// What search can open: the sidebar entries, their tabs and the header links. Keywords are not shown.
const SEARCH_PAGES = [
  ...NAV_ITEMS,
  { to: '/cases/review', label: 'Review queue', icon: 'review' },
  { to: '/model/challenger', label: 'Challenger', icon: 'scale', keywords: 'champion shadow compare' },
  { to: '/model/monitoring', label: 'Monitoring', icon: 'gauge', keywords: 'drift' },
  { to: '/guide', label: 'AI guide', icon: 'chat', keywords: 'project help' },
  { to: '/tour', label: 'Guided tour', icon: 'monitor', keywords: 'guide demo' },
];
const CLOSE_DELAY_MS = 150;

/**
 * A slim icon rail that expands over the page on hover, keyboard focus or ⌘K / Ctrl+K into
 * labels, search, the live review count and the engine status. On narrow screens it is the
 * horizontal top navigation instead.
 */
function useRail() {
  const [expanded, setExpanded] = useState(false);
  const [opened, setOpened] = useState(false); // has been expanded at least once
  const timer = useRef(null);
  const open = useCallback(() => {
    clearTimeout(timer.current);
    setExpanded(true);
    setOpened(true);
  }, []);
  const close = useCallback((delay = 0) => {
    clearTimeout(timer.current);
    timer.current = setTimeout(() => setExpanded(false), delay);
  }, []);
  useEffect(() => () => clearTimeout(timer.current), []);
  return { expanded, opened, open, close };
}

/** Shown while a workbench page's code loads (route-level code splitting). */
function PageLoading() {
  return (
    <div className="page" role="status" aria-live="polite">
      <Skeleton lines={4} height={14} />
      <span className="ds-visually-hidden">Loading page</span>
    </div>
  );
}

/**
 * When the horizontal nav (narrow screens) overflows, mark which edges still have hidden items so
 * CSS can fade them, and keep the current page's tab in view. Links stay ordinary focusable
 * anchors, so keyboard users reach every tab (focus scrolls it into view).
 */
function useNavOverflow(ref, pathname) {
  useEffect(() => {
    const nav = ref.current;
    if (!nav) return undefined;
    const update = () => {
      const max = nav.scrollWidth - nav.clientWidth;
      nav.dataset.fadeStart = String(nav.scrollLeft > 4);
      nav.dataset.fadeEnd = String(max > 4 && nav.scrollLeft < max - 4);
    };
    update();
    nav.querySelector('.active')?.scrollIntoView?.({ block: 'nearest', inline: 'nearest' });
    nav.addEventListener('scroll', update, { passive: true });
    window.addEventListener('resize', update);
    return () => {
      nav.removeEventListener('scroll', update);
      window.removeEventListener('resize', update);
    };
  }, [ref, pathname]);
}

export default function Shell() {
  const [theme, setTheme] = useThemePreference();
  const { pathname } = useLocation();
  const pending = useReviewPending(pathname);
  const rail = useRail();
  const asideRef = useRef(null);
  const searchRef = useRef(null);
  const navRef = useRef(null);
  const { open, close } = rail;
  useNavOverflow(navRef, pathname);

  // ⌘K / Ctrl+K opens the rail and focuses search, from anywhere.
  useEffect(() => {
    const onKey = (event) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault();
        open();
        searchRef.current?.focus();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open]);

  const leaveFocus = (event) => {
    if (!asideRef.current?.contains(event.relatedTarget) && !asideRef.current?.matches(':hover')) close();
  };
  const onKeyDown = (event) => {
    if (event.key === 'Escape') {
      document.activeElement?.blur?.();
      close();
    }
  };
  // After a navigation, drop focus from the rail; it stays open only while the pointer is over it.
  const doneNavigating = () => {
    document.activeElement?.blur?.();
    if (!asideRef.current?.matches(':hover')) close();
  };

  return (
    <div className="app">
      <AmbientBackdrop intensity="subtle" />
      <a className="app-skip" href="#main">Skip to content</a>
      <aside
        ref={asideRef}
        className="app-sidebar"
        onPointerEnter={(event) => { if (event.pointerType !== 'touch') open(); }}
        onPointerLeave={(event) => { if (event.pointerType !== 'touch' && !asideRef.current?.contains(document.activeElement)) close(CLOSE_DELAY_MS); }}
        onFocus={open}
        onBlur={leaveFocus}
        onKeyDown={onKeyDown}
      >
        <div className={`app-rail ${rail.expanded ? 'is-expanded' : ''}`} data-testid="app-rail">
          <Link to="/" className="app-brand" aria-label="Credit Risk Workbench, product overview" onClick={doneNavigating}>
            <Mark />
            <span className="app-brand__name app-rail__text">Credit Risk Workbench</span>
          </Link>

          <SidebarSearch ref={searchRef} pages={SEARCH_PAGES} onDone={doneNavigating} />

          <nav ref={navRef} className="app-nav" aria-label="Primary">
            <div className="app-nav__group">
              {NAV_ITEMS.map((item) => {
                const count = item.badge === 'reviews' && pending > 0 ? pending : null;
                return (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    className="app-nav__link"
                    title={rail.expanded ? undefined : item.label}
                    aria-label={count ? `${item.label}, ${count} waiting for review` : undefined}
                    onClick={doneNavigating}
                  >
                    <span className="app-nav__icon">
                      <Icon name={item.icon} size={18} />
                      {count && <span className="app-nav__dot" aria-hidden="true" />}
                    </span>
                    <span className="app-nav__text app-rail__text">{item.label}</span>
                    {count && <span className="app-nav__count app-rail__text" aria-hidden="true">{count > 99 ? '99+' : count}</span>}
                  </NavLink>
                );
              })}
            </div>
          </nav>

          <div className="app-sidebar__footer">
            <SidebarStatus load={rail.opened} />
            <div className="app-rail__extras">
              <SegmentedControl size="sm" label="Color theme" value={theme} onChange={setTheme} options={THEME_OPTIONS} />
            </div>
          </div>
        </div>
      </aside>
      <main id="main" className="app-main" tabIndex={-1}>
        <nav className="app-help" aria-label="Help">
          <NavLink to="/tour" className="app-help__link">Tour</NavLink>
          <NavLink to="/guide" className="app-help__link">AI guide</NavLink>
        </nav>
        <Suspense fallback={<PageLoading />}>
          <Outlet />
        </Suspense>
      </main>
    </div>
  );
}
