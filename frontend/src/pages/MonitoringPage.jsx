import { useEffect, useState } from 'react';

import { getMonitoringSummary } from '../api/client';
import PageHeader from '../app/PageHeader';
import Button from '../design/components/Button';
import Card from '../design/components/Card';
import InlineAlert from '../design/components/InlineAlert';
import SegmentedControl from '../design/components/SegmentedControl';
import Skeleton from '../design/components/Skeleton';
import StatTile from '../design/components/StatTile';
import TermNote from '../design/components/TermNote';
import StatusBadge from '../design/components/StatusBadge';
import BinCompare from '../design/viz/BinCompare';
import DecisionMixBar from '../design/viz/DecisionMixBar';
import PsiBar from '../design/viz/PsiBar';
import { labelForFeature } from '../lib/featureLabels';
import { formatPct } from '../lib/format';
import { pdBinLabel, psiMeta } from '../lib/monitoring';
import { formatFeatureValue } from '../lib/ood';
import { formatDateTime, formatDateTimeCompact } from '../lib/time';

const WINDOWS = [
  { value: '100', label: 'Last 100' },
  { value: '500', label: 'Last 500' },
  { value: '2000', label: 'Last 2,000' },
];

function useMonitoring(size, reloadKey) {
  const [state, setState] = useState({ key: null });
  const key = `${size}|${reloadKey}`;
  useEffect(() => {
    const controller = new AbortController();
    getMonitoringSummary({ window: size }, { signal: controller.signal })
      .then((data) => setState({ key, status: 'ready', data }))
      .catch((error) => {
        if (error?.name !== 'AbortError') setState({ key, status: 'error', error });
      });
    return () => controller.abort();
  }, [size, key]);
  return state.key === key ? state : { status: 'loading' };
}

function Tiles({ data }) {
  const p = data?.prediction;
  const meta = p ? psiMeta(p.status) : null;
  return (
    <div className="overview-tiles">
      <StatTile
        label="Cases compared"
        loading={!data}
        value={data?.sample_size.toLocaleString('en-US')}
        caption={data?.window.first_recorded_at ? `${formatDateTimeCompact(data.window.first_recorded_at)} – ${formatDateTimeCompact(data.window.last_recorded_at)}` : data ? 'No cases recorded yet' : undefined}
      />
      <StatTile label="Prediction drift (PSI)" loading={!data} value={p ? p.psi.toFixed(3) : data ? '—' : null} caption={meta ? meta.label : data ? 'Not computed for this sample' : undefined} tone={meta ? { ok: 'approve', warn: 'review', error: 'reject' }[meta.status] : undefined} />
      <StatTile label="Mean calibrated PD" loading={!data} value={data?.mean_pd != null ? formatPct(data.mean_pd) : data ? '—' : null} caption={p ? `Reference ${formatPct(p.reference_mean)}` : undefined} />
      <StatTile
        label="Data-check flags"
        loading={!data}
        value={data?.ood.rate != null ? formatPct(data.ood.rate, 1) : data ? '—' : null}
        caption={data ? `${data.ood.flagged.toLocaleString('en-US')} of ${data.ood.checked.toLocaleString('en-US')} checked cases` : undefined}
      />
      <StatTile
        label="Near a policy threshold"
        loading={!data}
        value={data?.uncertainty?.ambiguous_rate != null ? formatPct(data.uncertainty.ambiguous_rate, 1) : data ? '—' : null}
        caption={data?.uncertainty ? (data.uncertainty.assessed ? `${data.uncertainty.ambiguous.toLocaleString('en-US')} of ${data.uncertainty.assessed.toLocaleString('en-US')} cases with a PD range${data.uncertainty.median_width != null ? ` · median width ${formatPct(data.uncertainty.median_width, 1)}` : ''}` : 'No cases with a PD range yet') : undefined}
      />
    </div>
  );
}

