import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';

import { getShadowSummary } from '../api/client';
import PageHeader from '../app/PageHeader';
import Button from '../design/components/Button';
import Card from '../design/components/Card';
import DecisionPill from '../design/components/DecisionPill';
import InlineAlert from '../design/components/InlineAlert';
import SegmentedControl from '../design/components/SegmentedControl';
import Skeleton from '../design/components/Skeleton';
import StatTile from '../design/components/StatTile';
import StatusBadge from '../design/components/StatusBadge';
import TermNote from '../design/components/TermNote';
import { formatPct, formatPpDelta, shortHash } from '../lib/format';
import { decisionMeta } from '../lib/policy';
import { formatDateTimeCompact, shortId } from '../lib/time';

const WINDOWS = [
  { value: '100', label: 'Last 100' },
  { value: '1000', label: 'Last 1,000' },
  { value: '5000', label: 'Last 5,000' },
];

const DECISIONS = ['APPROVE', 'MANUAL_REVIEW', 'REJECT'];

// [key, label, higher is better, digits]
const METRICS = [
  ['roc_auc', 'ROC-AUC', true, 3],
  ['pr_auc', 'PR-AUC', true, 3],
  ['ks', 'KS statistic', true, 3],
  ['brier', 'Brier score', false, 4],
  ['ece', 'Calibration error (ECE)', false, 4],
];

const COLUMNS = [
  ['champion_v1', 'Champion v1'],
  ['challenger_v2_with_history', 'Challenger, with history'],
  ['challenger_v2_history_not_provided', 'Challenger, no history'],
];

function useShadowSummary(size, reloadKey) {
  const [state, setState] = useState({ key: null });
  const key = `${size}|${reloadKey}`;
  useEffect(() => {
    const controller = new AbortController();
    getShadowSummary({ window: size }, { signal: controller.signal })
      .then((data) => setState({ key, status: 'ready', data }))
      .catch((error) => {
        if (error?.name !== 'AbortError') setState({ key, status: 'error', error });
      });
    return () => controller.abort();
  }, [size, key]);
  return state.key === key ? state : { status: 'loading' };
}

/** Why the better-scoring model isn't deciding: the README's stated condition, with the served metrics. */
function WhyNotServing({ metrics }) {
  const [champion, challenger, noHistory] = COLUMNS.map(([key]) => metrics?.[key]?.roc_auc);
  if ([champion, challenger, noHistory].some((v) => v == null)) return null;
  return (
    <Card as="section" aria-label="Why the challenger is not serving" eyebrow="In plain words" title="Why the challenger isn’t making decisions yet">
      <p className="plain-text">
        On past applications neither model had seen, the challenger ranked risk better: AUC {challenger.toFixed(3)}, against {champion.toFixed(3)} for the champion.
        It stays in shadow, scoring every case without deciding any, until its agreement on live cases and real repayment outcomes support a switch.
        Its lead also depends on having the applicant’s credit history: without it, its AUC is {noHistory.toFixed(3)}, about the same as the champion.
      </p>
      <TermNote terms={['AUC']} />
    </Card>
  );
}

function Tiles({ data }) {
  const metrics = data?.offline?.metrics;
  const live = data?.live;
  const auc = metrics ? [metrics.champion_v1?.roc_auc, metrics.challenger_v2_with_history?.roc_auc] : null;
  return (
    <div className="overview-tiles">
      <StatTile
        label="Test ROC-AUC"
        loading={!data}
        value={auc?.[1] != null ? auc[1].toFixed(3) : data ? '—' : null}
        caption={auc?.[0] != null ? `Champion ${auc[0].toFixed(3)} · same held-out test set` : undefined}
        tone={auc && auc[1] > auc[0] ? 'approve' : undefined}
      />
      <StatTile
        label="Live decision agreement"
        loading={!data}
        value={live?.agreement_rate != null ? formatPct(live.agreement_rate, 1) : data ? '—' : null}
        caption={live ? `${live.scored.toLocaleString('en-US')} shadow-scored cases` : data ? 'No shadow scores yet' : undefined}
      />
      <StatTile
        label="Sent with credit history"
        loading={!data}
        value={live?.history_provided_share != null ? formatPct(live.history_provided_share, 0) : data ? '—' : null}
        caption={live?.scored ? 'Of shadow-scored cases' : undefined}
      />
      <StatTile
        label="Shadow latency (p50)"
        loading={!data}
        value={live?.latency_ms ? `${live.latency_ms.p50.toFixed(0)} ms` : data ? '—' : null}
        caption={live?.latency_ms ? `p95 ${live.latency_ms.p95.toFixed(0)} ms, after the response is decided` : undefined}
      />
    </div>
  );
}

