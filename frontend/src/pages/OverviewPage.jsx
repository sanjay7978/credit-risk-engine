import { Link, useNavigate } from 'react-router-dom';

import PageHeader from '../app/PageHeader';
import Button from '../design/components/Button';
import Card from '../design/components/Card';
import DecisionPill from '../design/components/DecisionPill';
import EmptyState from '../design/components/EmptyState';
import Icon from '../design/components/Icon';
import InlineAlert from '../design/components/InlineAlert';
import SectionHeading from '../design/components/SectionHeading';
import Skeleton from '../design/components/Skeleton';
import StatTile from '../design/components/StatTile';
import { useSpotlight } from '../design/hooks/usePointerEffects';
import { useDecisionCounts, useRecentCases, useReviewSummary, useServedPolicy } from '../lib/hooks';
import HardRules from './case/HardRules';
import { formatPct, formatThreshold } from '../lib/format';
import { DECISIONS } from '../lib/policy';
import { formatDateTimeCompact, shortId } from '../lib/time';

function DecisionTiles({ counts }) {
  if (counts.status === 'error') {
    return (
      <InlineAlert tone="error" title={counts.error?.status === 503 ? 'Audit ledger unavailable' : 'Counts unavailable'}>
        {counts.error?.message}
      </InlineAlert>
    );
  }
  const values = counts.status === 'ready' ? counts.counts : null;
  const total = values ? Object.values(values).reduce((a, b) => a + b, 0) : 0;
  return (
    <div className="overview-tiles">
      <StatTile label="Recorded cases" value={values ? total.toLocaleString('en-US') : null} loading={!values} caption="All assessments in the ledger" tone="neutral" />
      {Object.entries(DECISIONS).map(([decision, meta]) => (
        <StatTile
          key={decision}
          label={meta.label}
          tone={meta.tone}
          loading={!values}
          value={values ? values[decision].toLocaleString('en-US') : null}
          caption={values && total ? `${((values[decision] / total) * 100).toFixed(0)}% of recorded decisions` : undefined}
        />
      ))}
    </div>
  );
}

function RecentCases({ recent }) {
  const navigate = useNavigate();
  if (recent.status === 'error') {
    return <InlineAlert tone="error" title="Recent cases unavailable">{recent.error?.message}</InlineAlert>;
  }
  if (recent.status === 'ready' && recent.data.items.length === 0) {
    return (
      <EmptyState title="No cases recorded yet" action={<Button size="sm" variant="primary" onClick={() => navigate('/assess')}>Run the first assessment</Button>}>
        Assessments appear here as soon as they are written to the audit ledger.
      </EmptyState>
    );
  }
  return (
    <div className="ds-table-card">
      <table className="ds-table">
        <caption className="ds-visually-hidden">Most recent recorded cases</caption>
        <thead>
          <tr>
            <th scope="col">Case</th>
            <th scope="col">Recorded</th>
            <th scope="col" className="is-num">Calibrated PD</th>
            <th scope="col">Decision</th>
          </tr>
        </thead>
        <tbody>
          {recent.status === 'loading'
            ? Array.from({ length: 5 }, (_, i) => (
              <tr key={i}>{[64, 96, 52, 92].map((w, j) => <td key={j}><Skeleton width={w} height={10} /></td>)}</tr>
            ))
            : recent.data.items.map((item) => (
              <tr key={item.assessment_id} className="ledger-row" onClick={() => navigate(`/cases/${item.assessment_id}`)}>
                <th scope="row">
                  <Link to={`/cases/${item.assessment_id}`} className="ledger-link" onClick={(e) => e.stopPropagation()}>
                    <code className="mono">{shortId(item.assessment_id)}</code>
                  </Link>
                </th>
                <td className="ds-num muted-cell">{formatDateTimeCompact(item.created_at) ?? '—'}</td>
                <td className="is-num ledger-pd">{formatPct(item.calibrated_pd)}</td>
                <td><DecisionPill decision={item.decision} /></td>
              </tr>
            ))}
        </tbody>
      </table>
    </div>
  );
}

