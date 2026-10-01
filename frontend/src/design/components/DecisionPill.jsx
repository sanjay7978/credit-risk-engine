import { decisionMeta } from '../../lib/policy';
import Icon from './Icon';

/**
 * The policy decision (APPROVE / MANUAL_REVIEW / REJECT). Always icon + text + color, so
 * the decision is never conveyed by color alone.
 */
export default function DecisionPill({ decision, size = 'md', className = '' }) {
  const meta = decisionMeta(decision);
  return (
    <span className={`ds-decision ds-decision--${meta.tone} ds-decision--${size} ${className}`}>
      <Icon name={meta.tone === 'neutral' ? 'info' : meta.tone} size={size === 'lg' ? 20 : 14} strokeWidth={2} />
      <span>{meta.label}</span>
    </span>
  );
}
