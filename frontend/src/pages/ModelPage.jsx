import { useEffect, useState } from 'react';

import { getChampion, getReadiness, simulate } from '../api/client';
import PageHeader from '../app/PageHeader';
import Badge from '../design/components/Badge';
import Button from '../design/components/Button';
import Card from '../design/components/Card';
import CopyButton from '../design/components/CopyButton';
import InlineAlert from '../design/components/InlineAlert';
import Skeleton from '../design/components/Skeleton';
import { normalizeChampion } from '../lib/champion';
import { formatThreshold, shortHash } from '../lib/format';
import { policyBands } from '../lib/policy';
import { rememberPolicy } from '../lib/policyCache';
import { formatDateTime } from '../lib/time';
import { DEFAULT_PRESETS } from '../presets';

function useChampion() {
  const [state, setState] = useState({ status: 'loading' });
  useEffect(() => {
    const controller = new AbortController();
    getChampion({ signal: controller.signal })
      .then((raw) => setState({ status: 'ready', data: normalizeChampion(raw) }))
      .catch((error) => {
        if (error?.name !== 'AbortError') setState({ status: 'error', error });
      });
    return () => controller.abort();
  }, []);
  return state;
}

/** The served policy, read with a non-recorded scenario call on a dataset sample. */
function useServedPolicy() {
  const [state, setState] = useState({ status: 'loading' });
  useEffect(() => {
    const controller = new AbortController();
    simulate({ applicant: DEFAULT_PRESETS.medium_risk.data, modifications: {} }, { signal: controller.signal })
      .then((data) => {
        rememberPolicy(data.policy);
        setState({ status: 'ready', policy: data.policy, at: new Date().toISOString() });
      })
      .catch((error) => {
        if (error?.name !== 'AbortError') setState({ status: 'error', error });
      });
    return () => controller.abort();
  }, []);
  return state;
}

function Row({ label, children }) {
  return (
    <div className="kv__row">
      <dt>{label}</dt>
      <dd>{children}</dd>
    </div>
  );
}

function ChampionCard({ champion }) {
  const m = champion.manifest;
  const r = champion.registry;
  return (
    <Card
      as="section"
      eyebrow="Champion bundle"
      title={<code className="mono title-mono">{champion.bundleId}</code>}
      subtitle={champion.source === 'registry' ? 'Resolved from the model registry.' : 'Resolved from the filesystem bundle; the model registry has no active champion.'}
      actions={<Badge tone={champion.source === 'registry' ? 'approve' : 'neutral'}>{champion.source === 'registry' ? (r.status ?? 'registered') : 'Unregistered'}</Badge>}
    >
      <dl className="kv">
        <Row label="Bundle hash">
          <span className="inline-copy"><code className="mono">{shortHash(champion.bundleHash, 20)}</code><CopyButton value={champion.bundleHash} label="Copy bundle hash" /></span>
        </Row>
        <Row label="Model"><code className="mono">{m.model_version ?? r?.model_version ?? '—'}</code></Row>
        <Row label="Calibration"><code className="mono">{m.calibration_version ?? r?.calibration_version ?? '—'}</code></Row>
        <Row label="Feature pipeline"><code className="mono">{m.feature_pipeline_version ?? r?.feature_pipeline_version ?? '—'}</code> {m.feature_columns && <span className="muted">· {m.feature_columns.length} features</span>}</Row>
        <Row label="Policy"><code className="mono">{m.policy_version ?? r?.policy_version ?? '—'}</code></Row>
        <Row label="Packaged">{formatDateTime(m.created_at) ?? '—'}</Row>
        <Row label="Source commit">{m.git_commit ? <code className="mono">{m.git_commit.slice(0, 12)}</code> : '—'}</Row>
        {r && <Row label="Promoted">{formatDateTime(r.promoted_at) ?? '—'}{r.promotion_reason ? <span className="muted"> · {r.promotion_reason}</span> : null}</Row>}
      </dl>
      <p className="card-note">Each case records the bundle that actually served it. Compare a case’s provenance with this champion when auditing.</p>
    </Card>
  );
}

