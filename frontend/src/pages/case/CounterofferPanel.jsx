import { useEffect, useState } from 'react';

import { findCounteroffers, issueCounteroffer, price } from '../../api/client';
import Button from '../../design/components/Button';
import Card from '../../design/components/Card';
import DecisionPill from '../../design/components/DecisionPill';
import Dialog from '../../design/components/Dialog';
import { TextAreaField, TextField } from '../../design/components/Field';
import InlineAlert from '../../design/components/InlineAlert';
import Skeleton from '../../design/components/Skeleton';
import StatusBadge from '../../design/components/StatusBadge';
import { useToast } from '../../design/components/toastContext';
import { formatAmount, formatPct } from '../../lib/format';
import { formatApr } from '../../lib/pricing';
import { formatDateTime } from '../../lib/time';

const ASSUMPTIONS_NOTE = 'Model-based: only the loan amount and term change; income and every other input stay as submitted. Pricing uses illustrative assumptions, not an approved pricing policy.';

function useOfferSearch(record, enabled) {
  const [state, setState] = useState({ status: 'loading' });
  const id = record.assessment_id;
  useEffect(() => {
    if (!enabled) return undefined;
    const controller = new AbortController();
    const call = record.decision === 'APPROVE'
      ? price({ applicant: record.applicant_data }, { signal: controller.signal })
      : findCounteroffers({ applicant: record.applicant_data }, { signal: controller.signal });
    call
      .then((data) => setState({ status: 'ready', id, data }))
      .catch((error) => {
        if (error?.name !== 'AbortError') setState({ status: 'error', id, message: error.message });
      });
    return () => controller.abort();
  }, [record, enabled, id]);
  return state.id === id ? state : { status: 'loading' };
}

function Terms({ amount, months, apr, payment }) {
  return (
    <dl className="offer__terms">
      <div><dt>Amount</dt><dd className="num">{formatAmount(amount)}</dd></div>
      <div><dt>Term</dt><dd className="num">{months} months</dd></div>
      <div><dt>Rate</dt><dd className="num">{formatApr(apr)} APR</dd></div>
      <div><dt>Monthly payment</dt><dd className="num">{formatAmount(payment)}</dd></div>
    </dl>
  );
}

function IssueDialog({ offer, assessmentId, onClose, onIssued }) {
  const notify = useToast();
  const [issuedBy, setIssuedBy] = useState('');
  const [note, setNote] = useState('');
  const [error, setError] = useState(null);
  const [failure, setFailure] = useState(null);
  const [submitting, setSubmitting] = useState(false);

  const submit = async (event) => {
    event.preventDefault();
    if (issuedBy.trim().length < 2) {
      setError('Enter your name or ID (at least 2 characters).');
      return;
    }
    setSubmitting(true);
    setFailure(null);
    try {
      const recorded = await issueCounteroffer(assessmentId, { amount: offer.amount, months: offer.months, issued_by: issuedBy.trim(), note: note.trim() });
      notify({ title: 'Counteroffer issued', message: `${formatAmount(recorded.offered_amount)} over ${recorded.months} months at ${formatApr(recorded.apr)} APR.`, tone: 'success' });
      onIssued(recorded);
    } catch (err) {
      setFailure(err);
      setSubmitting(false);
    }
  };

  return (
    <Dialog
      open
      onClose={onClose}
      title="Issue this counteroffer"
      description="The engine re-prices these terms before recording them. The original assessment stays as it is."
    >
      <form className="offer-issue" onSubmit={submit} noValidate>
        <Terms amount={offer.amount} months={offer.months} apr={offer.apr} payment={offer.payment} />
        <TextField label="Issued by" value={issuedBy} onChange={(v) => { setIssuedBy(v); setError(null); }} hint="Your name or ID." error={error} autoComplete="name" maxLength={100} />
        <TextAreaField label="Note (optional)" value={note} onChange={setNote} hint="Why these terms, for anyone auditing the case." maxLength={1000} rows={3} />
        {failure && (
          <InlineAlert tone="error" title={failure.status === 409 ? 'Already issued' : failure.status === 422 ? 'These terms no longer qualify' : 'Nothing was recorded'}>
            {failure.status === 409 ? 'A counteroffer was already issued for this case. Reload to see it.' : failure.message}
          </InlineAlert>
        )}
        <p className="case-review__warning">Recorded permanently in the audit ledger; it can’t be edited.</p>
        <div className="case-review__actions">
          <Button variant="ghost" onClick={onClose} disabled={submitting}>Cancel</Button>
          <Button type="submit" variant="primary" loading={submitting}>Issue offer</Button>
        </div>
      </form>
    </Dialog>
  );
}

function RecordedOffer({ offer }) {
  return (
    <Card as="section" id="counteroffer" className="offer-card offer-card--done" aria-label="Counteroffer" eyebrow="Counteroffer" title="Counteroffer issued" actions={<StatusBadge status="ok">Issued</StatusBadge>}>
      <Terms amount={offer.offered_amount} months={offer.months} apr={offer.apr} payment={offer.monthly_payment} />
      <p className="offer-card__lead">
        Requested {formatAmount(offer.requested_amount)} (model decision: {offer.model_decision.replace('_', ' ').toLowerCase()}). At these terms the model gives a PD of <strong>{formatPct(offer.offered_pd)}</strong>, <DecisionPill decision={offer.offered_decision} size="sm" />, with an expected profit of {formatAmount(offer.expected_profit)}.
      </p>
      <dl className="kv kv--compact">
        <div className="kv__row"><dt>Issued by</dt><dd>{offer.issued_by}</dd></div>
        <div className="kv__row"><dt>Recorded</dt><dd>{formatDateTime(offer.created_at) ?? '—'}</dd></div>
        <div className="kv__row"><dt>Pricing</dt><dd><code className="mono">{offer.pricing_version}</code></dd></div>
      </dl>
      {offer.note && <blockquote className="case-review__note">{offer.note}</blockquote>}
      <p className="card-note">{ASSUMPTIONS_NOTE}</p>
    </Card>
  );
}

