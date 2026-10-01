import Icon from './Icon';

const TONE_ICON = { info: 'info', warning: 'warning', error: 'reject', success: 'approve' };

/**
 * In-page message for states that need attention (failed requests, records that could
 * not be written). Errors use role="alert" so they are announced when they appear.
 */
export default function InlineAlert({ tone = 'info', title, children, action, className = '' }) {
  return (
    <div className={`ds-alert ds-alert--${tone} ${className}`} role={tone === 'error' ? 'alert' : 'status'}>
      <Icon name={TONE_ICON[tone] ?? 'info'} size={18} />
      <div className="ds-alert__body">
        {title && <div className="ds-alert__title">{title}</div>}
        {children && <div className="ds-alert__text">{children}</div>}
      </div>
      {action && <div className="ds-alert__action">{action}</div>}
    </div>
  );
}
