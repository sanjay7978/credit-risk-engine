/** Section heading used on every page: eyebrow, title, one-line description, actions. */
export default function SectionHeading({ eyebrow, title, description, actions, as: Tag = 'h2', id, className = '' }) {
  return (
    <div className={`ds-section-heading ${className}`}>
      <div className="ds-section-heading__text">
        {eyebrow && <div className="ds-eyebrow">{eyebrow}</div>}
        <Tag id={id} className="ds-section-heading__title">{title}</Tag>
        {description && <p className="ds-section-heading__description">{description}</p>}
      </div>
      {actions && <div className="ds-section-heading__actions">{actions}</div>}
    </div>
  );
}
