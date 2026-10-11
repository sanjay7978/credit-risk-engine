import { Fragment, useEffect, useRef, useState } from 'react';

import { askGuide, getAiStatus } from '../api/client';
import PageHeader from '../app/PageHeader';
import Button from '../design/components/Button';
import Card from '../design/components/Card';
import InlineAlert from '../design/components/InlineAlert';
import Skeleton from '../design/components/Skeleton';

const MAX_QUESTION = 1000;
const MAX_MESSAGES = 12;

/** Bold (**text**) and code (`text`) inside one line, as React nodes (never HTML). */
function inline(text) {
  return text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g).map((piece, i) => {
    if (piece.startsWith('**') && piece.endsWith('**') && piece.length > 4) return <strong key={i}>{piece.slice(2, -2)}</strong>;
    if (piece.startsWith('`') && piece.endsWith('`') && piece.length > 2) return <code key={i} className="mono">{piece.slice(1, -1)}</code>;
    return <Fragment key={i}>{piece}</Fragment>;
  });
}

/** Paragraphs and bullet lists from the answer's plain text. */
export function AnswerText({ text }) {
  const blocks = text.trim().split(/\n{2,}/);
  return blocks.map((block, i) => {
    const lines = block.split('\n').filter((l) => l.trim());
    if (lines.length && lines.every((l) => /^\s*([-*•]|\d+\.)\s+/.test(l))) {
      const ordered = /^\s*\d+\./.test(lines[0]);
      const List = ordered ? 'ol' : 'ul';
      return <List key={i}>{lines.map((l, j) => <li key={j}>{inline(l.replace(/^\s*([-*•]|\d+\.)\s+/, ''))}</li>)}</List>;
    }
    return <p key={i}>{lines.map((l, j) => <Fragment key={j}>{j > 0 && <br />}{inline(l)}</Fragment>)}</p>;
  });
}

function Sources({ answer }) {
  const quotes = new Map();
  for (const part of answer.parts ?? []) {
    for (const c of part.citations ?? []) {
      if (!c.document) continue;
      const list = quotes.get(c.document) ?? [];
      if (c.quote && !list.includes(c.quote)) list.push(c.quote);
      quotes.set(c.document, list);
    }
  }
  if (quotes.size === 0) return null;
  return (
    <div className="guide-sources">
      <p className="guide-sources__label">Sources</p>
      <ul>
        {[...quotes.entries()].map(([doc, list]) => (
          <li key={doc}>
            <details>
              <summary>{doc}</summary>
              {list.map((q) => <blockquote key={q}>{q}</blockquote>)}
            </details>
          </li>
        ))}
      </ul>
    </div>
  );
}

function useAiStatus() {
  const [state, setState] = useState({ status: 'loading' });
  useEffect(() => {
    const controller = new AbortController();
    getAiStatus({ signal: controller.signal })
      .then((data) => setState({ status: 'ready', data }))
      .catch((error) => {
        if (error?.name !== 'AbortError') setState({ status: 'error', error });
      });
    return () => controller.abort();
  }, []);
  return state;
}

