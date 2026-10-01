/** Page title block: optional breadcrumb, title, one-line description, and actions. */
export default function PageHeader({ breadcrumb, title, description, actions, meta }) {
  return (
    <header className="page-header">
      {breadcrumb && <div className="page-header__crumb">{breadcrumb}</div>}
      <div className="page-header__row">
        <div className="page-header__text">
          <h1 className="page-header__title">{title}</h1>
          {description && <p className="page-header__description">{description}</p>}
          {meta && <div className="page-header__meta">{meta}</div>}
        </div>
        {actions && <div className="page-header__actions">{actions}</div>}
      </div>
    </header>
  );
}
