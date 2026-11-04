import { useEffect, useMemo, useState } from 'react';

import { riskMap } from '../../api/client';
import Button from '../../design/components/Button';
import Card from '../../design/components/Card';
import InlineAlert from '../../design/components/InlineAlert';
import Skeleton from '../../design/components/Skeleton';
import RiskMap from '../../design/viz/RiskMap';
import { decisionMeta } from '../../lib/policy';
import { mapHeadline, offerPins } from '../../lib/riskMap';

function useRiskMap(applicant) {
  const [state, setState] = useState({ status: 'loading' });
  useEffect(() => {
    const controller = new AbortController();
    riskMap({ applicant }, { signal: controller.signal })
      .then((data) => setState({ status: 'ready', applicant, data }))
      .catch((error) => {
        if (error?.name !== 'AbortError') setState({ status: 'error', applicant, message: error.message });
      });
    return () => controller.abort();
  }, [applicant]);
  return state.applicant === applicant ? state : { status: 'loading' };
}

const TITLE = 'Where would this loan be approved?';
const SUBTITLE = 'Every cell is this applicant scored at a different loan amount and term. Only the loan terms change; nothing is written to the audit ledger.';

/** The risk map card on the case page. `onTry(cell)` loads a cell into the scenario lab. */
export default function RiskMapPanel({ applicant, offers = [], onTry }) {
  const state = useRiskMap(applicant);
  const map = state.status === 'ready' ? state.data : null;
  const pins = useMemo(() => offerPins(offers, map), [offers, map]);

  if (state.status === 'loading') {
    return (
      <Card as="section" id="risk-map" aria-label="Risk map" eyebrow="Risk map" title={TITLE}>
        <Skeleton height={260} radius={10} />
      </Card>
    );
  }
  if (state.status === 'error') {
    return (
      <Card as="section" id="risk-map" aria-label="Risk map" eyebrow="Risk map" title="Risk map unavailable">
        <InlineAlert tone="info">The risk map needs the decision engine, which could not be reached: {state.message}</InlineAlert>
      </Card>
    );
  }

  const best = map.closest_approval;
  const tone = map.status === 'no_approval_on_map' ? 'reject' : 'approve';

  return (
    <Card
      as="section"
      id="risk-map"
      aria-label="Risk map"
      className="risk-map"
      eyebrow="Risk map"
      title={TITLE}
      subtitle={SUBTITLE}
      footer={`${map.notes.join(' ')} ${map.disclaimer}`}
    >
      <div className={`risk-map__headline tone-${tone}`} data-testid="risk-map-headline">
        <p className="risk-map__headline-text">{mapHeadline(map)}</p>
        {best && (
          <Button size="sm" variant="secondary" icon="sliders" onClick={() => onTry?.(best)}>
            Try in scenario lab
          </Button>
        )}
      </div>
      <RiskMap map={map} pins={pins} onSelect={onTry} />
      <p className="risk-map__counts">
        {['APPROVE', 'MANUAL_REVIEW', 'REJECT'].map((d) => (
          <span key={d} className={`tone-${decisionMeta(d).tone}`}>
            <strong className="num">{map.counts[d] ?? 0}</strong> {decisionMeta(d).label.toLowerCase()}
          </span>
        ))}
      </p>
    </Card>
  );
}
