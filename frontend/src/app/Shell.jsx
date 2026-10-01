import { NavLink, Outlet } from 'react-router-dom';

import Icon from '../design/components/Icon';
import SegmentedControl from '../design/components/SegmentedControl';
import { useThemePreference } from '../design/hooks/useThemePreference';
import { API_BASE_URL } from '../api/client';
import EngineStatus from './EngineStatus';

const API_HOST = (() => {
  try {
    return new URL(API_BASE_URL).host;
  } catch {
    return API_BASE_URL;
  }
})();

const NAV = [
  { to: '/assess', label: 'New assessment', icon: 'plus' },
  { to: '/cases', label: 'Cases', icon: 'list' },
  { to: '/model', label: 'Model & system', icon: 'layers' },
];

const THEME_OPTIONS = [
  { value: 'system', label: 'Auto', icon: 'monitor' },
  { value: 'light', label: 'Light', icon: 'sun' },
  { value: 'dark', label: 'Dark', icon: 'moon' },
];

function Mark() {
  // Three bars of rising height: the approve / review / reject bands the product decides between.
  return (
    <svg className="app-mark" width="22" height="22" viewBox="0 0 22 22" aria-hidden="true">
      <rect x="2" y="12" width="4.5" height="8" rx="1" />
      <rect x="8.75" y="7" width="4.5" height="13" rx="1" />
      <rect x="15.5" y="2" width="4.5" height="18" rx="1" />
    </svg>
  );
}

export default function Shell() {
  const [theme, setTheme] = useThemePreference();
  return (
    <div className="app">
      <a className="app-skip" href="#main">Skip to content</a>
      <aside className="app-sidebar">
        <div className="app-brand">
          <Mark />
          <div className="app-brand__text">
            <span className="app-brand__name">Credit Risk Workbench</span>
            <span className="app-brand__env">{API_HOST}</span>
          </div>
        </div>
        <nav className="app-nav" aria-label="Primary">
          {NAV.map((item) => (
            <NavLink key={item.to} to={item.to} className="app-nav__link">
              <Icon name={item.icon} size={16} />
              <span>{item.label}</span>
            </NavLink>
          ))}
        </nav>
        <div className="app-sidebar__footer">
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