function ReviewCard({ summary }) {
  const s = summary.status === 'ready' ? summary.data : null;
  return (
    <Card
      as="section"
      aria-label="Underwriter decisions"
      eyebrow="Review queue"
      title="Underwriter decisions"
      actions={<Link to="/review" className="link-button">Open queue</Link>}
    >
      {summary.status === 'error' && <InlineAlert tone="info" title="Review summary unavailable">{summary.error.message}</InlineAlert>}
      {summary.status === 'loading' && <Skeleton lines={3} height={10} />}
      {s && (
        <dl className="kv">
          <div className="kv__row"><dt>Waiting for review</dt><dd className="ds-num">{s.pending.toLocaleString('en-US')}</dd></div>
          <div className="kv__row"><dt>Resolved</dt><dd className="ds-num">{(s.resolved.APPROVE + s.resolved.REJECT).toLocaleString('en-US')}</dd></div>
          <div className="kv__row"><dt>Override rate</dt><dd className="ds-num">{s.override_rate === null ? '—' : formatPct(s.override_rate, 1)}</dd></div>
        </dl>
      )}
    </Card>
  );
}

function PolicyCard({ served }) {
  return (
    <Card as="section" eyebrow="Decision policy" title="Thresholds in force" subtitle="As served by the engine.">
      {served.status === 'loading' && <Skeleton lines={3} height={10} />}
      {served.status === 'error' && <InlineAlert tone="info" title="Engine unavailable">{served.error.message}</InlineAlert>}
      {served.status === 'ready' && (
        <dl className="kv">
          <div className="kv__row"><dt>Policy</dt><dd><code className="mono">{served.policy.policy_version}</code></dd></div>
          <div className="kv__row"><dt>Approve</dt><dd className="ds-num">PD &lt; {formatThreshold(served.policy.thresholds.approve_threshold)}</dd></div>
          <div className="kv__row"><dt>Manual review</dt><dd className="ds-num">{formatThreshold(served.policy.thresholds.approve_threshold)} ≤ PD &lt; {formatThreshold(served.policy.thresholds.review_threshold)}</dd></div>
          <div className="kv__row"><dt>Reject</dt><dd className="ds-num">PD ≥ {formatThreshold(served.policy.thresholds.review_threshold)}</dd></div>
        </dl>
      )}
      {served.status === 'ready' && <HardRules rules={served.policy.hard_rules} />}
      <p className="card-note">Illustrative project settings, not an approved credit policy.</p>
    </Card>
  );
}

function ActionCard({ to, icon, title, text }) {
  const spot = useSpotlight();
  return (
    <Link to={to} className="action-card ds-card ds-card--interactive ds-spotlight" {...spot}>
      <span className="action-card__icon" aria-hidden="true"><Icon name={icon} size={18} /></span>
      <span className="action-card__title">{title}</span>
      <span className="action-card__text">{text}</span>
    </Link>
  );
}

export default function OverviewPage() {
  const counts = useDecisionCounts();
  const recent = useRecentCases(8);
  const served = useServedPolicy();
  const reviews = useReviewSummary();
  return (
    <div className="page">
      <PageHeader
        title="Overview"
        description="The state of the workbench: what has been recorded, what the policy is, and where to go next."
      />

      <section aria-labelledby="ledger-title" className="overview-section">
        <SectionHeading id="ledger-title" eyebrow="Audit ledger" title="Recorded decisions" actions={<Link to="/cases" className="link-button">All cases</Link>} />
        <DecisionTiles counts={counts} />
      </section>

      <div className="overview-grid">
        <section aria-labelledby="recent-title" className="overview-section">
          <SectionHeading id="recent-title" eyebrow="Latest" title="Recent cases" description="The eight most recent assessments, newest first." />
          <RecentCases recent={recent} />
        </section>
        <div className="overview-side">
          <ReviewCard summary={reviews} />
          <PolicyCard served={served} />
          <nav className="overview-actions" aria-label="Quick actions">
            <ActionCard to="/tour" icon="info" title="Take the tour" text="Two minutes through one declined case, from decision to letter." />
            <ActionCard to="/assess" icon="plus" title="New assessment" text="Score an application and record the decision." />
            <ActionCard to="/cases" icon="list" title="Browse cases" text="Filter the ledger and open any recorded case." />
            <ActionCard to="/model" icon="layers" title="Model & system" text="Champion bundle, artifact hashes and a readiness check." />
          </nav>
        </div>
      </div>
    </div>
  );
}
