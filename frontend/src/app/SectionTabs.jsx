import { NavLink, Outlet } from 'react-router-dom';

/** Layout route: a row of tab links above the pages of one section. The first tab is its index. */
export default function SectionTabs({ label, tabs }) {
  return (
    <>
      <nav className="section-tabs" aria-label={label}>
        <div className="section-tabs__list">
          {tabs.map(([to, text], index) => (
            <NavLink key={to} to={to} end={index === 0} className="section-tabs__link">{text}</NavLink>
          ))}
        </div>
      </nav>
      <Outlet />
    </>
  );
}
