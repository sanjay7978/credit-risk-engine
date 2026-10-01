import { formatPct, formatThreshold } from '../../lib/format';
import { meterPosition } from '../../lib/policy';

const AXIS_MAX = 0.3;

/**
 * Tiny inline position-of-PD meter for table rows (secondary to the numeric PD cell).
 * The axis is fixed at 0–30%; larger PDs are clamped visually and drawn as an open overflow
 * cap, while the label always carries the true value. Threshold ticks appear only when the
 * caller passes thresholds for that row's own recorded policy version.
 */
export default function PdMeter({ pd, thresholds = null }) {
  const { fraction, overflow } = meterPosition(pd, AXIS_MAX);
  const label = overflow
    ? `${formatPct(pd)}, beyond the ${formatThreshold(AXIS_MAX)} meter range`
    : `${formatPct(pd)} on a 0–${formatThreshold(AXIS_MAX)} scale`;
  return (
    <span className={`ds-meter ${overflow ? 'is-overflow' : ''}`} role="img" aria-label={label} title={label}>
      <span className="ds-meter__track" />
      {thresholds && [thresholds.approve_threshold, thresholds.review_threshold].map((t) => (
        t < AXIS_MAX ? <span key={t} className="ds-meter__tick" style={{ left: `${(t / AXIS_MAX) * 100}%` }} /> : null
      ))}
      <span className="ds-meter__fill" style={{ width: `${fraction * 100}%` }} />
      {overflow ? <span className="ds-meter__cap" /> : <span className="ds-meter__dot" style={{ left: `${fraction * 100}%` }} />}
    </span>
  );
}
