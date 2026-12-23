import { useEffect, useState } from 'react';
import { Link, Outlet, useLocation } from 'react-router-dom';

import AmbientBackdrop from '../design/components/AmbientBackdrop';
import Mark from './Mark';
import { GITHUB_URL } from './links';
import './nav.css';
import { onSectionLinkClick, scrollToTop } from '../lib/scroll';

const SECTIONS = [
  ['#workflow', 'Workflow'],
  ['#capabilities', 'Capabilities'],
  ['#limits', 'Limits'],
];

/**
 * Layout for the public landing page: a floating glass bar, content, footer. The landing page
 * is a dark studio stage in every theme, so it has no theme switch; the workbench keeps one.
 * The bar carries no engine status (the workbench shows it), so a failed health check never
 * puts a red chip on the landing page.
 */
export default function PublicLayout() {
  const { pathname } = useLocation();
  // The bar firms up (more opaque, a deeper shadow) once content scrolls beneath it.
  const [scrolled, setScrolled] = useState(false);
  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 8);
    onScroll();
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, []);
  // Already on the landing page: the logo scrolls back to the top instead of a no-op navigation.
  const onBrandClick = (event) => {
    if (pathname !== '/' || event.metaKey || event.ctrlKey || event.shiftKey || event.button !== 0) return;
    event.preventDefault();
    scrollToTop();
  };
  // A section link opens its closed disclosure first, so the page is tall enough to scroll to it.
  const onSectionClick = (event) => {
    const target = document.getElementById(event.currentTarget.getAttribute('href').slice(1));
    if (target instanceof HTMLDetailsElement) target.open = true;
    onSectionLinkClick(event);
  };
  return (
    <div className="public">
      <AmbientBackdrop intensity="full" />
      <a className="app-skip" href="#main">Skip to content</a>
      <header className={`public-bar ${scrolled ? 'is-scrolled' : ''}`}>
        <div className="public-bar__inner">
          <Link to="/" className="app-brand public-bar__brand" onClick={onBrandClick} aria-label="Credit Risk Workbench, back to top">
            <Mark />
            <span className="app-brand__name">Credit Risk Workbench</span>
          </Link>
          <nav className="public-bar__nav" aria-label="Page sections">
            {SECTIONS.map(([href, label]) => <a key={href} href={href} onClick={onSectionClick}>{label}</a>)}
          </nav>
          <div className="public-bar__actions">
            <Link to="/tour" className="public-bar__help">Tour</Link>
            <Link to="/guide" className="public-bar__help">AI guide</Link>
            <a href={GITHUB_URL} target="_blank" rel="noreferrer">GitHub</a>
            <Link to="/assess" className="ds-button ds-button--primary ds-button--sm public-bar__cta">
              <span className="ds-button__content">Open workbench</span>
            </Link>
          </div>
        </div>
      </header>
      <main id="main" className="public-main" tabIndex={-1}>
        <Outlet />
      </main>
      <footer className="public-footer">
        <div className="public-footer__inner">
          <span className="public-footer__brand"><Mark size={16} /> Credit Risk Workbench</span>
          <span className="muted">Portfolio project on the public Home Credit dataset. Decision thresholds are illustrative, not an approved credit policy.</span>
          <nav className="public-footer__nav" aria-label="Footer">
            <Link to="/assess">Assess</Link>
            <Link to="/cases">Cases</Link>
            <Link to="/model">Model</Link>
            <Link to="/tour">Tour</Link>
            <Link to="/guide">AI guide</Link>
            <a href={GITHUB_URL} target="_blank" rel="noreferrer">GitHub</a>
          </nav>
        </div>
      </footer>
    </div>
  );
}
