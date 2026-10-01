import { Link, Outlet, useLocation } from 'react-router-dom';

import AmbientBackdrop from '../design/components/AmbientBackdrop';
import SegmentedControl from '../design/components/SegmentedControl';
import { useThemePreference } from '../design/hooks/useThemePreference';
import EngineStatus from './EngineStatus';
import Mark from './Mark';
import { THEME_OPTIONS } from './theme';
import { onSectionLinkClick, scrollToTop } from '../lib/scroll';

const SECTIONS = [
  ['#workflow', 'Workflow'],
  ['#capabilities', 'Capabilities'],
  ['#limits', 'Limits'],
];

/** Layout for the public landing page: slim frosted top bar, content, footer. */
export default function PublicLayout() {
  const [theme, setTheme] = useThemePreference();
  const { pathname } = useLocation();
  // Already on the landing page: the logo scrolls back to the top instead of a no-op navigation.
  const onBrandClick = (event) => {
    if (pathname !== '/' || event.metaKey || event.ctrlKey || event.shiftKey || event.button !== 0) return;
    event.preventDefault();
    scrollToTop();
  };
  return (
    <div className="public">
      <AmbientBackdrop intensity="full" />
      <a className="app-skip" href="#main">Skip to content</a>
      <header className="public-bar">
        <div className="public-bar__inner">
          <Link to="/" className="app-brand public-bar__brand" onClick={onBrandClick} aria-label="Credit Risk Workbench, back to top">
            <Mark />
            <span className="app-brand__name">Credit Risk Workbench</span>
          </Link>
          <nav className="public-bar__nav" aria-label="Page sections">
            {SECTIONS.map(([href, label]) => <a key={href} href={href} onClick={onSectionLinkClick}>{label}</a>)}
          </nav>
          <div className="public-bar__actions">
            <EngineStatus />
            <SegmentedControl size="sm" label="Color theme" value={theme} onChange={setTheme} options={THEME_OPTIONS} />
            <Link to="/overview" className="ds-button ds-button--primary ds-button--sm public-bar__cta">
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
            <Link to="/overview">Workbench</Link>
            <Link to="/assess">New assessment</Link>
            <Link to="/model">Model & system</Link>
          </nav>
        </div>
      </footer>
    </div>
  );
}
