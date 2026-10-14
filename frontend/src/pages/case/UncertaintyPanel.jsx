import Card from '../../design/components/Card';
import StatusBadge from '../../design/components/StatusBadge';
import { boundsText, driversText, flipText, joinList, rangeText, reachableText, uncertaintyMeta } from '../../lib/uncertainty';

/**
 * How sure the decision is: the PD range recorded with the case and whether it crosses a policy
 * threshold. Cases recorded before the range existed carry none, and the panel says so.
 */
export default function UncertaintyPanel({ uncertainty }) {
  const meta = uncertaintyMeta(uncertainty);
  if (!meta) {
    return (
      <Card as="section" id="decision-stability" className="range" eyebrow="Decision stability" title="Not recorded" aria-label="Decision stability">
        <p className="muted range__lead">This case was recorded before PD ranges were added to assessments.</p>
      </Card>
    );
  }
  if (uncertainty.status !== 'ok') {
    return (
      <Card as="section" id="decision-stability" className="range" eyebrow="Decision stability" title={meta.label} aria-label="Decision stability">
        <p className="muted range__lead">{uncertainty.reason ? `No range was computed: ${uncertainty.reason}.` : 'No range was computed for this case.'} The PD and decision are unaffected.</p>
      </Card>
    );
  }
  const { calibration, sensitivity } = uncertainty;
  const drivers = driversText(uncertainty);
  return (
    <Card
      as="section"
      id="decision-stability"
      className={`range range--${meta.status}`}
      aria-label="Decision stability"
      eyebrow="Decision stability"
      title={meta.label}
      actions={<StatusBadge status={meta.status}>{meta.short}</StatusBadge>}
    >
      <p className="range__lead">
        {uncertainty.band_ambiguous
          ? `The PD could reasonably be ${rangeText(uncertainty)}, which reaches ${reachableText(uncertainty)}. This comes from ${drivers}.`
          : `The PD could reasonably be ${rangeText(uncertainty)}, all within the same policy band.`}
      </p>
      {sensitivity.flips.length > 0 && (
        <>
          <p className="range__label">Check these figures first</p>
          <ul className="range__list">{sensitivity.flips.map((flip) => <li key={`${flip.input}${flip.change}`}>{flipText(flip)}</li>)}</ul>
        </>
      )}
      <dl className="kv kv--compact range__kv">
        <div className="kv__row"><dt>Calibration</dt><dd className="ds-num">{boundsText(calibration.low, calibration.high)}</dd></div>
        <div className="kv__row"><dt>Amounts ±1%</dt><dd className="ds-num">{boundsText(sensitivity.low, sensitivity.high)}</dd></div>
      </dl>
      <p className="card-note">
        Advisory only: it covers the calibration and small errors in {joinList(sensitivity.inputs)}, not risk the model can’t see. It does not change the PD or the decision.
      </p>
    </Card>
  );
}