export default function GuidePage() {
  const status = useAiStatus();
  const [turns, setTurns] = useState([]); // [{role, content, answer?}]
  const [question, setQuestion] = useState('');
  const [asking, setAsking] = useState(false);
  const [failure, setFailure] = useState(null);
  const endRef = useRef(null);

  useEffect(() => {
    endRef.current?.scrollIntoView?.({ block: 'end', behavior: 'smooth' });
  }, [turns.length, asking]);

  const enabled = status.status === 'ready' && status.data.enabled;
  const full = turns.length >= MAX_MESSAGES - 1;

  const ask = async (text) => {
    const content = text.trim();
    if (!content || asking || full) return;
    const next = [...turns, { role: 'user', content }];
    setTurns(next);
    setQuestion('');
    setAsking(true);
    setFailure(null);
    try {
      const answer = await askGuide(next.map(({ role, content: c }) => ({ role, content: c })));
      setTurns([...next, { role: 'assistant', content: answer.answer, answer }]);
    } catch (error) {
      setTurns(turns);
      setQuestion(content);
      setFailure(error);
    } finally {
      setAsking(false);
    }
  };

  const onKeyDown = (event) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      ask(question);
    }
  };

  return (
    <div className="page page--guide">
      <PageHeader
        title="Project guide"
        description="Ask how the engine works: the model, calibration, decisions, fairness, monitoring. Answers come from the project's own documents, with the passages they draw on."
        actions={turns.length > 0 && <Button size="sm" variant="ghost" icon="refresh" onClick={() => { setTurns([]); setFailure(null); }}>New conversation</Button>}
      />

      {status.status === 'loading' && <Card><Skeleton lines={3} height={10} /></Card>}

      {status.status === 'error' && (
        <InlineAlert tone="error" title="The guide is unavailable">{status.error.message}</InlineAlert>
      )}

      {status.status === 'ready' && !enabled && (
        <InlineAlert tone="info" title="The AI guide is switched off on this server">
          It needs an AI key on the engine: <code className="mono">GEMINI_API_KEY</code> (free tier) or <code className="mono">ANTHROPIC_API_KEY</code>. The same answers are in the project documents:{' '}
          {status.data.documents.slice(0, 6).join(', ')} and more.
        </InlineAlert>
      )}

      {enabled && (
        <div className="guide">
          <div className="guide__thread" aria-live="polite">
            {turns.length === 0 && (
              <Card className="guide__intro" eyebrow="Try asking" title="Questions visitors often ask">
                <div className="guide__suggestions">
                  {status.data.suggested_questions.map((q) => (
                    <button key={q} type="button" className="guide__chip" onClick={() => ask(q)}>{q}</button>
                  ))}
                </div>
              </Card>
            )}
            {turns.map((turn, i) => (
              turn.role === 'user' ? (
                <div key={i} className="guide__q" aria-label="Question asked"><p>{turn.content}</p></div>
              ) : (
                <article key={i} className="guide__a" aria-label="Guide answer">
                  <AnswerText text={turn.content} />
                  <Sources answer={turn.answer} />
                </article>
              )
            ))}
            {asking && (
              <div className="guide__a guide__a--pending" role="status">
                <Skeleton lines={3} height={10} />
                <span className="ds-visually-hidden">The guide is answering</span>
              </div>
            )}
            <div ref={endRef} />
          </div>

          {failure && (
            <InlineAlert tone={failure.status === 429 ? 'info' : 'error'} title={failure.status === 429 ? 'Slow down a little' : 'No answer this time'}>
              {failure.message}
            </InlineAlert>
          )}

          {full ? (
            <InlineAlert tone="info" title="This conversation is full">Start a new conversation to keep asking.</InlineAlert>
          ) : (
            <form className="guide__form" onSubmit={(event) => { event.preventDefault(); ask(question); }}>
              <label htmlFor="guide-question" className="ds-visually-hidden">Your question</label>
              <textarea
                id="guide-question"
                className="ds-input guide__input"
                rows={2}
                maxLength={MAX_QUESTION}
                placeholder="Ask about the model, the decisions, fairness, monitoring…"
                value={question}
                onChange={(event) => setQuestion(event.target.value)}
                onKeyDown={onKeyDown}
                disabled={asking}
              />
              <div className="guide__form-row">
                <span className="guide__hint">Enter to send, Shift+Enter for a new line · {question.length}/{MAX_QUESTION}</span>
                <Button type="submit" variant="primary" loading={asking} disabled={!question.trim()}>Ask</Button>
              </div>
            </form>
          )}
          <p className="card-note guide__note">
            Answers are generated by {status.data.model} from the project documents and can be wrong; the cited passages show where each answer comes from. Nothing you ask is recorded.
          </p>
        </div>
      )}
    </div>
  );
}
