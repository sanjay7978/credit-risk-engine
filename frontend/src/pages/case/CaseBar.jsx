import DecisionPill from '../../design/components/DecisionPill';
import { useScrollSpy } from '../../design/hooks/useScrollSpy';
import { formatPct } from '../../lib/format';
import { scrollToId } from '../../lib/scroll';
import { shortId } from '../../lib/time';
import { CASE_TABS } from './tabs';

const NO_SECTIONS = [];

/**
 * Sticky case summary that appears once the decision hero scrolls away: identity, recorded
 * decision and PD, and the case's tabs with the open one marked.
 */
export default function CaseBar({ record, tab, onSelect, sentinelId = 'decision' }) {
  const { pastSentinel } = useScrollSpy(NO_SECTIONS, { sentinelId });
  const open = (key) => {
    onSelect(key);
    const { pathname, search, hash } = window.location;
    if (hash) window.history.replaceState(window.history.state, '', pathname + search);
    requestAnimationFrame(() => scrollToId('case-tabs', { updateHash: false }));
  };
  return (
    <div className={`case-bar ${pastSentinel ? 'is-visible' : ''}`} aria-hidden={!pastSentinel || undefined}>
      <div className="case-bar__inner">
        <div className="case-bar__identity">
          <span className="case-bar__id">Case <code className="mono">{shortId(record.assessment_id)}</code></span>
          <DecisionPill decision={record.decision} />
          <span className="case-bar__pd ds-num">{formatPct(record.calibrated_pd)} <span className="muted">PD</span></span>
        </div>
        <nav className="case-bar__nav" aria-label="Case sections">
          {CASE_TABS.map(([key, label]) => (
            <button
              key={key}
              type="button"
              onClick={() => open(key)}
              className={`case-bar__link ${tab === key ? 'is-active' : ''}`}
              aria-current={tab === key ? 'true' : undefined}
              tabIndex={pastSentinel ? 0 : -1}
            >
              {label}
            </button>
          ))}
        </nav>
      </div>
    </div>
  );
}
