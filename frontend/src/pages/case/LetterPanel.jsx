import { useEffect, useRef, useState } from 'react';

import { draftLetter } from '../../api/client';
import Button from '../../design/components/Button';
import Card from '../../design/components/Card';
import InlineAlert from '../../design/components/InlineAlert';
import StatusBadge from '../../design/components/StatusBadge';
import { formatAmount } from '../../lib/format';
import { letterKind } from '../../lib/letters';
import { formatApr } from '../../lib/pricing';
import { formatDateTime } from '../../lib/time';

function CopyText({ text }) {
  const [state, setState] = useState('idle');
  const timer = useRef(null);
  useEffect(() => () => clearTimeout(timer.current), []);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setState('copied');
    } catch {
      setState('failed');
    }
    clearTimeout(timer.current);
    timer.current = setTimeout(() => setState('idle'), 1800);
  };
  return (
    <Button size="sm" variant="ghost" icon={state === 'copied' ? 'check' : 'copy'} onClick={copy}>
      {state === 'copied' ? 'Copied' : state === 'failed' ? 'Copy failed' : 'Copy text'}
      <span className="ds-visually-hidden" role="status">{state === 'copied' ? 'Letter copied' : ''}</span>
    </Button>
  );
}

function LetterDocument({ letter }) {
  const offer = letter.offer;
  return (
    <article className="letter-doc" aria-label="Letter to the applicant">
      <p className="letter-doc__subject"><span>Subject:</span> {letter.subject}</p>
      <p>{letter.salutation}</p>
      <p>{letter.opening}</p>
      {letter.requested_amount != null && (
        <p className="letter-doc__fact">Amount requested: <strong className="ds-num">{formatAmount(letter.requested_amount)}</strong></p>
      )}
      <h4 className="letter-doc__heading">{letter.reasons_heading}</h4>
      <ul className="letter-doc__reasons">
        {letter.reasons.map((reason) => (
          <li key={reason.code}>
            <strong>{reason.statement}.</strong>
            {reason.explanation && <> {reason.explanation}</>}
          </li>
        ))}
      </ul>
      {offer && (
        <div className="letter-doc__offer">
          {letter.offer_summary && <p>{letter.offer_summary}</p>}
          <dl className="offer__terms">
            <div><dt>Loan amount</dt><dd className="ds-num">{formatAmount(offer.amount)}</dd></div>
            <div><dt>Term</dt><dd className="ds-num">{offer.months} months</dd></div>
            <div><dt>Rate</dt><dd className="ds-num">{formatApr(offer.apr)} APR</dd></div>
            <div><dt>Monthly payment</dt><dd className="ds-num">{formatAmount(offer.monthly_payment)}</dd></div>
          </dl>
        </div>
      )}
      <p>{letter.next_steps}</p>
      <p>{letter.closing}</p>
      <p className="letter-doc__signoff">{letter.sign_off}</p>
      <p className="letter-doc__notice">{letter.notice}</p>
    </article>
  );
}

/**
 * The applicant letter for a declined or counteroffered case. The AI writes only the wording:
 * the official reason statements and every amount come from the recorded case, and the server
 * uses a template whenever the AI is unavailable or its draft fails validation.
 */
export default function LetterPanel({ record, review, counteroffer, letter: recorded }) {
  const kind = letterKind({ decision: record.decision, review, counteroffer, principal: record.principal_reasons });
  const [drafted, setDrafted] = useState(null);
  const [drafting, setDrafting] = useState(false);
  const [failure, setFailure] = useState(null);
  const current = drafted?.assessment_id === record.assessment_id ? drafted : recorded ?? null;

  if (!kind) return null;

  const draft = async (useAi = true) => {
    setDrafting(true);
    setFailure(null);
    try {
      setDrafted(await draftLetter(record.assessment_id, { useAi }));
    } catch (error) {
      setFailure(error);
    } finally {
      setDrafting(false);
    }
  };

  const outdated = current && current.kind !== kind;
  return (
    <Card
      as="section"
      id="letter"
      className="letter"
      aria-label="Letter to the applicant"
      eyebrow="Letter to the applicant"
      title={kind === 'counteroffer' ? 'Counteroffer letter' : 'Decline letter'}
      subtitle="Written in plain language from what this case recorded. Review it before it is sent."
      actions={current && (
        <StatusBadge status={current.generated_by === 'ai' ? 'ok' : 'neutral'}>{current.generated_by === 'ai' ? 'AI-worded' : 'Template'}</StatusBadge>
      )}
      footer={current
        ? `The reason statements and every amount are inserted from the case record; ${current.generated_by === 'ai' ? `${current.model} wrote only the wording` : 'the wording is the standard template'} (${current.prompt_version}). Drafted ${formatDateTime(current.created_at)}.`
        : 'The AI never sees the PD or the applicant’s personal details, and every draft is checked before use: the statements and amounts come from the case record.'}
    >
      {failure && (
        <InlineAlert tone="error" title="Letter not drafted" className="letter__alert">{failure.message}</InlineAlert>
      )}
      {current ? (
        <>
          {outdated && (
            <InlineAlert tone="info" title="Drafted before the case changed" className="letter__alert">
              This letter was written as a {current.kind} letter. Redraft it to reflect the {kind === 'counteroffer' ? 'issued counteroffer' : 'final decision'}.
            </InlineAlert>
          )}
          {current.fallback_reason && (
            <InlineAlert tone="info" title="Template used" className="letter__alert">
              The AI wording wasn&rsquo;t used: {current.fallback_reason}.
            </InlineAlert>
          )}
          <LetterDocument letter={current.letter} />
          <div className="letter__actions">
            <CopyText text={current.letter.text} />
            <Button size="sm" variant="secondary" icon="refresh" loading={drafting} onClick={() => draft(true)}>Redraft</Button>
          </div>
        </>
      ) : (
        <div className="letter__empty">
          <p className="muted">
            {kind === 'counteroffer'
              ? 'Explain why the original request couldn’t be approved and present the issued counteroffer.'
              : 'Explain the decline and its principal reasons in plain language, and say what the applicant can do next.'}
          </p>
          <div className="letter__actions">
            <Button variant="primary" loading={drafting} onClick={() => draft(true)}>Draft letter</Button>
            <Button variant="ghost" disabled={drafting} onClick={() => draft(false)}>Use template</Button>
          </div>
        </div>
      )}
    </Card>
  );
}