function SuggestedRate({ data }) {
  const s = data.suggested;
  const b = data.break_even;
  return (
    <Card as="section" id="counteroffer" className="offer-card" aria-label="Risk-based price" eyebrow="Risk-based price" title={s && data.suggested_within_max_apr ? `Suggested rate ${formatApr(s.apr)} APR` : 'No rate within the cap'} subtitle={`Approved as requested: ${formatAmount(data.amount)} over about ${data.months} months.`}>
      {s && data.suggested_within_max_apr ? (
        <>
          <Terms amount={s.amount} months={s.months} apr={s.apr} payment={s.payment} />
          <p className="offer-card__lead">
            Break-even at {formatApr(b?.apr)}; the suggested rate earns the {formatApr(data.pricing.target_margin, 0)} target margin. PD at this payment: {formatPct(s.pd)}. Expected profit: {formatAmount(s.expected_profit)}.
          </p>
        </>
      ) : (
        <InlineAlert tone="info">At these terms the target margin needs more than the {formatApr(data.pricing.max_apr, 0)} rate cap.</InlineAlert>
      )}
      <p className="card-note">{ASSUMPTIONS_NOTE}</p>
    </Card>
  );
}

function OfferList({ data, onIssue }) {
  const { request, offers, status } = data;
  return (
    <Card
      as="section"
      id="counteroffer"
      className="offer-card"
      aria-label="Counteroffers"
      eyebrow="Counteroffer"
      title={status === 'offers_found' ? 'Terms the policy would approve' : 'No counteroffer found'}
      subtitle={`Requested ${formatAmount(request.amount)}, about ${request.months_inferred} months (inferred from the payment at the ${formatApr(data.pricing.reference_apr, 0)} reference rate): PD ${formatPct(request.pd)}, ${request.decision === 'REJECT' ? 'reject' : 'manual review'}.`}
    >
      {status === 'offers_found' ? (
        <ol className="offer-list" aria-label="Counteroffer options">
          {offers.map((offer) => (
            <li key={`${offer.amount}-${offer.months}`} className="offer">
              <div className="offer__head">
                <span className="offer__share">{Math.round(offer.amount_share * 100)}% of request</span>
                <DecisionPill decision={offer.decision} size="sm" />
              </div>
              <Terms amount={offer.amount} months={offer.months} apr={offer.apr} payment={offer.payment} />
              <p className="offer__outcome">
                PD <strong className="num">{formatPct(offer.pd)}</strong> · expected profit <strong className="num">{formatAmount(offer.expected_profit)}</strong>
                {offer.ood?.is_ood && <> · <StatusBadge status="warn">Data check: {offer.ood.severity.toLowerCase()}</StatusBadge></>}
              </p>
              <Button size="sm" variant="secondary" onClick={() => onIssue(offer)}>Issue offer</Button>
            </li>
          ))}
        </ol>
      ) : (
        <InlineAlert tone="info">No smaller amount or other term from {formatApr(data.pricing.min_amount_share, 0)} of the request upward reaches an approve within the {formatApr(data.pricing.max_apr, 0)} rate cap and the range of loans the model has seen.</InlineAlert>
      )}
      <p className="card-note">{ASSUMPTIONS_NOTE}</p>
    </Card>
  );
}

/**
 * Counteroffers on declined or referred cases (priced terms the policy would approve, issued
 * into the audit ledger), and the risk-based price on approved ones.
 */
export default function CounterofferPanel({ record, offer, onIssued, onOffers }) {
  const search = useOfferSearch(record, !offer);
  const found = search.status === 'ready' ? search.data.offers : null;
  useEffect(() => {
    if (found) onOffers?.(found);
  }, [found, onOffers]);
  const [issuing, setIssuing] = useState(null);

  if (offer) return <RecordedOffer offer={offer} />;
  if (search.status === 'loading') {
    return (
      <Card as="section" id="counteroffer" eyebrow={record.decision === 'APPROVE' ? 'Risk-based price' : 'Counteroffer'} title="Pricing this application">
        <Skeleton lines={3} height={10} />
      </Card>
    );
  }
  if (search.status === 'error') {
    return (
      <Card as="section" id="counteroffer" eyebrow="Counteroffer" title="Pricing unavailable">
        <InlineAlert tone="info">Pricing needs the decision engine, which could not be reached: {search.message}</InlineAlert>
      </Card>
    );
  }
  if (record.decision === 'APPROVE') return <SuggestedRate data={search.data} />;
  return (
    <>
      <OfferList data={search.data} onIssue={setIssuing} />
      {issuing && (
        <IssueDialog
          offer={issuing}
          assessmentId={record.assessment_id}
          onClose={() => setIssuing(null)}
          onIssued={(recorded) => { setIssuing(null); onIssued(recorded); }}
        />
      )}
    </>
  );
}
