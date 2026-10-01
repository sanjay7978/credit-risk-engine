import Icon from './Icon';

/**
 * Button with primary / secondary / ghost variants. `loading` keeps the button's width,
 * shows a spinner, sets aria-busy and blocks clicks.
 */
export default function Button({
  variant = 'secondary',
  size = 'md',
  icon,
  loading = false,
  disabled = false,
  type = 'button',
  className = '',
  children,
  ...rest
}) {
  return (
    <button
      type={type}
      className={`ds-button ds-button--${variant} ds-button--${size} ${loading ? 'is-loading' : ''} ${className}`}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      {...rest}
    >
      {loading && <span className="ds-button__spinner" aria-hidden="true" />}
      <span className="ds-button__content">
        {icon && <Icon name={icon} size={size === 'sm' ? 14 : 16} />}
        {children}
      </span>
    </button>
  );
}
