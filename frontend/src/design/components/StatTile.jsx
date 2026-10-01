/**
 * Compact figure tile for overview strips. `tone` adds a decision-colored rule; the value is
 * always text, so meaning never depends on color.
 */
export default function StatTile({ label, value, caption, tone, loading = false, className = '' }) {
  return (
    <div className={`ds-stat-tile ${tone ? `ds-stat-tile--${tone}` : ''} ${className}`}>
      <div className="ds-stat-tile__label">{label}</div>
      <div className="ds-stat-tile__value" aria-busy={loading || undefined}>
        {loading ? <span className="ds-skeleton ds-stat-tile__skeleton" aria-hidden="true" /> : value}
      </div>
      {caption && <div className="ds-stat-tile__caption">{caption}</div>}
    </div>
  );
}
