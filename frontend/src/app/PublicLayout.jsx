import { Link, Outlet } from 'react-router-dom';

import SegmentedControl from '../design/components/SegmentedControl';
import { useThemePreference } from '../design/hooks/useThemePreference';
import EngineStatus from './EngineStatus';
import Mark from './Mark';
import { THEME_OPTIONS } from './theme';

const SECTIONS = [
  ['#workflow', 'Workflow'],
  ['#capabilities', 'Capabilities'],
  ['#limits', 'Limits'],
];

/** Layout for the public landing page: slim frosted top bar, content, footer. */
export default function PublicLayout() {
  const [theme, setTheme] = useThemePreference();
  return (
    <div className="public">
      <a className="app-skip" href="#main">Skip to content</a>
      <header className="public-bar">
        <div className="public-bar__inner">
          <Link to="/" className="app-brand public-bar__brand">
            <Mark />
            <span className="app-brand__name">Credit Risk Workbench</span>
          </Link>
          <nav className="public-bar__nav" aria-label="Page sections">
            {SECTIONS.map(([href, label]) => <a key={href} href={href}>{label}</a>)}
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
