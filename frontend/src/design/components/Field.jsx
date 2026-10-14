import { useId } from 'react';

/**
 * Form fields with a visible label, optional hint and unit, and an error message that is
 * programmatically associated with the control (aria-invalid + aria-describedby).
 */
function FieldShell({ id, label, hint, error, unit, children, wide = false, badge }) {
  return (
    <div className={`ds-field ${wide ? 'ds-field--wide' : ''} ${error ? 'has-error' : ''}`}>
      <label className="ds-field__label" htmlFor={id}>{label}{badge && <span className="ds-field__badge">{badge}</span>}</label>
      <div className="ds-field__control">
        {children}
        {unit && <span className="ds-field__unit" aria-hidden="true">{unit}</span>}
      </div>
      {hint && !error && <p className="ds-field__hint" id={`${id}-hint`}>{hint}</p>}
      {error && <p className="ds-field__error" id={`${id}-error`}>{error}</p>}
    </div>
  );
}

function describedBy(id, hint, error) {
  if (error) return `${id}-error`;
  return hint ? `${id}-hint` : undefined;
}

export function NumberField({ label, value, onChange, hint, error, unit, min, max, step = 'any', wide, name, disabled, badge }) {
  const id = useId();
  return (
    <FieldShell id={id} label={label} hint={hint} error={error} unit={unit} wide={wide} badge={badge}>
      <input
        id={id}
        name={name}
        className="ds-input"
        type="number"
        inputMode="decimal"
        value={value ?? ''}
        min={min}
        max={max}
        step={step}
        disabled={disabled}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy(id, hint, error)}
        onChange={(event) => onChange(event.target.value === '' ? null : Number(event.target.value))}
      />
    </FieldShell>
  );
}

export function SelectField({ label, value, onChange, options, hint, error, wide, name, placeholder, badge }) {
  const id = useId();
  return (
    <FieldShell id={id} label={label} hint={hint} error={error} wide={wide} badge={badge}>
      <select
        id={id}
        name={name}
        className="ds-input ds-select"
        value={value ?? ''}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy(id, hint, error)}
        onChange={(event) => onChange(event.target.value === '' ? null : event.target.value)}
      >
        {placeholder !== undefined && <option value="">{placeholder}</option>}
        {options.map((option) => {
          const { value: v, label: l } = typeof option === 'string' ? { value: option, label: option } : option;
          return <option key={v} value={v}>{l}</option>;
        })}
      </select>
    </FieldShell>
  );
}

export function TextField({ label, value, onChange, hint, error, wide, name, autoComplete, maxLength }) {
  const id = useId();
  return (
    <FieldShell id={id} label={label} hint={hint} error={error} wide={wide}>
      <input
        id={id}
        name={name}
        className="ds-input"
        type="text"
        value={value ?? ''}
        autoComplete={autoComplete}
        maxLength={maxLength}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy(id, hint, error)}
        onChange={(event) => onChange(event.target.value)}
      />
    </FieldShell>
  );
}

export function TextAreaField({ label, value, onChange, hint, error, wide, name, rows = 4, maxLength }) {
  const id = useId();
  return (
    <FieldShell id={id} label={label} hint={hint} error={error} wide={wide}>
      <textarea
        id={id}
        name={name}
        className="ds-input ds-textarea"
        rows={rows}
        value={value ?? ''}
        maxLength={maxLength}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy(id, hint, error)}
        onChange={(event) => onChange(event.target.value)}
      />
    </FieldShell>
  );
}

export function CheckboxField({ label, checked, onChange, hint }) {
  const id = useId();
  return (
    <div className="ds-check">
      <input id={id} type="checkbox" className="ds-check__input" checked={checked} onChange={(event) => onChange(event.target.checked)} aria-describedby={hint ? `${id}-hint` : undefined} />
      <label htmlFor={id} className="ds-check__label">{label}</label>
      {hint && <p id={`${id}-hint`} className="ds-field__hint ds-check__hint">{hint}</p>}
    </div>
  );
}
