import { Link } from 'react-router-dom';

import Card from '../../design/components/Card';
import DecisionPill from '../../design/components/DecisionPill';
import StatusBadge from '../../design/components/StatusBadge';
import { formatPct, formatPpDelta } from '../../lib/format';

/**
 * The challenger's shadow score of this case. It is recorded for comparison only: the decision
 * on this page always comes from the serving (champion) model.
 */
export default function ShadowPanel({ shadow, record }) {
  if (!shadow) {
    return (
      <Card as="section" className="shadow-panel" aria-label="Challenger (shadow)" eyebrow="Challenger (shadow)" title="Not shadow-scored">
        <p className="muted shadow-panel__lead">
          No challenger score is recorded for this case. It was assessed before shadow scoring, or the challenger was unavailable at the time.
        </p>
      </Card>
    );
  }
  const agrees = shadow.decision === record.decision;
  return (
    <Card
      as="section"
      className="shadow-panel"
      aria-label="Challenger (shadow)"
      eyebrow="Challenger (shadow)"
      title={<code className="mono">{shadow.bundle_id}</code>}
      actions={<StatusBadge status={agrees ? 'ok' : 'warn'}>{agrees ? 'Agrees' : 'Differs'}</StatusBadge>}
    >
      <dl className="kv kv--compact">
        <div className="kv__row"><dt>Challenger PD</dt><dd className="ds-num">{formatPct(shadow.calibrated_pd)}</dd></div>
        <div className="kv__row"><dt>Champion PD</dt><dd className="ds-num">{formatPct(record.calibrated_pd)}</dd></div>
        <div className="kv__row"><dt>Difference</dt><dd className="ds-num">{formatPpDelta(shadow.calibrated_pd - record.calibrated_pd)}</dd></div>
        <div className="kv__row"><dt>Would decide</dt><dd><DecisionPill decision={shadow.decision} size="sm" /></dd></div>
        <div className="kv__row"><dt>Credit history</dt><dd>{shadow.history_provided ? 'Provided' : 'Not provided'}</dd></div>
      </dl>
      <p className="card-note">
        Not used for this decision. The challenger scores every case in shadow so it can be compared with the serving model before any promotion.{' '}
        <Link to="/model/challenger">Compare models</Link>
      </p>
    </Card>
  );
}
