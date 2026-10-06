import { PSI_AXIS_MAX } from '../../lib/monitoring';

/**
 * PSI on a fixed 0–0.4 axis with the 0.10 and 0.20 rule-of-thumb marks. Values beyond the
 * axis are clamped visually; the true value is always in the accessible label.
 */
export default function PsiBar({ psi, status }) {
  const fraction = Math.min(1, Math.max(0, psi / PSI_AXIS_MAX));
  const label = `PSI ${psi.toFixed(3)}${psi > PSI_AXIS_MAX ? `, beyond the ${PSI_AXIS_MAX} axis` : ''}`;
  return (
    <span className={`ds-psi ds-psi--${status}`} role="img" aria-label={label}>
      <span className="ds-psi__fill" style={{ width: `${fraction * 100}%` }} />
      <span className="ds-psi__mark" style={{ left: `${(0.1 / PSI_AXIS_MAX) * 100}%` }} />
      <span className="ds-psi__mark" style={{ left: `${(0.2 / PSI_AXIS_MAX) * 100}%` }} />
    </span>
  );
}
