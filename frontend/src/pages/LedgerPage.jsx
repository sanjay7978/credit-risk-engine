import { useEffect, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';

import { getHistory } from '../api/client';
import PageHeader from '../app/PageHeader';
import Button from '../design/components/Button';
import DecisionPill from '../design/components/DecisionPill';
import EmptyState from '../design/components/EmptyState';
import InlineAlert from '../design/components/InlineAlert';
import SegmentedControl from '../design/components/SegmentedControl';
import Skeleton from '../design/components/Skeleton';
import { formatPct } from '../lib/format';
import StatTile from '../design/components/StatTile';
import StatusBadge from '../design/components/StatusBadge';
import TermNote from '../design/components/TermNote';
import PdHistogram from '../design/viz/PdHistogram';
import PdMeter from '../design/viz/PdMeter';
import { useDecisionCounts, useServedPolicy } from '../lib/hooks';
import { recallPolicy } from '../lib/policyCache';
import { DECISIONS, sharedPolicyVersion } from '../lib/policy';
import { outcomeMeta } from '../lib/review';
import { formatDateTimeCompact, shortId } from '../lib/time';

const PAGE_SIZE = 25;
const FILTERS = [
  { value: '', label: 'All' },
  { value: 'APPROVE', label: 'Approve' },
  { value: 'MANUAL_REVIEW', label: 'Review' },
  { value: 'REJECT', label: 'Reject' },
];

function useLedgerPage(decision, page, reloadKey) {
  const [state, setState] = useState({ status: 'loading' });
  const requestKey = `${decision}|${page}|${reloadKey}`;
  useEffect(() => {
    const controller = new AbortController();
    getHistory({ decision, limit: PAGE_SIZE, offset: (page - 1) * PAGE_SIZE }, { signal: controller.signal })
      .then((data) => setState({ status: 'ready', key: requestKey, data }))
      .catch((error) => {
        if (error?.name !== 'AbortError') setState({ status: 'error', key: requestKey, error });
      });
    return () => controller.abort();
  }, [decision, page, requestKey]);
  return state.key === requestKey ? state : { status: 'loading' };
}


/** Underwriter decision for the row: waiting, the final decision with its outcome, or none needed. */
function ReviewCell({ item }) {
  if (item.review_final_decision) {
    const outcome = outcomeMeta(item.review_outcome_type);
    return <span className="ledger-review">{item.review_final_decision === 'APPROVE' ? 'Approved' : 'Rejected'} <span className="muted">· {outcome.label}</span></span>;
  }
  if (item.decision === 'MANUAL_REVIEW') return <StatusBadge status="pending">Waiting</StatusBadge>;
  return <span className="muted">—</span>;
}

function DecisionTiles({ counts }) {
  const values = counts.status === 'ready' ? counts.counts : null;
  if (counts.status === 'error') return null;
  const total = values ? Object.values(values).reduce((a, b) => a + b, 0) : 0;
  return (
    <div className="ledger-tiles">
      {Object.entries(DECISIONS).map(([decision, meta]) => (
        <StatTile
          key={decision}
          label={meta.label}
          tone={meta.tone}
          loading={!values}
          value={values ? values[decision].toLocaleString('en-US') : null}
          caption={values && total ? `${((values[decision] / total) * 100).toFixed(0)}% of ${total.toLocaleString('en-US')} recorded` : undefined}
        />
      ))}
    </div>
  );
}

/** Histogram of the displayed page, with threshold lines only for a single known policy version. */
function PageDistribution({ items }) {
  if (items.length === 0) return null;
  const version = sharedPolicyVersion(items);
  const policy = version ? recallPolicy(version) : null;
  let note = null;
  if (!version) note = 'Cases on this page were decided under different policy versions; thresholds not shown.';
  else if (!policy) note = `Thresholds for ${version} have not been returned by the engine in this session; not shown.`;
  return (
    <div className="ledger-histo ds-card">
      <div className="ds-card__body">
        <PdHistogram
          items={items}
          title={`PD distribution of the ${items.length} case${items.length === 1 ? '' : 's'} on this page`}
          thresholds={policy?.thresholds ?? null}
          policyVersion={policy ? version : null}
          note={note}
        />
      </div>
    </div>
  );
}

export default function LedgerPage() {
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const decision = FILTERS.some((f) => f.value === params.get('decision')) ? params.get('decision') : '';
  const page = Math.max(1, Number.parseInt(params.get('page') ?? '1', 10) || 1);
  const [reloadKey, setReloadKey] = useState(0);
  const ledger = useLedgerPage(decision, page, reloadKey);
  const counts = useDecisionCounts(reloadKey);
  // Reads the served policy (GET /policy), which caches thresholds by
  // version. Charts then use thresholds only for a case's own recorded version.
  useServedPolicy();

  const setFilter = (value) => {
    const next = new URLSearchParams(params);
    if (value) next.set('decision', value);
    else next.delete('decision');
    next.delete('page');
    setParams(next);
  };
  const goToPage = (p) => {
    const next = new URLSearchParams(params);
    if (p > 1) next.set('page', String(p));
    else next.delete('page');
    setParams(next);
  };

  const total = ledger.status === 'ready' ? ledger.data.total_count : 0;
  const items = ledger.status === 'ready' ? ledger.data.items : [];
  const first = (page - 1) * PAGE_SIZE + 1;
  const last = Math.min(page * PAGE_SIZE, total);
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return (
    <div className="page">
      <PageHeader
        title="Cases"
        description="Every assessment written to the audit ledger, newest first."
        actions={<Button variant="primary" icon="plus" onClick={() => navigate('/assess')}>New assessment</Button>}
      />

      <TermNote terms={['PD']} />

      <DecisionTiles counts={counts} />

      <div className="ledger-toolbar">
        <SegmentedControl size="sm" label="Filter by decision" value={decision} onChange={setFilter} options={FILTERS} />
        <Button size="sm" variant="ghost" icon="refresh" onClick={() => setReloadKey((k) => k + 1)}>Refresh</Button>
      </div>

      {ledger.status === 'error' && (
        <InlineAlert
          tone="error"
          title={ledger.error.status === 503 ? 'Audit ledger unavailable' : ledger.error.unreachable ? "Can't reach the decision engine" : 'Could not load cases'}
          action={<Button size="sm" onClick={() => setReloadKey((k) => k + 1)}>Retry</Button>}
        >
          {ledger.error.status === 503 ? 'The database did not respond. No cases can be listed until it is available.' : ledger.error.message}
        </InlineAlert>
      )}

      {ledger.status === 'ready' && total === 0 && (
        decision ? (
          <EmptyState title={`No ${DECISIONS[decision].label.toLowerCase()} cases`} action={<Button size="sm" onClick={() => setFilter('')}>Show all cases</Button>}>
            Nothing recorded with this decision yet.
          </EmptyState>
        ) : (
          <EmptyState title="No cases recorded yet" action={<Button variant="primary" size="sm" onClick={() => navigate('/assess')}>Run the first assessment</Button>}>
            Assessments appear here as soon as they are written to the audit ledger.
          </EmptyState>
        )
      )}

      {ledger.status === 'ready' && total > 0 && items.length === 0 && (
        <EmptyState title={`Page ${page} is past the end`} action={<Button size="sm" onClick={() => goToPage(1)}>Go to first page</Button>}>
          There are {total.toLocaleString('en-US')} matching cases ({pages} {pages === 1 ? 'page' : 'pages'}).
        </EmptyState>
      )}

      {(ledger.status === 'loading' || (ledger.status === 'ready' && items.length > 0)) && (
        <>
        {ledger.status === 'ready' && <PageDistribution items={items} />}
        <div className="ds-table-card">
          <table className="ds-table ledger-table" aria-busy={ledger.status === 'loading' || undefined}>
            <caption className="ds-visually-hidden">Recorded assessments</caption>
            <thead>
              <tr>
                <th scope="col">Case</th>
                <th scope="col">Recorded</th>
                <th scope="col" className="is-num">Calibrated PD</th>
                <th scope="col">Decision</th>
                <th scope="col" className="hide-sm">Review</th>
                <th scope="col" className="hide-sm">Policy</th>
                <th scope="col" className="hide-md">Model bundle</th>
              </tr>
            </thead>
            <tbody>
              {ledger.status === 'loading'
                ? Array.from({ length: 6 }, (_, i) => (
                  <tr key={i}>
                    {[64, 110, 56, 96, 80, 120, 110].map((w, j) => (
                      <td key={j} className={j === 6 ? 'hide-md' : j >= 4 ? 'hide-sm' : undefined}><Skeleton width={w} height={10} /></td>
                    ))}
                  </tr>
                ))
                : items.map((item) => (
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
                    <td><DecisionPill decision={item.decision} /></td>
                    <td className="hide-sm"><ReviewCell item={item} /></td>
                    <td className="hide-sm"><code className="mono muted-cell">{item.policy_version}</code></td>
                    <td className="hide-md"><code className="mono muted-cell">{item.bundle_id ?? '—'}</code></td>
                  </tr>
                ))}
            </tbody>
          </table>
          {ledger.status === 'ready' && (
            <nav className="pager" aria-label="Pagination">
              <span className="pager__range ds-num">{first}–{last} of {total.toLocaleString('en-US')}</span>
              <div className="pager__buttons">
                <Button size="sm" variant="secondary" icon="chevronLeft" disabled={page <= 1} onClick={() => goToPage(page - 1)}>Previous</Button>
                <Button size="sm" variant="secondary" disabled={page >= pages} onClick={() => goToPage(page + 1)}>Next</Button>
              </div>
            </nav>
          )}
        </div>
        </>
      )}
    </div>
  );
}
