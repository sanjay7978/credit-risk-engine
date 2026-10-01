import { formatAmount, formatPct, formatPpDelta, formatThreshold } from '../../lib/format';
import { labelForFeature } from '../../lib/featureLabels';
import { decisionMeta } from '../../lib/policy';
import DecisionPill from '../components/DecisionPill';
import Icon from '../components/Icon';
import { useTween } from '../hooks/useTween';
import PdBandBar from './PdBandBar';

function crossedThreshold(fromPd, toPd, thresholds) {
  const lo = Math.min(fromPd, toPd);
  const hi = Math.max(fromPd, toPd);
  const crossed = [
    ['approve', thresholds.approve_threshold],
    ['review', thresholds.review_threshold],
  ].filter(([, t]) => lo < t && hi >= t);
  return crossed.map(([name, t]) => `${formatThreshold(t)} ${name} threshold`);
}

function formatChangeValue(feature, value) {
  if (value === null || value === undefined) return '—';
  if (feature.startsWith('AMT_')) return formatAmount(value);
  if (feature === 'employment_years') return `${Number(value).toFixed(1)} yrs`;
  return String(value);
}

/**
 * Baseline vs. model-based scenario comparison: PD delta (animated, signed), decision
 * change callout only when a policy threshold is actually crossed, both markers on the
 * policy band bar, and the list of changed inputs.
 */
export default function ScenarioDelta({ baseline, scenario, thresholds, policyVersion, changes = [] }) {
  const delta = scenario.pd - baseline.pd;
  const tweenedDelta = useTween(delta, { duration: 420 });
  const decisionChanged = baseline.decision !== scenario.decision;
  const crossings = crossedThreshold(baseline.pd, scenario.pd, thresholds);
  const direction = delta < 0 ? 'down' : delta > 0 ? 'up' : 'flat';

  return (
    <div className="ds-scenario">
      <div className="ds-scenario__compare">
        <section className="ds-scenario__side" aria-label="Current application">
          <div className="ds-eyebrow">Current application</div>
          <div className="ds-scenario__pd">{formatPct(baseline.pd)}</div>
          <DecisionPill decision={baseline.decision} />
        </section>

        <div className={`ds-scenario__delta ds-scenario__delta--${direction}`}>
          <Icon name={direction === 'down' ? 'arrowDown' : direction === 'up' ? 'arrowUp' : 'arrowRight'} size={18} strokeWidth={2} />
          <span className="ds-scenario__delta-value" aria-hidden="true">{formatPpDelta(tweenedDelta)}</span>
          <span className="ds-visually-hidden">Change in calibrated PD: {formatPpDelta(delta)}</span>
          <span className="ds-scenario__delta-label">calibrated PD</span>
        </div>

        <section className="ds-scenario__side ds-scenario__side--scenario" aria-label="Model-based scenario">
          <div className="ds-eyebrow">Model-based scenario</div>
          <div className="ds-scenario__pd">{formatPct(scenario.pd)}</div>
          <DecisionPill decision={scenario.decision} />
        </section>
      </div>

      {decisionChanged ? (
        <div className={`ds-scenario__callout ds-scenario__callout--${decisionMeta(scenario.decision).tone}`} role="note">
          <Icon name={decisionMeta(scenario.decision).tone} size={16} />
          <span>
            Crosses the {crossings.join(' and ')}:{' '}
            <strong>{decisionMeta(baseline.decision).label}</strong> → <strong>{decisionMeta(scenario.decision).label}</strong>
          </span>
        </div>
      ) : (
        <div className="ds-scenario__callout ds-scenario__callout--neutral" role="note">
          <Icon name="info" size={16} />
          <span>No policy threshold crossed. Decision stays <strong>{decisionMeta(baseline.decision).label}</strong>.</span>
        </div>
      )}

      <PdBandBar pd={baseline.pd} scenarioPd={scenario.pd} thresholds={thresholds} policyVersion={policyVersion} />

      {changes.length > 0 && (
        <table className="ds-table ds-scenario__changes">
          <caption className="ds-visually-hidden">Inputs changed in this scenario</caption>
          <thead>
            <tr>
              <th scope="col">Input</th>
              <th scope="col" className="is-num">Current</th>
              <th scope="col" className="is-num">Scenario</th>
              <th scope="col" className="is-num">Change</th>
            </tr>
          </thead>
          <tbody>
            {changes.map((change) => (
              <tr key={change.feature}>
                <th scope="row">{labelForFeature(change.feature)}</th>
                <td className="is-num">{formatChangeValue(change.feature, change.original_value)}</td>
                <td className="is-num is-changed">{formatChangeValue(change.feature, change.new_value)}</td>
                <td className="is-num">
                  {change.pct_change !== undefined && change.pct_change !== null
                    ? `${change.pct_change > 0 ? '+' : change.pct_change < 0 ? '−' : ''}${Math.abs(change.pct_change).toFixed(1)}%`
                    : '—'}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      <p className="ds-footnote">
        <Icon name="info" size={14} />
        Model-based scenario, not a recommendation or a guarantee of approval. It shows how the model’s estimate
        responds to changed inputs; it does not describe causes.
      </p>
    </div>
  );
}
