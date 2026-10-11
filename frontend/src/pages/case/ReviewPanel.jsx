import { useState } from 'react';

import { REVIEWS_EVENT, createReview } from '../../api/client';
import Button from '../../design/components/Button';
import Card from '../../design/components/Card';
import DecisionPill from '../../design/components/DecisionPill';
import { SelectField, TextAreaField, TextField } from '../../design/components/Field';
import InlineAlert from '../../design/components/InlineAlert';
import SegmentedControl from '../../design/components/SegmentedControl';
import StatusBadge from '../../design/components/StatusBadge';
import { useToast } from '../../design/components/toastContext';
import { NOTE_MAX, REVIEW_REASONS, outcomeMeta, previewOutcome, reasonLabel, validateReview } from '../../lib/review';
import { onSectionLinkClick } from '../../lib/scroll';
import { formatDateTime } from '../../lib/time';

const DECISION_OPTIONS = [
  { value: 'APPROVE', label: 'Approve' },
  { value: 'REJECT', label: 'Reject' },
];

function RecordedReview({ review }) {
  const outcome = outcomeMeta(review.outcome_type);
  return (
    <Card
      as="section"
      id="review"
      className="case-review case-review--done"
      aria-label="Reviewer decision"
      eyebrow="Reviewer decision"
      title={<DecisionPill decision={review.final_decision} />}
      actions={<StatusBadge status={outcome.status}>{outcome.label}</StatusBadge>}
    >
      <p className="case-review__lead">{outcome.description}</p>
      <dl className="kv kv--compact">
        <div className="kv__row"><dt>Main reason</dt><dd>{reasonLabel(review.reason_category)}</dd></div>
        <div className="kv__row"><dt>Reviewer</dt><dd>{review.reviewer}</dd></div>
        <div className="kv__row"><dt>Recorded</dt><dd>{formatDateTime(review.created_at) ?? '—'}</dd></div>
      </dl>
      <blockquote className="case-review__note">{review.note}</blockquote>
      <p className="card-note">Recorded beside the model assessment, which is unchanged. Reviews can’t be edited.</p>
    </Card>
  );
}

function ReviewForm({ assessmentId, modelDecision, hasPrincipalReasons, onRecorded, onCancel }) {
  const notify = useToast();
  const [form, setForm] = useState({ finalDecision: '', reasonCategory: '', note: '', reviewer: '' });
  const [errors, setErrors] = useState({});
  const [submitting, setSubmitting] = useState(false);
  const [failure, setFailure] = useState(null);
  const set = (key) => (value) => {
    setForm((f) => ({ ...f, [key]: value }));
    if (errors[key]) setErrors((e) => ({ ...e, [key]: undefined }));
  };
  const outcome = previewOutcome(modelDecision, form.finalDecision);

  const submit = async (event) => {
    event.preventDefault();
    const found = validateReview(form);
    setErrors(found);
    if (Object.keys(found).length) return;
    setSubmitting(true);
    setFailure(null);
    try {
      const review = await createReview(assessmentId, {
        final_decision: form.finalDecision,
        reason_category: form.reasonCategory,
        note: form.note.trim(),
        reviewer: form.reviewer.trim(),
      });
      notify({ title: 'Reviewer decision recorded', message: `${outcomeMeta(review.outcome_type).label}: ${review.final_decision === 'APPROVE' ? 'approved' : 'rejected'}.`, tone: 'success' });
      window.dispatchEvent(new CustomEvent(REVIEWS_EVENT));
      onRecorded(review);
    } catch (error) {
      setFailure(error);
      setSubmitting(false);
    }
  };

  return (
    <form className="case-review__form" onSubmit={submit} noValidate>
      <div className="case-review__decision">
        <span className="ds-field__label" aria-hidden="true">Final decision</span>
        <SegmentedControl label="Final decision" value={form.finalDecision} onChange={set('finalDecision')} options={DECISION_OPTIONS} />
        {errors.finalDecision && <p className="ds-field__error">{errors.finalDecision}</p>}
        {outcome && outcome !== 'RESOLVED' && (
          <p className="case-review__outcome">
            <StatusBadge status={outcomeMeta(outcome).status}>{outcomeMeta(outcome).label}</StatusBadge> {outcomeMeta(outcome).description}
          </p>
        )}
        {form.finalDecision === 'REJECT' && hasPrincipalReasons && (
          <p className="case-review__hint">The applicant would be given the <a href="#reasons" onClick={onSectionLinkClick}>principal reasons</a> listed for this case.</p>
        )}
      </div>
      <SelectField label="Main reason" value={form.reasonCategory} onChange={set('reasonCategory')} options={REVIEW_REASONS} placeholder="Choose a reason" error={errors.reasonCategory} />
      <TextAreaField
        label="Note"
        value={form.note}
        onChange={set('note')}
        hint="What you checked and why you decided. Shown to anyone auditing the case."
        error={errors.note}
        maxLength={NOTE_MAX}
      />
      <TextField label="Reviewer" value={form.reviewer} onChange={set('reviewer')} hint="Your name or reviewer ID." error={errors.reviewer} autoComplete="name" maxLength={100} />
      {failure && (
        <InlineAlert tone="error" title={failure.status === 409 ? 'Already reviewed' : failure.status === 503 ? 'Nothing was recorded' : 'Could not record the decision'}>
          {failure.status === 409 ? 'Another reviewer recorded a decision for this case. Reload to see it.' : failure.message}
        </InlineAlert>
      )}
      <p className="case-review__warning">This is recorded permanently in the audit ledger and can’t be edited. The model’s assessment stays as it is.</p>
      <div className="case-review__actions">
        {onCancel && <Button variant="ghost" onClick={onCancel} disabled={submitting}>Cancel</Button>}
        <Button type="submit" variant="primary" loading={submitting}>Record decision</Button>
      </div>
    </form>
  );
}

/**
 * The underwriter's decision on a case. Manual-review cases show the form straight away;
 * automatic decisions keep it behind a button so overrides stay deliberate.
 */
export default function ReviewPanel({ record, review, onRecorded }) {
  const [open, setOpen] = useState(false);
  if (review) return <RecordedReview review={review} />;

  const manual = record.decision === 'MANUAL_REVIEW';
  const form = (
    <ReviewForm
      assessmentId={record.assessment_id}
      modelDecision={record.decision}
      hasPrincipalReasons={Boolean(record.principal_reasons?.reasons?.length)}
      onRecorded={onRecorded}
      onCancel={manual ? null : () => setOpen(false)}
    />
  );

  if (manual) {
    return (
      <Card as="section" id="review" className="case-review case-review--pending" aria-label="Record the underwriter’s decision" eyebrow="Reviewer decision" title="Record the underwriter’s decision" subtitle="The policy needs a human decision on this case.">
        {form}
      </Card>
    );
  }
  return (
    <Card as="section" id="review" className="case-review" aria-label="Reviewer decision" eyebrow="Reviewer decision" title="Decided by policy" subtitle="No reviewer decision is recorded. The policy decided this case automatically.">
      {open ? form : <Button size="sm" variant="secondary" onClick={() => setOpen(true)}>Confirm or override</Button>}
    </Card>
  );
}
