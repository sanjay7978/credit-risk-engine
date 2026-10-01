import Card from '../../design/components/Card';
import CopyButton from '../../design/components/CopyButton';
import { applicantSections, submittedDocuments } from '../../lib/applicant';
import { formatPct, shortHash } from '../../lib/format';
import { formatDateTime } from '../../lib/time';

export function ApplicantRecord({ applicant }) {
  const documents = submittedDocuments(applicant);
  return (
    <Card as="section" title="Submitted application" subtitle="Inputs exactly as recorded in the audit ledger.">
      <div className="record-grid">
        {applicantSections(applicant).map((section) => (
          <section key={section.title} className="record-grid__section">
            <h3 className="record-grid__title">{section.title}</h3>
            <dl className="kv kv--compact">
              {section.rows.map((row) => (
                <div key={row.key} className="kv__row">
                  <dt>{row.label}</dt>
                  <dd className={row.missing ? 'is-missing' : 'ds-num'}>{row.value}</dd>
                </div>
              ))}
            </dl>
          </section>
        ))}
        <section className="record-grid__section">
          <h3 className="record-grid__title">Documents</h3>
          <p className="record-grid__text">{documents.length ? documents.join(', ') : 'None submitted'}</p>
        </section>
      </div>
    </Card>
  );
}

function Row({ label, children }) {
  return (
    <div className="kv__row">
      <dt>{label}</dt>
      <dd>{children}</dd>
    </div>
  );
}

function Recomputation({ record, recompute }) {
  if (recompute.status === 'loading') return <span className="muted">Checking…</span>;
  if (recompute.status === 'error') return <span className="muted">Not available ({recompute.message})</span>;
  if (recompute.status !== 'ready') return null;
  const now = recompute.data.original.pd;
  const same = Math.abs(now - record.calibrated_pd) < 5e-5;
  return same ? (
    <span>{formatPct(now)} · <span className="ok-text">matches the recorded PD</span></span>
  ) : (
    <span>{formatPct(now)} · <span className="warn-text">differs from the recorded {formatPct(record.calibrated_pd)}</span>; the serving model or pipeline has changed since this case.</span>
  );
}

export function RecordDetails({ record, recompute }) {
  return (
    <Card as="section" title="Provenance" subtitle="What produced this decision.">
      <dl className="kv">
        <Row label="Assessment ID">
          <span className="inline-copy"><code className="mono">{record.assessment_id}</code><CopyButton value={record.assessment_id} label="Copy assessment ID" /></span>
        </Row>
        <Row label="Recorded">{formatDateTime(record.created_at) ?? '—'}</Row>
        <Row label="Model bundle">
          {record.bundle_id ? <code className="mono">{record.bundle_id}</code> : <span className="muted">Not recorded</span>}
        </Row>
        <Row label="Bundle hash">
          {record.bundle_hash ? (
            <span className="inline-copy"><code className="mono">{shortHash(record.bundle_hash, 16)}</code><CopyButton value={record.bundle_hash} label="Copy bundle hash" /></span>
          ) : <span className="muted">Not recorded</span>}
        </Row>
        <Row label="Model"><code className="mono">{record.model_version}</code>{record.bundle_model_version ? <span className="muted"> · bundle {record.bundle_model_version}</span> : null}</Row>
        <Row label="Calibration"><code className="mono">{record.calibration_version}</code></Row>
        <Row label="Feature pipeline"><code className="mono">{record.feature_pipeline_version}</code></Row>
        <Row label="Decision policy"><code className="mono">{record.policy_version}</code></Row>
      </dl>

      <details className="technical">
        <summary>Technical details</summary>
        <dl className="kv">
          <Row label="Raw model score">
            <span className="ds-num">{formatPct(record.raw_probability)}</span>
          </Row>
          <Row label="Recomputed now"><Recomputation record={record} recompute={recompute} /></Row>
        </dl>
        <p className="technical__note">
          The raw score is the uncalibrated, class-weighted XGBoost output. Training up-weights defaults, so raw scores run far
          above observed default rates; it is not a probability of default. Decisions use the Platt-calibrated PD.
        </p>
      </details>
    </Card>
  );
}
