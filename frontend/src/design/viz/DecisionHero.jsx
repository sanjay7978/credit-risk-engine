import { formatPct, formatThreshold } from '../../lib/format';
import { bandForPd, decisionMeta } from '../../lib/policy';
import DecisionPill from '../components/DecisionPill';
import { useTween } from '../hooks/useTween';

/**
 * Case header answering "what decision was produced?" and "what is the calibrated PD?".
 * The decision shown is the API's decision; the sentence explains which policy band
 * produced it. Risk category is shown as its own label, not merged with the decision.
 */
export default function DecisionHero({ decision, riskCategory, pd, thresholds, policyVersion, meta }) {
  const tweened = useTween(pd, { duration: 420 });
  const band = bandForPd(pd, thresholds);
  const tone = decisionMeta(decision).tone;
  const bandText =
    band.decision === 'MANUAL_REVIEW'
      ? `${formatThreshold(thresholds.approve_threshold)}–${formatThreshold(thresholds.review_threshold)}`
      : band.rule.replace('PD ', '');

  return (
    <section className={`ds-hero ds-hero--${tone}`} aria-label="Assessment outcome">
      <div className="ds-hero__top">
        <div className="ds-hero__decision">
          <div className="ds-eyebrow">Policy decision</div>
          <DecisionPill decision={decision} size="lg" />
        </div>
        {riskCategory && (
          <div className="ds-hero__risk">
            <div className="ds-eyebrow">Risk category</div>
            <span className="ds-hero__risk-value">{riskCategory}</span>
          </div>
        )}
      </div>

      <div className="ds-hero__pd">
        <div className="ds-hero__pd-value">
          <span aria-hidden="true">{formatPct(tweened)}</span>
          <span className="ds-visually-hidden">{formatPct(pd)}</span>
        </div>
        <div className="ds-hero__pd-label">Estimated probability of default · Platt-calibrated</div>
      </div>

      <p className="ds-hero__summary">
        Estimated {formatPct(pd)} probability of default — within the{' '}
        {decisionMeta(band.decision).label.toLowerCase()} band ({bandText})
        {policyVersion ? <> under <code className="ds-code">{policyVersion}</code></> : null}.
      </p>

      {meta && <div className="ds-hero__meta">{meta}</div>}
    </section>
  );
}
