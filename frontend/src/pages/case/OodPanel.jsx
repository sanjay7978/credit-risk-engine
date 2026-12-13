import Card from '../../design/components/Card';
import StatusBadge from '../../design/components/StatusBadge';
import { describeOodFlag, oodMeta } from '../../lib/ood';

/**
 * The advisory out-of-distribution check recorded with the case. Records written before the
 * check was applied carry none, and the panel says so instead of implying a pass.
 */
export default function OodPanel({ ood }) {
  if (!ood) {
    return (
      <Card as="section" className="ood" eyebrow="Data check" title="Not checked" aria-label="Not checked">
        <p className="muted ood__lead">This case was recorded before out-of-distribution checks were applied to assessments.</p>
      </Card>
    );
  }
  const meta = oodMeta(ood.severity);
  const flags = (ood.flagged_features ?? []).map(describeOodFlag);
  return (
    <Card
      as="section"
      className={`ood ood--${meta.status}`}
      aria-label={meta.label}
      eyebrow="Data check"
      title={meta.label}
      actions={<StatusBadge status={meta.status}>{ood.severity === 'NORMAL' ? 'Normal' : ood.severity === 'HIGH' ? 'High' : 'Moderate'}</StatusBadge>}
    >
      <p className="ood__lead">
        {ood.is_ood
          ? 'Some inputs are unlike the applications the model was trained on, so treat the PD with extra caution and verify these figures.'
          : 'The inputs are consistent with the applications the model was trained on.'}
      </p>
      {flags.length > 0 && (
        <ul className="ood__flags">
          {flags.map((flag) => (
            <li key={flag.feature}>
              <span className="ood__label">{flag.label}</span>
              <span className="ood__value ds-num">{flag.value}</span>
              <span className="ood__range">{flag.direction} the training range of {flag.range}</span>
            </li>
          ))}
        </ul>
      )}
      {ood.is_ood && flags.length === 0 && (
        <p className="ood__note">No single input is out of range; the combination of inputs is unusual (anomaly score {ood.ood_score.toFixed(2)}).</p>
      )}
      <p className="card-note">The check compares inputs with the training data. It does not change the PD. A severe result routes an approval to manual review.</p>
    </Card>
  );
}
