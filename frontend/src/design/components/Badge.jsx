import Icon from './Icon';

/** Small status/label chip. Tones: neutral | accent | approve | review | reject. */
export default function Badge({ tone = 'neutral', icon, children, className = '' }) {
  return (
    <span className={`ds-badge ds-badge--${tone} ${className}`}>
      {icon && <Icon name={icon} size={12} strokeWidth={2} />}
      {children}
    </span>
  );
}
