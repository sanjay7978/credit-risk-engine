import DecisionPill from '../../design/components/DecisionPill';
import { useScrollSpy } from '../../design/hooks/useScrollSpy';
import { formatPct } from '../../lib/format';
import { onSectionLinkClick } from '../../lib/scroll';
import { shortId } from '../../lib/time';

const CASE_SECTIONS = [
  ['policy', 'Policy'],
  ['drivers', 'Drivers'],
  ['scenario-lab', 'Scenario lab'],
  ['record', 'Record'],
];

/**
 * Sticky case summary that appears once the decision hero scrolls away: identity, recorded
 * decision and PD, and jump links with the current section highlighted.
 */
export default function CaseBar({ record, sentinelId = 'decision' }) {
  const ids = CASE_SECTIONS.map(([id]) => id);
  const { active, pastSentinel } = useScrollSpy(ids, { sentinelId });
  return (
    <div className={`case-bar ${pastSentinel ? 'is-visible' : ''}`} aria-hidden={!pastSentinel || undefined}>
      <div className="case-bar__inner">
        <div className="case-bar__identity">
          <span className="case-bar__id">Case <code className="mono">{shortId(record.assessment_id)}</code></span>
          <DecisionPill decision={record.decision} />
          <span className="case-bar__pd ds-num">{formatPct(record.calibrated_pd)} <span className="muted">PD</span></span>
        </div>
        <nav className="case-bar__nav" aria-label="Case sections">
          {CASE_SECTIONS.map(([id, label]) => (
            <a
              key={id}
              href={`#${id}`}
              onClick={onSectionLinkClick}
              className={`case-bar__link ${active === id ? 'is-active' : ''}`}
              aria-current={active === id ? 'location' : undefined}
              tabIndex={pastSentinel ? 0 : -1}
            >
              {label}
            </a>
          ))}
        </nav>
      </div>
    </div>
  );
}