function best(values, higherIsBetter) {
  const present = values.filter((v) => v != null);
  if (present.length < 2) return null;
  return higherIsBetter ? Math.max(...present) : Math.min(...present);
}

function OfflineComparison({ metrics }) {
  if (!metrics) {
    return (
      <Card as="section" aria-label="Held-out test comparison" eyebrow="Offline evidence" title="Held-out test comparison">
        <p className="muted">No evaluation metrics ship with this challenger bundle.</p>
      </Card>
    );
  }
  const subgroup = metrics.subgroup_with_bureau_history;
  return (
    <Card
      as="section"
      aria-label="Held-out test comparison"
      eyebrow="Offline evidence"
      title="Held-out test comparison"
      subtitle={metrics.test_split ? `Test split: ${metrics.test_split}.` : 'Both models were scored on the same held-out applications.'}
      footer="“No history” scores the same applications with the history fields removed, which is how the challenger behaves when an application arrives without them. The best value in each row is highlighted."
    >
      <div className="monitor-table-wrap">
        <table className="ds-table compare-table">
          <caption className="ds-visually-hidden">Test metrics by model</caption>
          <thead>
            <tr>
              <th scope="col">Metric</th>
              {COLUMNS.map(([key, label]) => <th key={key} scope="col" className="is-num">{label}</th>)}
            </tr>
          </thead>
          <tbody>
            {METRICS.map(([key, label, higher, digits]) => {
              const values = COLUMNS.map(([col]) => metrics[col]?.[key] ?? null);
              const top = best(values, higher);
              return (
                <tr key={key}>
                  <th scope="row">{label}</th>
                  {values.map((v, i) => (
                    <td key={COLUMNS[i][0]} className={`is-num ds-num${v != null && v === top ? ' is-better' : ''}`}>{v == null ? '—' : v.toFixed(digits)}</td>
                  ))}
                </tr>
              );
            })}
            <tr>
              <th scope="row">Mean PD vs observed</th>
              {COLUMNS.map(([col]) => (
                <td key={col} className="is-num ds-num">
                  {metrics[col] ? `${formatPct(metrics[col].mean_pd, 2)} / ${formatPct(metrics[col].observed_rate, 2)}` : '—'}
                </td>
              ))}
            </tr>
          </tbody>
        </table>
      </div>
      {subgroup && (
        <p className="card-note">
          On the {subgroup.challenger_v2.rows.toLocaleString('en-US')} test applicants with a credit-bureau record, ROC-AUC is{' '}
          {subgroup.champion_v1.roc_auc.toFixed(3)} for the champion and {subgroup.challenger_v2.roc_auc.toFixed(3)} for the challenger.
        </p>
      )}
    </Card>
  );
}

