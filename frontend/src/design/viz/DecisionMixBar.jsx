import { DECISIONS } from '../../lib/policy';

const ORDER = ['APPROVE', 'MANUAL_REVIEW', 'REJECT'];

/** One row per population: decision shares as a 100% stacked bar, with the numbers as text. */
export default function DecisionMixBar({ rows }) {
  return (
    <div className="ds-mix">
      <ul className="ds-mix__legend" aria-hidden="true">
        {ORDER.map((d) => <li key={d}><span className={`ds-histo__swatch ds-histo__swatch--${DECISIONS[d].tone}`} />{DECISIONS[d].label}</li>)}
      </ul>
      {rows.map(({ label, mix }) => (
        <div key={label} className="ds-mix__row">
          <span className="ds-mix__label">{label}</span>
          <span className="ds-mix__bar" role="img" aria-label={`${label}: ${ORDER.map((d) => `${DECISIONS[d].label} ${(mix[d] * 100).toFixed(1)}%`).join(', ')}`}>
            {ORDER.map((d) => mix[d] > 0 ? <span key={d} className={`ds-mix__seg ds-histo__seg--${DECISIONS[d].tone}`} style={{ flexGrow: mix[d] }} /> : null)}
          </span>
          <span className="ds-mix__values ds-num" aria-hidden="true">{ORDER.map((d) => `${(mix[d] * 100).toFixed(0)}%`).join(' · ')}</span>
        </div>
      ))}
    </div>
  );
}
