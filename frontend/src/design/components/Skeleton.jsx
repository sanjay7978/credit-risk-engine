/** Loading placeholder. Decorative: pair it with a visible or live-region loading label. */
export default function Skeleton({ width = '100%', height = 14, radius, lines = 1, className = '' }) {
  if (lines > 1) {
    return (
      <div className={`ds-skeleton-stack ${className}`} aria-hidden="true">
        {Array.from({ length: lines }, (_, i) => (
          <span
            key={i}
            className="ds-skeleton"
            style={{ width: i === lines - 1 ? '62%' : width, height, borderRadius: radius }}
          />
        ))}
      </div>
    );
  }
  return (
    <span
      className={`ds-skeleton ${className}`}
      style={{ width, height, borderRadius: radius }}
      aria-hidden="true"
    />
  );
}
