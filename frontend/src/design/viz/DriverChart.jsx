import { describeDriver } from '../../lib/featureLabels';
import { formatContribution } from '../../lib/format';
import Badge from '../components/Badge';
import Tooltip from '../components/Tooltip';

function DriverMeta({ driver }) {
  if (driver.kind === 'raw') {
    return driver.value !== null
      ? <span className="ds-driver__value">Applicant value: <strong>{driver.value}</strong></span>
      : <span className="ds-driver__value ds-driver__value--muted">{driver.valueNote}</span>;
  }
  if (driver.kind === 'derived') {
    return <Badge>Derived</Badge>;
  }
  if (driver.kind === 'category') {
    return (
      <span className="ds-driver__category">
        <Badge>Category: {driver.indicatorCategory}</Badge>
        {driver.matches === false && (
          <span className="ds-driver__value ds-driver__value--muted">Applicant: {driver.applicantCategory}</span>
        )}
        {driver.matches === null && (
          <span className="ds-driver__value ds-driver__value--muted">Applicant value not provided</span>
        )}
      </span>
    );
  }
  return <Badge>Model feature</Badge>;
}

/**
 * Diverging bar chart of the model's local attributions (reason codes).
 *
 * Right of the axis: factors that raised the model's estimate. Left: factors that lowered
 * it. Bar length is relative to the largest attribution shown. Raw log-odds values appear
 * only in tooltips, or inline when `showTechnical` is set. Language stays non-causal.
 */
export default function DriverChart({ codes, applicant, showTechnical = false }) {
  const drivers = codes
    .map((code) => describeDriver(code, applicant))
    .sort((a, b) => Math.abs(b.contribution) - Math.abs(a.contribution));
  const maxAbs = Math.max(...drivers.map((d) => Math.abs(d.contribution)), 1e-9);

  return (
    <div className={`ds-drivers ${showTechnical ? 'is-technical' : ''}`}>
      <div className="ds-drivers__legend" aria-hidden="true">
        <span className="ds-drivers__legend-item ds-drivers__legend-item--mitigating">
          <span className="ds-drivers__swatch" /> Lowered the estimate
        </span>
        <span className="ds-drivers__legend-item ds-drivers__legend-item--adverse">
          Raised the estimate <span className="ds-drivers__swatch" />
        </span>
      </div>

      <ol className="ds-drivers__list">
        {drivers.map((driver, i) => {
          const adverse = driver.contribution > 0;
          const width = `${(Math.abs(driver.contribution) / maxAbs) * 100}%`;
          const technical = `Log-odds contribution (uncalibrated model): ${formatContribution(driver.contribution)}`;
          return (
            <li key={driver.feature} className="ds-driver" style={{ '--i': i }}>
              <div className="ds-driver__label">
                <span className="ds-driver__name">{driver.label}</span>
                <span className="ds-visually-hidden">
                  {adverse ? ' raised the model’s estimate.' : ' lowered the model’s estimate.'}
                  {showTechnical ? ` ${technical}.` : ''}
                </span>
                <DriverMeta driver={driver} />
              </div>
              <div className="ds-driver__track">
                <Tooltip
                  content={<><strong>{driver.label}</strong><br />{technical}</>}
                  className={`ds-driver__anchor ds-driver__anchor--${adverse ? 'adverse' : 'mitigating'}`}
                  style={{ '--w': width }}
                >
                  <span
                    className={`ds-driver__bar ds-driver__bar--${adverse ? 'adverse' : 'mitigating'}`}
                    tabIndex={0}
                    aria-label={`${driver.label}: ${adverse ? 'raised' : 'lowered'} the estimate`}
                  />
                </Tooltip>
                {showTechnical && (
                  <span className={`ds-driver__number ds-driver__number--${adverse ? 'adverse' : 'mitigating'}`} aria-hidden="true">
                    {formatContribution(driver.contribution)}
                  </span>
                )}
              </div>
            </li>
          );
        })}
      </ol>
    </div>
  );
}