function SampleNotice({ data }) {
  if (data.sample_status === 'insufficient') {
    return (
      <InlineAlert tone="info" title="Too few cases to measure drift">
        This window has {data.sample_size} recorded {data.sample_size === 1 ? 'case' : 'cases'}. PSI needs at least {data.min_sample}, so drift is not computed; the decision mix and data-check rate are still shown.
      </InlineAlert>
    );
  }
  if (data.sample_status === 'indicative') {
    return (
      <InlineAlert tone="info" title="Indicative only">
        PSI on fewer than {data.indicative_below} cases is noisy. Read these figures as a prompt to look closer, not a finding.
      </InlineAlert>
    );
  }
  return null;
}

function FeatureDrift({ features }) {
  return (
    <Card
      as="section"
      aria-label="Input drift"
      eyebrow="Input drift"
      title="Applicant inputs against the reference"
      subtitle="Population stability index per input, most shifted first."
      footer="Marks at 0.10 and 0.20 are industry rules of thumb, not regulatory limits."
    >
      {features.length === 0 ? (
        <p className="muted">Not computed for this sample.</p>
      ) : (
        <div className="monitor-table-wrap">
        <table className="ds-table monitor-table">
          <caption className="ds-visually-hidden">Input drift by feature</caption>
          <thead>
            <tr>
              <th scope="col">Input</th>
              <th scope="col" className="is-num">Median now</th>
              <th scope="col" className="is-num hide-sm">Reference</th>
              <th scope="col" className="is-num">PSI</th>
              <th scope="col" className="hide-sm"><span className="ds-visually-hidden">PSI scale</span></th>
              <th scope="col">Status</th>
            </tr>
          </thead>
          <tbody>
            {features.map((f) => {
              const meta = psiMeta(f.status);
              return (
                <tr key={f.feature}>
                  <th scope="row">{labelForFeature(f.feature)}</th>
                  <td className="is-num">{formatFeatureValue(f.feature, f.current_median)}</td>
                  <td className="is-num muted-cell hide-sm">{formatFeatureValue(f.feature, f.reference_median)}</td>
                  <td className="is-num ds-num">{f.psi.toFixed(3)}</td>
                  <td className="hide-sm"><PsiBar psi={f.psi} status={meta.status} /></td>
                  <td><StatusBadge status={meta.status}>{meta.label}</StatusBadge></td>
                </tr>
              );
            })}
          </tbody>
        </table>
        </div>
      )}
    </Card>
  );
}

function RealizedPerformance({ realized }) {
  if (realized.status !== 'EVALUATED') {
    return (
      <Card as="section" aria-label="Realized performance" eyebrow="Performance" title="Realized performance" subtitle="Accuracy can only be measured once loans mature and their outcomes are recorded.">
        <p className="monitor-progress">
          <span className="ds-num">{realized.sample_size}</span> of <span className="ds-num">{realized.min_required}</span> matured outcomes needed
        </p>
        <span className="monitor-progress__bar" role="img" aria-label={`${realized.sample_size} of ${realized.min_required} matured outcomes recorded`}>
          <span style={{ width: `${Math.min(100, (realized.sample_size / realized.min_required) * 100)}%` }} />
        </span>
        <p className="card-note">Outcomes are recorded with <code className="mono">POST /mlops/outcomes</code> (90+ days past due or charged off counts as default).</p>
      </Card>
    );
  }
  const level = { INFO: 'ok', WARNING: 'warn', CRITICAL: 'error' }[realized.alert_level] ?? 'neutral';
  return (
    <Card as="section" aria-label="Realized performance" eyebrow="Performance" title="Realized performance" actions={<StatusBadge status={level}>{realized.alert_level}</StatusBadge>}>
      <dl className="kv">
        <div className="kv__row"><dt>Matured outcomes</dt><dd className="ds-num">{realized.sample_size}</dd></div>
        <div className="kv__row"><dt>Observed default rate</dt><dd className="ds-num">{formatPct(realized.observed_default_rate)}</dd></div>
        <div className="kv__row"><dt>Mean predicted PD</dt><dd className="ds-num">{formatPct(realized.mean_predicted_pd)}</dd></div>
        <div className="kv__row"><dt>Calibration ratio</dt><dd className="ds-num">{realized.calibration_ratio.toFixed(2)}</dd></div>
        <div className="kv__row"><dt>Brier score</dt><dd className="ds-num">{realized.realized_brier_score.toFixed(4)}</dd></div>
        <div className="kv__row"><dt>ROC-AUC</dt><dd className="ds-num">{realized.realized_roc_auc != null ? realized.realized_roc_auc.toFixed(3) : '—'}</dd></div>
      </dl>
      <ul className="monitor-alerts">{realized.alerts.map((a) => <li key={a}>{a}</li>)}</ul>
    </Card>
  );
}

