/**
 * Card with a consistent anatomy: optional eyebrow/title/subtitle header with actions,
 * body, and optional footer. Use `as="section"` with a title for landmark semantics.
 */
export default function Card({
  as: Tag = 'div',
  eyebrow,
  title,
  subtitle,
  actions,
  footer,
  padded = true,
  className = '',
  children,
  ...rest
}) {
  const hasHeader = eyebrow || title || subtitle || actions;
  return (
    <Tag className={`ds-card ${className}`} {...rest}>
      {hasHeader && (
        <header className="ds-card__header">
          <div className="ds-card__heading">
            {eyebrow && <div className="ds-eyebrow">{eyebrow}</div>}
            {title && <h3 className="ds-card__title">{title}</h3>}
            {subtitle && <p className="ds-card__subtitle">{subtitle}</p>}
          </div>
          {actions && <div className="ds-card__actions">{actions}</div>}
        </header>
      )}
      <div className={padded ? 'ds-card__body' : undefined}>{children}</div>
      {footer && <footer className="ds-card__footer">{footer}</footer>}
    </Tag>
  );
}
