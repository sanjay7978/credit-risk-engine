import Icon from './Icon';

/**
 * One status vocabulary for the whole product: online/offline, ready/not ready,
 * passed/failed, recorded/not recorded. Always a dot or icon plus text, never color alone.
 * status: 'ok' | 'warn' | 'error' | 'pending' | 'neutral'
 */
const ICONS = { ok: 'check', warn: 'warning', error: 'close' };

export function StatusDot({ status = 'neutral', label, className = '' }) {
  return (
    <span className={`ds-status-dot ds-status-dot--${status} ${className}`}>
      <span className="ds-status-dot__dot" aria-hidden="true" />
      <span>{label}</span>
    </span>
  );
}

export default function StatusBadge({ status = 'neutral', children, className = '' }) {
  return (
    <span className={`ds-status-badge ds-status-badge--${status} ${className}`}>
      {ICONS[status] && <Icon name={ICONS[status]} size={12} strokeWidth={2.25} />}
      <span>{children}</span>
    </span>
  );
}
