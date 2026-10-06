import SectionHeading from '../design/components/SectionHeading';
import StatTile from '../design/components/StatTile';
import { formatPct } from '../lib/format';
import { useSculpture } from './sculpture';

function EncodingIcon({ kind }) {
  return (
    <svg className="read__icon" viewBox="0 0 48 48" aria-hidden="true">
      <circle cx="24" cy="24" r="19" className="read__icon-ring" />
      {kind === 'radius' && <><circle cx="24" cy="24" r="10" className="read__icon-ring read__icon-ring--accent" /><path d="M24 24 L41 24" className="read__icon-line" /><circle cx="24" cy="24" r="2.5" className="read__icon-dot" /></>}
      {kind === 'angle' && <><path d="M24 5 A19 19 0 0 1 43 24" className="read__icon-line" /><path d="M39.5 19.5 L43 24 L46 19" className="read__icon-line" /></>}
      {kind === 'height' && <><rect x="14" y="26" width="5" height="10" rx="1.5" className="read__icon-bar" /><rect x="21.5" y="16" width="5" height="20" rx="1.5" className="read__icon-bar" /><rect x="29" y="22" width="5" height="14" rx="1.5" className="read__icon-bar" /></>}
    </svg>
  );
}

const ENCODINGS = [
  ['radius', 'Distance from the center', 'Calibrated probability of default. The two glowing rings are the 10% and 20% policy thresholds.'],
  ['angle', 'Position around the circle', 'Credit-to-income percentile, from the lowest ratio to the highest, all the way round.'],
  ['height', 'Height', 'How many applications fall in that cell. Hover a crystal on a desktop to read its count.'],
];

/** How to read the sculpture, and the decision shares of the population it shows. */
export default function ReadTheSculpture() {
  const data = useSculpture();
  const meta = data?.meta;
  const shares = meta?.decision_shares;
  return (
    <section id="sculpture" className="landing-section read" aria-labelledby="read-title">
      <SectionHeading
        id="read-title"
        eyebrow="The sculpture"
        title="Every held-out application, in glass"
        description={meta
          ? `${meta.rows.toLocaleString('en-US')} applications the model never saw in training, scored by ${meta.bundle_id}. Each crystal is a group of them.`
          : 'Held-out applications the model never saw in training, scored by the champion model. Each crystal is a group of them.'}
      />
      <ol className="read__encodings">
        {ENCODINGS.map(([kind, title, text]) => (
          <li key={kind} className="read__encoding ds-slab">
            <EncodingIcon kind={kind} />
            <h3 className="read__title">{title}</h3>
            <p className="read__text">{text}</p>
          </li>
        ))}
      </ol>
      <div className="read__shares">
        <StatTile label="Approve" tone="approve" loading={!shares} value={shares && formatPct(shares.APPROVE, 1)} caption="inside the 10% ring" />
        <StatTile label="Manual review" tone="review" loading={!shares} value={shares && formatPct(shares.MANUAL_REVIEW, 1)} caption="between the rings" />
        <StatTile label="Reject" tone="reject" loading={!shares} value={shares && formatPct(shares.REJECT, 1)} caption="beyond the 20% ring" />
      </div>
      <p className="landing-caption">Shares of the held-out set under {meta?.policy_version ?? 'the served policy'}. Thresholds are illustrative project settings.</p>
    </section>
  );
}
