import { useEffect, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';

import { getHistory, getRecentReviews } from '../api/client';
import PageHeader from '../app/PageHeader';
import Button from '../design/components/Button';
import DecisionPill from '../design/components/DecisionPill';
import EmptyState from '../design/components/EmptyState';
import InlineAlert from '../design/components/InlineAlert';
import SectionHeading from '../design/components/SectionHeading';
import Skeleton from '../design/components/Skeleton';
import StatTile from '../design/components/StatTile';
import StatusBadge from '../design/components/StatusBadge';
import PdMeter from '../design/viz/PdMeter';
import { formatPct } from '../lib/format';
import { useReviewSummary, useServedPolicy } from '../lib/hooks';
import { oodMeta } from '../lib/ood';
import { recallPolicy } from '../lib/policyCache';
import { outcomeMeta } from '../lib/review';
import { formatDateTimeCompact, shortId } from '../lib/time';

const PAGE_SIZE = 25;

function useQueuePage(page, reloadKey, ambiguousOnly) {
  const [state, setState] = useState({ key: null });
  const key = `${page}|${reloadKey}|${ambiguousOnly}`;
  useEffect(() => {
    const controller = new AbortController();
    getHistory({ reviewStatus: 'pending', sort: 'oldest', limit: PAGE_SIZE, offset: (page - 1) * PAGE_SIZE, ambiguous: ambiguousOnly }, { signal: controller.signal })
      .then((data) => setState({ key, status: 'ready', data }))
      .catch((error) => {
        if (error?.name !== 'AbortError') setState({ key, status: 'error', error });
      });
    return () => controller.abort();
  }, [page, key, ambiguousOnly]);
  return state.key === key ? state : { status: 'loading' };
}

function useRecentReviews(reloadKey) {
  const [state, setState] = useState({ reloadKey: null });
  useEffect(() => {
    const controller = new AbortController();
    getRecentReviews({ limit: 8 }, { signal: controller.signal })
      .then((data) => setState({ reloadKey, status: 'ready', data }))
      .catch((error) => {
        if (error?.name !== 'AbortError') setState({ reloadKey, status: 'error', error });
      });
    return () => controller.abort();
  }, [reloadKey]);
  return state.reloadKey === reloadKey ? state : { status: 'loading' };
}

function SummaryTiles({ summary }) {
  if (summary.status === 'error') {
    return <InlineAlert tone="error" title={summary.error?.status === 503 ? 'Audit ledger unavailable' : 'Review summary unavailable'}>{summary.error?.message}</InlineAlert>;
  }
  const s = summary.status === 'ready' ? summary.data : null;
  const overrides = s ? s.overrides.low_side + s.overrides.high_side : 0;
  return (
    <div className="overview-tiles">
      <StatTile label="Waiting for review" tone="review" loading={!s} value={s?.pending.toLocaleString('en-US')} caption={s ? `of ${s.manual_review_total.toLocaleString('en-US')} manual-review cases` : undefined} />
      <StatTile label="Resolved by underwriters" loading={!s} value={s ? (s.resolved.APPROVE + s.resolved.REJECT).toLocaleString('en-US') : null} caption={s ? `${s.resolved.APPROVE} approved · ${s.resolved.REJECT} rejected` : undefined} />
      <StatTile label="Overrides" loading={!s} value={s ? overrides.toLocaleString('en-US') : null} caption={s ? `${s.overrides.low_side} low-side · ${s.overrides.high_side} high-side` : undefined} />
      <StatTile
        label="Override rate"
        loading={!s}
        value={s ? (s.override_rate === null ? '—' : formatPct(s.override_rate, 1)) : null}
        caption={s ? `of ${s.automatic_decisions_total.toLocaleString('en-US')} automatic policy decisions` : undefined}
      />
    </div>
  );
}

function OodCell({ severity }) {
  const meta = oodMeta(severity);
  if (!meta) return <span className="muted">Not checked</span>;
  return <StatusBadge status={meta.status}>{meta.short}</StatusBadge>;
}

function StabilityCell({ ambiguous }) {
  return ambiguous ? <StatusBadge status="warn">Near a threshold</StatusBadge> : <span className="muted">—</span>;
}

function Queue({ queue, page, onPage, ambiguousOnly }) {
  const navigate = useNavigate();
  if (queue.status === 'error') {
    return <InlineAlert tone="error" title={queue.error.status === 503 ? 'Audit ledger unavailable' : 'Could not load the queue'}>{queue.error.message}</InlineAlert>;
  }
  if (queue.status === 'ready' && queue.data.total_count === 0) {
    return ambiguousOnly
      ? <EmptyState title="No band-ambiguous cases are waiting">None of the cases waiting for review has a PD range that crosses a policy threshold.</EmptyState>
      : <EmptyState title="The queue is clear">Every manual-review case has an underwriter decision.</EmptyState>;
  }
  const total = queue.status === 'ready' ? queue.data.total_count : 0;
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  return (
    <div className="ds-table-card">
      <table className="ds-table" aria-busy={queue.status === 'loading' || undefined}>
        <caption className="ds-visually-hidden">Cases waiting for review, oldest first</caption>
        <thead>
          <tr>
            <th scope="col">Case</th>
            <th scope="col">Recorded</th>
            <th scope="col" className="is-num">Calibrated PD</th>
            <th scope="col">Data check</th>
            <th scope="col">Stability</th>
            <th scope="col"><span className="ds-visually-hidden">Action</span></th>
          </tr>
        </thead>
        <tbody>
          {queue.status === 'loading'
            ? Array.from({ length: 4 }, (_, i) => <tr key={i}>{[64, 96, 90, 72, 80, 56].map((w, j) => <td key={j}><Skeleton width={w} height={10} /></td>)}</tr>)
            : queue.data.items.map((item) => (
              <tr key={item.assessment_id} className="ledger-row" onClick={() => navigate(`/cases/${item.assessment_id}`)}>
                <th scope="row">
                  <Link to={`/cases/${item.assessment_id}`} className="ledger-link" onClick={(e) => e.stopPropagation()}>
                    <code className="mono">{shortId(item.assessment_id)}</code>
                  </Link>
                </th>
                <td className="ds-num muted-cell">{formatDateTimeCompact(item.created_at) ?? '—'}</td>
                <td className="is-num ledger-pd">
                  <span className="ledger-pd__value">{formatPct(item.calibrated_pd)}</span>
                  <span className="hide-sm"><PdMeter pd={item.calibrated_pd} thresholds={recallPolicy(item.policy_version)?.thresholds ?? null} /></span>
                </td>
                <td><OodCell severity={item.ood_severity} /></td>
                <td><StabilityCell ambiguous={item.ambiguous} /></td>
                <td className="is-num"><Link to={`/cases/${item.assessment_id}#review`} className="link-button" onClick={(e) => e.stopPropagation()}>Review</Link></td>
              </tr>
            ))}
        </tbody>
      </table>
      {queue.status === 'ready' && total > PAGE_SIZE && (
        <nav className="pager" aria-label="Queue pages">
          <span className="pager__range ds-num">{(page - 1) * PAGE_SIZE + 1}–{Math.min(page * PAGE_SIZE, total)} of {total.toLocaleString('en-US')}</span>
          <div className="pager__buttons">
            <Button size="sm" variant="secondary" icon="chevronLeft" disabled={page <= 1} onClick={() => onPage(page - 1)}>Previous</Button>
            <Button size="sm" variant="secondary" disabled={page >= pages} onClick={() => onPage(page + 1)}>Next</Button>
          </div>
        </nav>
      )}
    </div>
  );
}

function RecentReviews({ recent }) {
  if (recent.status === 'error') return <InlineAlert tone="error" title="Recent reviews unavailable">{recent.error.message}</InlineAlert>;
  if (recent.status === 'ready' && recent.data.length === 0) {
    return <EmptyState title="No reviews recorded yet">Decisions appear here as soon as an underwriter records one on a case.</EmptyState>;
  }
  return (
    <div className="ds-table-card">
      <table className="ds-table">
        <caption className="ds-visually-hidden">Most recent reviewer decisions</caption>
        <thead>
          <tr>
            <th scope="col">Case</th>
            <th scope="col">Reviewed</th>
            <th scope="col">Policy</th>
            <th scope="col">Final</th>
            <th scope="col">Outcome</th>
            <th scope="col" className="hide-sm">Reviewer</th>
          </tr>
        </thead>
        <tbody>
          {recent.status === 'loading'
            ? Array.from({ length: 3 }, (_, i) => <tr key={i}>{[64, 96, 90, 80, 96, 80].map((w, j) => <td key={j}><Skeleton width={w} height={10} /></td>)}</tr>)
            : recent.data.map((r) => (
              <tr key={r.review_id}>
                <th scope="row"><Link to={`/cases/${r.assessment_id}`} className="ledger-link"><code className="mono">{shortId(r.assessment_id)}</code></Link></th>
                <td className="ds-num muted-cell">{formatDateTimeCompact(r.created_at) ?? '—'}</td>
                <td><DecisionPill decision={r.model_decision} size="sm" /></td>
                <td><DecisionPill decision={r.final_decision} size="sm" /></td>
                <td><StatusBadge status={outcomeMeta(r.outcome_type).status}>{outcomeMeta(r.outcome_type).label}</StatusBadge></td>
                <td className="hide-sm muted-cell">{r.reviewer}</td>
              </tr>
            ))}
        </tbody>
      </table>
    </div>
  );
}

export default function ReviewQueuePage() {
  const [params, setParams] = useSearchParams();
  const page = Math.max(1, Number.parseInt(params.get('page') ?? '1', 10) || 1);
  const [reloadKey, setReloadKey] = useState(0);
  const summary = useReviewSummary(reloadKey);
  const ambiguousOnly = params.get('ambiguous') === '1';
  const queue = useQueuePage(page, reloadKey, ambiguousOnly);
  const recent = useRecentReviews(reloadKey);
  // Caches the served thresholds so PD meters can draw bands for the matching policy version.
  useServedPolicy();

  const toggleAmbiguous = () => {
    const next = new URLSearchParams(params);
    if (ambiguousOnly) next.delete('ambiguous');
    else next.set('ambiguous', '1');
    next.delete('page');
    setParams(next);
  };

  const goToPage = (p) => {
    const next = new URLSearchParams(params);
    if (p > 1) next.set('page', String(p));
    else next.delete('page');
    setParams(next);
  };

  return (
    <div className="page">
      <PageHeader
        title="Review queue"
        description="Manual-review cases waiting for an underwriter, oldest first, and the decisions reviewers have recorded."
        actions={<Button size="sm" variant="ghost" icon="refresh" onClick={() => setReloadKey((k) => k + 1)}>Refresh</Button>}
      />
      <section aria-labelledby="review-summary-title" className="overview-section">
        <SectionHeading id="review-summary-title" eyebrow="Workload" title="Reviews at a glance" />
        <SummaryTiles summary={summary} />
      </section>
      <section aria-labelledby="queue-title" className="overview-section">
        <SectionHeading id="queue-title" eyebrow="Queue" title="Waiting for review" description="Open a case to record the final decision, a reason and a note." />
        <div className="queue-filter">
          <Button size="sm" variant={ambiguousOnly ? 'primary' : 'secondary'} aria-pressed={ambiguousOnly} onClick={toggleAmbiguous}>
            Near a policy threshold only
          </Button>
          <span className="muted queue-filter__note">Cases whose PD range, from small errors in the amounts and the calibration, reaches another band.</span>
        </div>
        <Queue queue={queue} page={page} onPage={goToPage} ambiguousOnly={ambiguousOnly} />
      </section>
      <section aria-labelledby="recent-reviews-title" className="overview-section">
        <SectionHeading id="recent-reviews-title" eyebrow="Audit" title="Recently reviewed" description="Each decision sits beside the model’s recorded assessment, which is never changed." />
        <RecentReviews recent={recent} />
      </section>
    </div>
  );
}
