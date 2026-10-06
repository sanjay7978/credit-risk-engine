import { useTween } from '../hooks/useTween';

// "184", "1,234", "5.0%", "0.310", "11.12%": an optional prefix, one number, an optional suffix.
const NUMERIC = /^(\D*?)(-?\d[\d,]*(?:\.\d+)?)(\D*)$/;

function parseFigure(value) {
  if (typeof value !== 'string' && typeof value !== 'number') return null;
  const match = String(value).match(NUMERIC);
  if (!match) return null;
  const [, prefix, number, suffix] = match;
  return {
    prefix,
    suffix,
    target: Number(number.replace(/,/g, '')),
    decimals: (number.split('.')[1] ?? '').length,
    grouped: number.includes(','),
  };
}

/**
 * Counts a figure up to its value. The true value is always in the accessibility tree; the
 * moving digits are hidden from assistive technology and settle on exactly the same text.
 * Non-numeric values ("—") and reduced motion render the value as is.
 */
function CountUp({ value }) {
  const figure = parseFigure(value);
  const current = useTween(figure ? figure.target : 0, { duration: 700 });
  if (!figure) return value;
  const digits = figure.grouped
    ? current.toLocaleString('en-US', { minimumFractionDigits: figure.decimals, maximumFractionDigits: figure.decimals })
    : current.toFixed(figure.decimals);
  const text = `${figure.prefix}${digits}${figure.suffix}`;
  if (text === String(value)) return value;
  return (
    <>
      <span className="ds-visually-hidden">{value}</span>
      <span aria-hidden="true">{text}</span>
    </>
  );
}

/**
 * Compact figure tile for overview strips. `tone` adds a decision-colored rule; the value is
 * always text, so meaning never depends on color.
 */
export default function StatTile({ label, value, caption, tone, loading = false, className = '' }) {
  return (
    <div className={`ds-stat-tile ${tone ? `ds-stat-tile--${tone}` : ''} ${className}`}>
      <div className="ds-stat-tile__label">{label}</div>
      <div className="ds-stat-tile__value" aria-busy={loading || undefined}>
        {loading ? <span className="ds-skeleton ds-stat-tile__skeleton" aria-hidden="true" /> : <CountUp value={value} />}
      </div>
      {caption && <div className="ds-stat-tile__caption">{caption}</div>}
    </div>
  );
}
