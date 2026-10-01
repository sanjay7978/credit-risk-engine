/** Quiet placeholder for "nothing here yet" — states the fact and the next step. */
export default function EmptyState({ title, children, action }) {
  return (
    <div className="ds-empty">
      <div className="ds-empty__title">{title}</div>
      {children && <p className="ds-empty__text">{children}</p>}
      {action && <div className="ds-empty__action">{action}</div>}
    </div>
  );
}