export default function MonitoringPage() {
  const [size, setSize] = useState('500');
  const [reloadKey, setReloadKey] = useState(0);
  const state = useMonitoring(Number(size), reloadKey);
  const data = state.status === 'ready' ? state.data : null;

  return (
    <div className="page">
      <PageHeader
        title="Monitoring"
        description="How the most recent recorded assessments compare with the reference population the model was validated on."
        actions={
          <div className="monitor-actions">
            <SegmentedControl size="sm" label="Cases to compare" value={size} onChange={setSize} options={WINDOWS} />
            <Button size="sm" variant="ghost" icon="refresh" onClick={() => setReloadKey((k) => k + 1)}>Refresh</Button>
          </div>
        }
      />

      {state.status === 'error' ? (
        <InlineAlert tone="error" title={state.error.status === 503 ? 'Monitoring unavailable' : 'Could not load monitoring'} action={<Button size="sm" onClick={() => setReloadKey((k) => k + 1)}>Retry</Button>}>
          {state.error.message}
        </InlineAlert>
      ) : (
        <>
          <TermNote terms={['PSI', 'PD']} />
          <Tiles data={data} />
          {data && <SampleNotice data={data} />}
          <div className="model-grid">
            <div className="model-grid__main">
              {!data ? <Card><Skeleton lines={8} height={10} /></Card> : <FeatureDrift features={data.features} />}
              {data?.prediction && (
                <Card as="section" aria-label="Prediction drift" eyebrow="Prediction drift" title="Calibrated PD distribution" subtitle="Share of cases in each reference decile of calibrated PD." footer={`PSI ${data.prediction.psi.toFixed(3)} · ${psiMeta(data.prediction.status).label}. ${data.prediction.interpretation}`}>
                  <BinCompare bins={data.prediction.bin_details} labelFor={pdBinLabel} title="Reference vs recent cases by PD decile" />
                </Card>
              )}
            </div>
            <div className="model-grid__side">
              {data && (
                <Card as="section" aria-label="Decision mix" eyebrow="Decisions" title="Decision mix" subtitle="Recorded policy decisions in this window against the reference population under the same policy.">
                  <DecisionMixBar rows={[{ label: 'Reference', mix: data.decision_mix.reference }, { label: 'Recent cases', mix: data.decision_mix.current }]} />
                </Card>
              )}
              {data && <RealizedPerformance realized={data.realized_performance} />}
              {data && (
                <Card as="section" aria-label="Reference population" eyebrow="Reference" title="What “reference” means">
                  <dl className="kv">
                    <div className="kv__row"><dt>Population</dt><dd>{data.reference.source.rows.toLocaleString('en-US')} held-out applications</dd></div>
                    <div className="kv__row"><dt>Source</dt><dd><code className="mono">{data.reference.source.path}</code></dd></div>
                    <div className="kv__row"><dt>Scored by</dt><dd><code className="mono">{data.reference.bundle_id}</code></dd></div>
                    <div className="kv__row"><dt>Policy</dt><dd><code className="mono">{data.reference.policy_version}</code></dd></div>
                    <div className="kv__row"><dt>Built</dt><dd>{formatDateTime(data.reference.generated_at) ?? '—'}</dd></div>
                  </dl>
                  <p className="card-note">Stored as decile cut points and shares only (<code className="mono">models/monitoring_reference.json</code>). Rebuild with <code className="mono">scripts/build_monitoring_reference.py</code> when the champion changes.</p>
                </Card>
              )}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
