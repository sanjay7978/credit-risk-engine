import { useId } from 'react';

/**
 * Labelled range input. Uses the native input for full keyboard and assistive-technology
 * support; aria-valuetext carries the formatted value. A value bubble follows the thumb.
 */
export default function Slider({ label, value, min, max, step = 1, onChange, format = (v) => String(v), hint, disabled = false }) {
  const id = useId();
  const hintId = useId();
  // A native range snaps its value to min + k*step. Real inputs (e.g. a credit amount of
  // 406,598) are rarely on that grid, so shift the grid to pass through the current value:
  // the shown value is exact and arrow keys move in clean steps from it.
  const alignedMin = value >= min && value <= max ? value - Math.floor((value - min) / step) * step : min;
  const fraction = max > alignedMin ? (Math.min(max, Math.max(alignedMin, value)) - alignedMin) / (max - alignedMin) : 0;
  return (
    <div className="ds-slider" style={{ '--ds-slider-fill': `${fraction * 100}%`, '--ds-slider-f': fraction }}>
      <div className="ds-slider__row">
        <label htmlFor={id} className="ds-slider__label">{label}</label>
        <output htmlFor={id} className="ds-slider__value">{format(value)}</output>
      </div>
      <div className="ds-slider__track-wrap">
        <input
          id={id}
          type="range"
          className="ds-slider__input"
          min={alignedMin}
          max={max}
          step={step}
          value={value}
          disabled={disabled}
          aria-valuetext={format(value)}
          aria-describedby={hint ? hintId : undefined}
          onChange={(event) => onChange(Number(event.target.value))}
        />
        <span className="ds-slider__bubble" aria-hidden="true">{format(value)}</span>
      </div>
      {hint && <p id={hintId} className="ds-slider__hint">{hint}</p>}
    </div>
  );
}
