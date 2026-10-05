import { Link, NavLink, Outlet } from 'react-router-dom';

import { API_BASE_URL } from '../api/client';
import AmbientBackdrop from '../design/components/AmbientBackdrop';
import Icon from '../design/components/Icon';
import SegmentedControl from '../design/components/SegmentedControl';
import { useThemePreference } from '../design/hooks/useThemePreference';
import EngineStatus from './EngineStatus';
import Mark from './Mark';
import { THEME_OPTIONS } from './theme';

const API_HOST = (() => {
  try {
    return new URL(API_BASE_URL).host;
  } catch {
    return API_BASE_URL;
  }
})();

const NAV_GROUPS = [
  {
    label: 'Workbench',
    items: [
      { to: '/overview', label: 'Overview', icon: 'monitor' },
      { to: '/assess', label: 'New assessment', icon: 'plus' },
      { to: '/cases', label: 'Cases', icon: 'list' },
      { to: '/review', label: 'Review queue', icon: 'review' },
    ],
  },
  {
    label: 'System',
    items: [
      { to: '/model', label: 'Model & system', icon: 'layers' },
      { to: '/monitoring', label: 'Monitoring', icon: 'gauge' },
    ],
  },
];

export default function Shell() {
  const [theme, setTheme] = useThemePreference();
  return (
    <div className="app">
      <AmbientBackdrop intensity="subtle" />
      <a className="app-skip" href="#main">Skip to content</a>
      <aside className="app-sidebar">
        <Link to="/" className="app-brand" aria-label="Credit Risk Workbench, product overview">
          <Mark />
          <span className="app-brand__text">
            <span className="app-brand__name">Credit Risk Workbench</span>
            <span className="app-brand__env">{API_HOST}</span>
          </span>
        </Link>
        <nav className="app-nav" aria-label="Primary">
          {NAV_GROUPS.map((group) => (
            <div key={group.label} className="app-nav__group">
              <div className="app-nav__label">{group.label}</div>
              {group.items.map((item) => (
                <NavLink key={item.to} to={item.to} className="app-nav__link">
                  <Icon name={item.icon} size={16} />
                  <span>{item.label}</span>
                </NavLink>
              ))}
            </div>
          ))}
        </nav>
        <div className="app-sidebar__footer">
          <Link to="/" className="app-sidebar__about">
            <Icon name="info" size={14} />
            <span>Product overview</span>
          </Link>
          <EngineStatus />
          <SegmentedControl size="sm" label="Color theme" value={theme} onChange={setTheme} options={THEME_OPTIONS} />
        </div>
      </aside>
      <main id="main" className="app-main" tabIndex={-1}>
        <Outlet />
      </main>
    </div>
  );
}
