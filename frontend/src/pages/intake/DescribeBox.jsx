import { useState } from 'react';

import { fillApplication } from '../../api/client';
import Button from '../../design/components/Button';
import Card from '../../design/components/Card';
import { TextAreaField } from '../../design/components/Field';
import InlineAlert from '../../design/components/InlineAlert';
import { useAiStatus } from '../../lib/hooks';
import { EXAMPLES, MAX_DESCRIPTION_CHARS, applyFill } from '../../lib/describe';

function Result({ summary, onGoToStep }) {
  const { understood, missing, defaulted, ignored, dropped, notes } = summary;
  return (
    <div className="describe__result" role="status" aria-label="What was read from your description">
      <div>
        <div className="ds-eyebrow">Read from your text ({understood.length})</div>
        {understood.length ? (
          <dl className="kv kv--compact">
            {understood.map((u) => (
              <div key={u.name} className="kv__row">
                <dt>{u.label}</dt>
                <dd>{u.value} <span className="describe__quote">“{u.evidence}”</span></dd>
              </div>
            ))}
          </dl>
        ) : (
          <p className="muted">Nothing in the description could be verified as a form value.</p>
        )}
      </div>

      {missing.length > 0 && (
        <InlineAlert tone="warning" title="Needed, and not in your text">
          {missing.map((m, i) => (
            <span key={m.name}>
              {i > 0 && ', '}
              <button type="button" className="describe__link" onClick={() => onGoToStep(m.step)}>{m.label}</button>
            </span>
          ))}
          . The form is waiting for these; they are left empty, not guessed.
        </InlineAlert>
      )}

      {defaulted.length > 0 && (
        <p className="card-note">
          Not stated, so the standard default is shown (check these): {defaulted.map((d) => `${d.label}: ${d.value}`).join(' · ')}.
        </p>
      )}
      {notes.length > 0 && <ul className="describe__notes">{notes.map((n) => <li key={n}>{n}</li>)}</ul>}
      {ignored.length > 0 && (
        <p className="card-note">
          Mentioned but not used: {ignored.map((i) => `${i.topic.replace('_', ' ')} (“${i.evidence}”)`).join(', ')}. The model doesn’t take these as inputs.
        </p>
      )}
      {dropped.length > 0 && (
        <p className="card-note">
          Couldn’t verify, so not filled: {dropped.map((d) => `${d.label} (${d.reason})`).join('; ')}.
        </p>
      )}
      <p className="card-note">Review every step before running the assessment. The AI only read your text; it decided nothing.</p>
    </div>
  );
}

/**
 * A box above the intake form: describe the applicant in plain words and the form is filled
 * from what the text states. The server verifies every value; the person still reviews the
 * form and submits it.
 */
export default function DescribeBox({ onFilled, onGoToStep }) {
  const status = useAiStatus();
  const [text, setText] = useState('');
  const [state, setState] = useState({ status: 'idle' });
  const enabled = status.status === 'ready' && status.data.enabled;
  const reason = status.status === 'loading' ? null : status.status === 'error' ? 'The AI service status could not be read.' : !status.data.enabled ? 'Not available on this server: no AI key is set. The form below works as usual.' : null;

  const run = async (event) => {
    event.preventDefault();
    setState({ status: 'loading' });
    try {
      const summary = applyFill(await fillApplication(text.trim()));
      onFilled(summary);
      setState({ status: 'done', summary });
    } catch (error) {
      setState({ status: 'error', error });
    }
  };

  const tooShort = text.trim().length < 10;

  return (
    <Card as="section" className="describe" aria-label="Describe the applicant" eyebrow="AI assist" title="Describe the applicant" subtitle="Write a few sentences instead of filling every field. The form is filled from what you state; you check it before anything is scored.">
      <form onSubmit={run} noValidate>
        <TextAreaField
          label="Description"
          value={text}
          onChange={setText}
          rows={3}
          maxLength={MAX_DESCRIPTION_CHARS}
          hint="Use invented details: this text is sent to an AI service and is not stored."
        />
        <div className="describe__examples" aria-label="Examples">
          <span className="describe__examples-label">Try:</span>
          {EXAMPLES.map((example) => (
            <button key={example.label} type="button" className="describe__chip" onClick={() => { setText(example.text); setState({ status: 'idle' }); }}>{example.label}</button>
          ))}
        </div>
        {reason && <InlineAlert tone="info" className="describe__alert">{reason}</InlineAlert>}
        {state.status === 'error' && (
          <InlineAlert tone={state.error.status === 429 ? 'info' : 'error'} title={state.error.status === 429 ? 'Slow down a little' : 'Could not read the description'} className="describe__alert">
            {state.error.message}
          </InlineAlert>
        )}
        <div className="describe__actions">
          <span className="muted describe__count">{text.length}/{MAX_DESCRIPTION_CHARS}</span>
          <Button type="submit" variant="primary" loading={state.status === 'loading'} disabled={!enabled || tooShort}>Fill the form</Button>
        </div>
      </form>
      {state.status === 'done' && <Result summary={state.summary} onGoToStep={onGoToStep} />}
    </Card>
  );
}