function AgreementMatrix({ live }) {
  const matrix = live.decision_matrix;
  return (
    <Card
      as="section"
      aria-label="Live agreement"
      eyebrow="Live shadow"
      title="Where the two models agree"
      subtitle="Recorded champion decisions (rows) against what the challenger would have decided (columns)."
      footer={live.pd_difference ? `Challenger minus champion PD: p10 ${formatPpDelta(live.pd_difference.p10)}, median ${formatPpDelta(live.pd_difference.p50)}, p90 ${formatPpDelta(live.pd_difference.p90)}.` : undefined}
    >
      <div className="monitor-table-wrap">
      <table className="agree-matrix">
        <caption className="ds-visually-hidden">Champion decision by challenger decision</caption>
        <thead>
          <tr>
            <th scope="col" className="agree-matrix__corner">Champion ↓ · Challenger →</th>
            {DECISIONS.map((d) => <th key={d} scope="col">{decisionMeta(d).label}</th>)}
          </tr>
        </thead>
        <tbody>
          {DECISIONS.map((row) => (
            <tr key={row}>
              <th scope="row">{decisionMeta(row).label}</th>
              {DECISIONS.map((col) => (
                <td key={col} className={`ds-num${row === col ? ' is-diagonal' : ''}`}>{matrix[row][col].toLocaleString('en-US')}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      </div>
      {live.mean_pd && (
        <dl className="kv kv--compact">
          <div className="kv__row"><dt>Mean PD, champion</dt><dd className="ds-num">{formatPct(live.mean_pd.champion)}</dd></div>
          <div className="kv__row"><dt>Mean PD, challenger</dt><dd className="ds-num">{formatPct(live.mean_pd.challenger)}</dd></div>
        </dl>
      )}
    </Card>
  );
}

function Disagreements({ rows }) {
  return (
    <Card as="section" aria-label="Disagreements" eyebrow="Live shadow" title="Recent disagreements" subtitle="Cases where the challenger would have decided differently. The recorded decision stands in every one.">
      {rows.length === 0 ? (
        <p className="muted">No disagreements in this window.</p>
      ) : (
        <div className="monitor-table-wrap">
          <table className="ds-table">
            <caption className="ds-visually-hidden">Recent champion and challenger disagreements</caption>
            <thead>
              <tr>
                <th scope="col">Case</th>
                <th scope="col" className="hide-sm">Recorded</th>
                <th scope="col">Champion</th>
                <th scope="col">Challenger</th>
                <th scope="col" className="hide-sm">History</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.assessment_id}>
                  <th scope="row"><Link to={`/cases/${row.assessment_id}`} className="mono">{shortId(row.assessment_id)}</Link></th>
                  <td className="hide-sm">{formatDateTimeCompact(row.created_at) ?? '—'}</td>
                  <td><DecisionPill decision={row.champion.decision} size="sm" /> <span className="ds-num">{formatPct(row.champion.pd)}</span></td>
                  <td><DecisionPill decision={row.challenger.decision} size="sm" /> <span className="ds-num">{formatPct(row.challenger.pd)}</span></td>
                  <td className="hide-sm">{row.history_provided ? 'Provided' : 'Not provided'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}

function Gates({ gates }) {
  if (!gates) {
    return (
      <Card as="section" aria-label="Promotion gates" eyebrow="Promotion gates" title="Not evaluated">
        <p className="muted">No gate results ship with this challenger bundle.</p>
      </Card>
    );
  }
  const entries = Object.entries(gates.gates ?? {});
  return (
    <Card
      as="section"
      aria-label="Promotion gates"
      eyebrow="Promotion gates"
      title={gates.all_passed ? 'All gates passed' : 'Gates not passed'}
      actions={<StatusBadge status={gates.all_passed ? 'ok' : 'error'}>{entries.filter(([, g]) => g.passed).length} of {entries.length}</StatusBadge>}
    >
      <ul className="gate-list">
        {entries.map(([name, gate]) => (
          <li key={name}>
            <span className="gate-list__name">{name.replace(/ Gate$/, '')}</span>
            <StatusBadge status={gate.passed ? 'ok' : 'error'}>{gate.passed ? 'Passed' : 'Failed'}</StatusBadge>
            {gate.reasons?.[0] && <span className="gate-list__reason">{gate.reasons[0]}</span>}
          </li>
        ))}
      </ul>
      {gates.evaluated_at && <p className="card-note">Evaluated {formatDateTimeCompact(gates.evaluated_at)} on held-out applications with their credit history.</p>}
    </Card>
  );
}

function Realized({ realized }) {
  if (!realized || realized.status !== 'ok') {
    return (
      <Card as="section" aria-label="Realized performance" eyebrow="Performance" title="Realized performance" subtitle="Compared once loans mature and their outcomes are recorded.">
        <p className="monitor-progress"><span className="ds-num">{realized?.matured ?? 0}</span> of <span className="ds-num">30</span> matured outcomes needed, with both repaid and defaulted loans</p>
        <p className="card-note">Outcomes are recorded with <code className="mono">POST /mlops/outcomes</code>.</p>
      </Card>
    );
  }
  return (
    <Card as="section" aria-label="Realized performance" eyebrow="Performance" title="Realized performance" subtitle={`${realized.matured} matured outcomes.`}>
      <dl className="kv">
        <div className="kv__row"><dt>ROC-AUC, champion</dt><dd className="ds-num">{realized.champion.roc_auc.toFixed(3)}</dd></div>
        <div className="kv__row"><dt>ROC-AUC, challenger</dt><dd className="ds-num">{realized.challenger.roc_auc.toFixed(3)}</dd></div>
        <div className="kv__row"><dt>Brier, champion</dt><dd className="ds-num">{realized.champion.brier.toFixed(4)}</dd></div>
        <div className="kv__row"><dt>Brier, challenger</dt><dd className="ds-num">{realized.challenger.brier.toFixed(4)}</dd></div>
      </dl>
    </Card>
  );
}

function ModelCard({ challenger, training }) {
  return (
    <Card as="section" aria-label="Challenger model" eyebrow="Challenger" title={<code className="mono">{challenger.bundle_id}</code>}>
      <dl className="kv">
        <div className="kv__row"><dt>Model</dt><dd><code className="mono">{challenger.model_version}</code></dd></div>
        <div className="kv__row"><dt>Feature pipeline</dt><dd><code className="mono">{challenger.feature_pipeline_version}</code></dd></div>
        <div className="kv__row"><dt>Bundle hash</dt><dd><code className="mono" title={challenger.bundle_hash}>{shortHash(challenger.bundle_hash)}</code></dd></div>
        {training && (
          <>
            <div className="kv__row"><dt>Inputs</dt><dd>{training.features} ({training.history_features?.length ?? 0} credit history)</dd></div>
            <div className="kv__row"><dt>Trees</dt><dd className="ds-num">{training.trees} at depth {training.max_depth}</dd></div>
            <div className="kv__row"><dt>Monotonic constraints</dt><dd>{training.constrained ? `${Object.keys(training.monotone_constraints ?? {}).length} inputs` : 'None'}</dd></div>
          </>
        )}
      </dl>
      {training?.constrained && (
        <p className="card-note">
          Worse repayment history can never lower the PD: late, underpaid and overdue measures may only raise it, and longer employment may only lower it.
          The constraints cost {training.constraint_cost_validation_auc.toFixed(4)} validation AUC.
        </p>
      )}
    </Card>
  );
}

function Promotion() {
  return (
    <Card as="section" aria-label="How promotion works" eyebrow="Promotion" title="How the challenger would replace the champion">
      <ol className="promote-steps">
        <li>The five promotion gates run when the challenger is trained (<code className="mono">scripts/train_challenger.py</code>), and their results ship with the bundle.</li>
        <li>Compare live shadow agreement and, once outcomes mature, realized performance on this page.</li>
        <li>Set <code className="mono">CHAMPION_BUNDLE_DIR=models/bundles/challenger-v2.0.0</code> on the API and redeploy. Every new case records the bundle that decided it.</li>
        <li>Roll back by removing the setting. Recorded cases keep their original model and hash.</li>
      </ol>
    </Card>
  );
}

export default function ChallengerPage() {
  const [size, setSize] = useState('1000');
  const [reloadKey, setReloadKey] = useState(0);
  const state = useShadowSummary(Number(size), reloadKey);
  const data = state.status === 'ready' ? state.data : null;

  return (
    <div className="page">
      <PageHeader
        title="Champion vs challenger"
        description="A credit-history model scores every assessment in shadow. It is compared with the serving champion here, and never affects a decision."
        actions={
          <div className="monitor-actions">
            <SegmentedControl size="sm" label="Cases to compare" value={size} onChange={setSize} options={WINDOWS} />
            <Button size="sm" variant="ghost" icon="refresh" onClick={() => setReloadKey((k) => k + 1)}>Refresh</Button>
          </div>
        }
      />

      {state.status === 'error' ? (
        <InlineAlert tone="error" title={state.error.status === 503 ? 'Comparison unavailable' : 'Could not load the comparison'} action={<Button size="sm" onClick={() => setReloadKey((k) => k + 1)}>Retry</Button>}>
          {state.error.message}
        </InlineAlert>
      ) : data?.status === 'no_challenger' ? (
        <InlineAlert tone="info" title="No challenger in shadow">
          {data.enabled
            ? 'No challenger bundle is configured, or it is the model now serving. Set CHALLENGER_BUNDLE_DIR on the API to compare another bundle.'
            : 'Shadow scoring is turned off on the API (ENABLE_SHADOW=0).'}
        </InlineAlert>
      ) : (
        <>
          <WhyNotServing metrics={data?.offline?.metrics} />
          <Tiles data={data} />
          {data?.status === 'no_scores' && (
            <InlineAlert tone="info" title="No shadow scores yet">
              Run an assessment and it will be scored by both models. The offline comparison below is from the held-out test set.
            </InlineAlert>
          )}
          <div className="model-grid">
            <div className="model-grid__main">
              {!data ? <Card><Skeleton lines={8} height={10} /></Card> : <OfflineComparison metrics={data.offline?.metrics} />}
              {data?.live?.scored > 0 && <AgreementMatrix live={data.live} />}
              {data?.live?.scored > 0 && <Disagreements rows={data.live.disagreements} />}
            </div>
            <div className="model-grid__side">
              {data && <Gates gates={data.offline?.gates} />}
              {data && <ModelCard challenger={data.challenger} training={data.offline?.metrics?.training} />}
              {data && <Realized realized={data.live?.realized} />}
              {data && <Promotion />}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