function ArtifactsCard({ manifest }) {
  const artifacts = Object.entries(manifest.artifacts ?? {});
  return (
    <Card as="section" eyebrow="Integrity" title="Bundle artifacts" subtitle="SHA-256 recorded in the bundle manifest and verified when the bundle loads.">
      {artifacts.length === 0 ? (
        <p className="muted">The manifest lists no artifacts.</p>
      ) : (
        <table className="ds-table">
          <caption className="ds-visually-hidden">Bundle artifacts</caption>
          <thead><tr><th scope="col">File</th><th scope="col" className="is-num">Size</th><th scope="col">SHA-256</th></tr></thead>
          <tbody>
            {artifacts.map(([file, meta]) => (
              <tr key={file}>
                <th scope="row"><code className="mono">{file}</code></th>
                <td className="is-num">{meta.size_bytes != null ? `${(meta.size_bytes / 1024).toLocaleString('en-US', { maximumFractionDigits: 1 })} KB` : '—'}</td>
                <td><span className="inline-copy"><code className="mono muted-cell">{shortHash(meta.sha256, 16)}</code><CopyButton value={meta.sha256} label={`Copy SHA-256 of ${file}`} /></span></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Card>
  );
}

function GatesCard({ gates }) {
  return (
    <Card as="section" eyebrow="Promotion" title="Quality gates" subtitle={gates ? `Evaluated ${formatDateTime(gates.evaluated_at) ?? ''}` : undefined}>
      {!gates ? (
        <p className="muted">No gate results are stored for this bundle. Gates run in CI (<code>scripts/promote_model.py evaluate</code>) and are saved only when a bundle is promoted through the registry.</p>
      ) : (
        <table className="ds-table">
          <caption className="ds-visually-hidden">Promotion gate results</caption>
          <thead><tr><th scope="col">Gate</th><th scope="col">Result</th><th scope="col">Notes</th></tr></thead>
          <tbody>
            {Object.values(gates.gates ?? {}).map((gate) => (
              <tr key={gate.gate_name}>
                <th scope="row">{gate.gate_name}</th>
                <td><Badge tone={gate.passed ? 'approve' : 'reject'} icon={gate.passed ? 'check' : 'close'}>{gate.passed ? 'Passed' : 'Failed'}</Badge></td>
                <td className="muted-cell">{(gate.reasons ?? []).join(' ')}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Card>
  );
}

function PolicyCard({ served }) {
  return (
    <Card as="section" eyebrow="Decision policy" title="Thresholds in force" subtitle="Read from the engine with a scenario call that is not recorded.">
      {served.status === 'loading' && <Skeleton lines={3} height={10} />}
      {served.status === 'error' && <InlineAlert tone="info" title="Engine unavailable">{served.error.message}</InlineAlert>}
      {served.status === 'ready' && (
        <>
          <p className="policy-version"><code className="mono">{served.policy.policy_version}</code></p>
          <table className="ds-table">
            <caption className="ds-visually-hidden">Policy bands</caption>
            <thead><tr><th scope="col">Calibrated PD</th><th scope="col">Risk category</th><th scope="col">Decision</th></tr></thead>
            <tbody>
              {policyBands(served.policy.thresholds).map((band) => (
                <tr key={band.decision}>
                  <th scope="row" className="ds-num">{band.rule}</th>
                  <td>{{ APPROVE: 'LOW', MANUAL_REVIEW: 'MEDIUM', REJECT: 'HIGH' }[band.decision]}</td>
                  <td>{{ APPROVE: 'Approve', MANUAL_REVIEW: 'Manual review', REJECT: 'Reject' }[band.decision]}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="card-note">
            Approve below {formatThreshold(served.policy.thresholds.approve_threshold)}, reject at or above {formatThreshold(served.policy.thresholds.review_threshold)}. These are illustrative project settings, not an approved credit policy.
          </p>
        </>
      )}
    </Card>
  );
}

function ReadinessCard() {
  const [state, setState] = useState({ status: 'idle' });
  const run = async () => {
    setState({ status: 'loading' });
    try {
      setState({ status: 'ready', data: await getReadiness(), at: new Date().toISOString() });
    } catch (error) {
      setState({ status: 'error', error });
    }
  };
  const ok = (value) => value === 'connected' || value === 'healthy';
  return (
    <Card
      as="section"
      eyebrow="Readiness"
      title="Database and bundle check"
      subtitle="Verifies the database connection and loads the champion bundle with full hash verification and a dry run."
      actions={<Button size="sm" onClick={run} loading={state.status === 'loading'} icon="refresh">Run check</Button>}
    >
      {state.status === 'idle' && <p className="muted">Not run yet. The check reloads the bundle on the server, so it runs only on request.</p>}
      {state.status === 'error' && <InlineAlert tone="error" title="Check failed">{state.error.message}</InlineAlert>}
      {state.status === 'ready' && (
        <>
          <dl className="kv">
            <Row label="Overall"><Badge tone={state.data.status === 'ready' ? 'approve' : 'reject'} icon={state.data.status === 'ready' ? 'check' : 'close'}>{state.data.status === 'ready' ? 'Ready' : 'Not ready'}</Badge></Row>
            <Row label="Database"><Badge tone={ok(state.data.database) ? 'approve' : 'reject'}>{state.data.database}</Badge></Row>
            <Row label="Champion bundle"><Badge tone={ok(state.data.champion_bundle) ? 'approve' : 'reject'}>{state.data.champion_bundle}</Badge></Row>
            {state.data.details?.error && <Row label="Detail"><span className="muted">{state.data.details.error}</span></Row>}
          </dl>
          <p className="card-note">Checked {formatDateTime(state.at)}.</p>
        </>
      )}
    </Card>
  );
}

const GOVERNANCE = [
  ['Decision thresholds', 'Illustrative project settings (src/decision.py), not an approved credit policy or regulatory standard.'],
  ['Probability of default', 'XGBoost output calibrated with Platt scaling fitted on a held-out validation split.'],
  ['Explanations', 'TreeSHAP attributions on the uncalibrated model’s log-odds. They describe model behavior, not causes, and have not been reviewed as adverse-action reasons.'],
  ['Fairness screening', 'Four-fifths-rule screening runs in the promotion gates as an exploratory diagnostic. It records flagged cohorts but does not block promotion.'],
  ['Out-of-distribution checks', 'Implemented in the engine but not applied to API assessments; cases carry no OOD flag.'],
  ['Scenarios', 'What-if and nearest-scenario results are model-based, never recorded, and not recommendations.'],
];

export default function ModelPage() {
  const champion = useChampion();
  const served = useServedPolicy();
  return (
    <div className="page">
      <PageHeader title="Model & system" description="What is serving decisions, how it is verified, and the limits of what it claims." />

      <div className="model-grid">
        <div className="model-grid__main">
          {champion.status === 'loading' && <Card><Skeleton lines={6} height={10} /></Card>}
          {champion.status === 'error' && (
            <InlineAlert tone="error" title="Champion metadata unavailable">
              {champion.error.unreachable
                ? champion.error.message
                : `${champion.error.status ? `The API returned ${champion.error.status}.` : champion.error.message} The champion lookup queries the model registry, which needs the database.`}
            </InlineAlert>
          )}
          {champion.status === 'ready' && (
            <>
              <ChampionCard champion={champion.data} />
              <ArtifactsCard manifest={champion.data.manifest} />
              <GatesCard gates={champion.data.gates} />
            </>
          )}
        </div>
        <div className="model-grid__side">
          <PolicyCard served={served} />
          <ReadinessCard />
          <Card as="section" eyebrow="Governance" title="What this system does not claim">
            <dl className="kv kv--stacked">
              {GOVERNANCE.map(([label, text]) => (
                <div key={label} className="kv__row">
                  <dt>{label}</dt>
                  <dd>{text}</dd>
                </div>
              ))}
            </dl>
          </Card>
        </div>
      </div>
    </div>
  );
}
