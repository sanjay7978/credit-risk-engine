import { useTween } from '../hooks/useTween';

/**
 * Labelled figure with an optional count-up. The accessible text is always the final
 * value (the animated digits are aria-hidden), so screen readers never hear intermediate
 * numbers.
 */
export default function Stat({
  label,
  value,
  format = (v) => String(v),
  caption,
  size = 'md',
  animate = true,
  className = '',
}) {
  const tweened = useTween(value, { duration: animate ? 420 : 0 });
  const finalText = format(value);
  return (
    <div className={`ds-stat ds-stat--${size} ${className}`}>
      <div className="ds-stat__label">{label}</div>
      <div className="ds-stat__value">
        <span aria-hidden="true">{format(tweened)}</span>
        <span className="ds-visually-hidden">{finalText}</span>
      </div>
      {caption && <div className="ds-stat__caption">{caption}</div>}
    </div>
  );
}
