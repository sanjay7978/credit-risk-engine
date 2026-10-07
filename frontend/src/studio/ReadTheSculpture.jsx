import { m, useReducedMotion, useScroll, useTransform } from 'motion/react';
import { useRef } from 'react';

import SectionHeading from '../design/components/SectionHeading';
import StatTile from '../design/components/StatTile';
import { useSpotlight, useTilt } from '../design/hooks/usePointerEffects';
import { formatPct } from '../lib/format';
import Rise3D from './Rise3D';
import { useMediaQuery } from './hooks';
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

/** One encoding card: leans toward the pointer with a soft highlight under it (fine pointers). */
function EncodingCard({ kind, title, text }) {
  const tilt = useTilt({ max: 6 });
  const spot = useSpotlight();
  const onPointerMove = tilt.onPointerMove && ((event) => { tilt.onPointerMove(event); spot.onPointerMove?.(event); });
  return (
    <div className="read__encoding ds-slab ds-tilt ds-spotlight" {...spot} {...tilt} onPointerMove={onPointerMove}>
      <EncodingIcon kind={kind} />
      <h3 className="read__title">{title}</h3>
      <p className="read__text">{text}</p>
    </div>
  );
}

const ENCODINGS = [
  ['radius', 'Distance from the center', 'Calibrated probability of default. The two glowing rings are the 10% and 20% policy thresholds.'],
  ['angle', 'Position around the circle', 'Credit-to-income percentile, from the lowest ratio to the highest, all the way round.'],
  ['height', 'Height', 'How many applications fall in that cell. Hover a crystal on a desktop to read its count.'],
];

/** How to read the sculpture, and the decision shares of the population it shows. */
export default function ReadTheSculpture() {
  // After the hero's dive into the sculpture this section emerges from the depth: it grows from
  // slightly smaller and fades in as it rises. Wide screens with motion only, like the dive.
  const ref = useRef(null);
  const reduced = useReducedMotion();
  const wide = useMediaQuery('(min-width: 1024px)');
  const { scrollYProgress } = useScroll({ target: ref, offset: ['start end', 'start 35%'] });
  const scale = useTransform(scrollYProgress, [0, 1], [0.9, 1]);
  const opacity = useTransform(scrollYProgress, [0, 0.7, 1], [0, 0.85, 1]);
  const y = useTransform(scrollYProgress, [0, 1], [80, 0]);
  const data = useSculpture();
  const meta = data?.meta;
  const shares = meta?.decision_shares;
  return (
    <m.section ref={ref} id="sculpture" className="landing-section read" aria-labelledby="read-title" style={wide && !reduced ? { scale, opacity, y } : undefined}>
      <SectionHeading
        id="read-title"
        eyebrow="The sculpture"
        title="Every held-out application, in glass"
        description={meta
          ? `${meta.rows.toLocaleString('en-US')} applications from the public Home Credit Default Risk dataset that the model never saw in training, scored by ${meta.bundle_id}. Each crystal is a group of them.`
          : 'Applications from the public Home Credit Default Risk dataset that the model never saw in training, scored by the champion model. Each crystal is a group of them.'}
      />
      <ol className="read__encodings">
        {ENCODINGS.map(([kind, title, text], i) => (
          <Rise3D as="li" key={kind} index={i} className="read__item">
            <EncodingCard kind={kind} title={title} text={text} />
          </Rise3D>
        ))}
      </ol>
      <div className="read__shares">
        <Rise3D index={0}><StatTile label="Approve" tone="approve" loading={!shares} value={shares && formatPct(shares.APPROVE, 1)} caption="inside the 10% ring" /></Rise3D>
        <Rise3D index={1}><StatTile label="Manual review" tone="review" loading={!shares} value={shares && formatPct(shares.MANUAL_REVIEW, 1)} caption="between the rings" /></Rise3D>
        <Rise3D index={2}><StatTile label="Reject" tone="reject" loading={!shares} value={shares && formatPct(shares.REJECT, 1)} caption="beyond the 20% ring" /></Rise3D>
      </div>
      <p className="landing-caption">Shares of the held-out set under {meta?.policy_version ?? 'the served policy'}. Thresholds are illustrative project settings.</p>
    </m.section>
  );
}
