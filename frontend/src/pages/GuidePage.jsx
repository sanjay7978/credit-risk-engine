import { Fragment, useEffect, useLayoutEffect, useRef, useState } from 'react';

import { useSearchParams } from 'react-router-dom';

import { askGuide, getAiStatus } from '../api/client';
import Button from '../design/components/Button';
import Icon from '../design/components/Icon';
import InlineAlert from '../design/components/InlineAlert';

const MAX_QUESTION = 1000;
const MAX_MESSAGES = 12;

// A short topic label for each suggested question card.
const TOPICS = [
  [/leak/i, 'Data leakage', 'shield'],
  [/calibrat/i, 'Calibration', 'gauge'],
  [/challenger/i, 'Challenger model', 'scale'],
  [/reason|stated/i, 'Decline reasons', 'list'],
  [/limitation/i, 'Limitations', 'info'],
];
function topicFor(question) {
  const match = TOPICS.find(([pattern]) => pattern.test(question));
  return match ? { label: match[1], icon: match[2] } : { label: 'Overview', icon: 'layers' };
}

/** Bold (**text**) and code (`text`) inside one line, as React nodes (never HTML). */
function inline(text) {
  return text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g).map((piece, i) => {
    if (piece.startsWith('**') && piece.endsWith('**') && piece.length > 4) return <strong key={i}>{piece.slice(2, -2)}</strong>;
    if (piece.startsWith('`') && piece.endsWith('`') && piece.length > 2) return <code key={i} className="mono">{piece.slice(1, -1)}</code>;
    return <Fragment key={i}>{piece}</Fragment>;
  });
}

/** Paragraphs, bullet lists and short headings from the answer's plain text. */
export function AnswerText({ text }) {
  const blocks = text.trim().split(/\n{2,}/);
  return blocks.map((block, i) => {
    const lines = block.split('\n').filter((l) => l.trim());
    if (lines.length === 1 && /^#{1,6}\s+/.test(lines[0])) {
      return <p key={i} className="guide-answer__heading">{inline(lines[0].replace(/^#{1,6}\s+/, ''))}</p>;
    }
    if (lines.length && lines.every((l) => /^\s*([-*•]|\d+\.)\s+/.test(l))) {
      const ordered = /^\s*\d+\./.test(lines[0]);
      const List = ordered ? 'ol' : 'ul';
      return <List key={i}>{lines.map((l, j) => <li key={j}>{inline(l.replace(/^\s*([-*•]|\d+\.)\s+/, ''))}</li>)}</List>;
    }
    return <p key={i}>{lines.map((l, j) => <Fragment key={j}>{j > 0 && <br />}{inline(l.replace(/^#{1,6}\s+/, ''))}</Fragment>)}</p>;
  });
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

function CopyAnswer({ text }) {
  const [copied, setCopied] = useState(false);
  const timer = useRef(null);
  useEffect(() => () => clearTimeout(timer.current), []);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      clearTimeout(timer.current);
      timer.current = setTimeout(() => setCopied(false), 1600);
    } catch {
      setCopied(false);
    }
  };
  return (
    <button type="button" className="guide-meta__action" onClick={copy}>
      <Icon name={copied ? 'check' : 'copy'} size={14} />
      <span>{copied ? 'Copied' : 'Copy'}</span>
    </button>
  );
}

function Avatar() {
  return <span className="guide-avatar" aria-hidden="true"><Icon name="chat" size={16} /></span>;
}

function Composer({ value, onChange, onSubmit, disabled, busy }) {
  const ref = useRef(null);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${Math.min(el.scrollHeight, 180)}px`;
  }, [value]);
  const onKeyDown = (event) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      onSubmit();
    }
  };
  return (
    <form className="guide-composer" onSubmit={(event) => { event.preventDefault(); onSubmit(); }}>
      <div className="guide-composer__box">
        <label htmlFor="guide-question" className="ds-visually-hidden">Your question</label>
        <textarea
          id="guide-question"
          ref={ref}
          className="guide-composer__input"
          rows={1}
          maxLength={MAX_QUESTION}
          placeholder="Ask anything about the model, decisions, fairness or monitoring…"
          value={value}
          onChange={(event) => onChange(event.target.value)}
          onKeyDown={onKeyDown}
          disabled={disabled}
        />
        <button type="submit" className="guide-composer__send" disabled={disabled || busy || !value.trim()} aria-label="Ask">
          <Icon name="arrowUp" size={18} strokeWidth={2.25} />
        </button>
      </div>
      <p className="guide-composer__hint">
        AI answers from the project documents can be wrong &middot; questions are saved, so don&rsquo;t include personal details
      </p>
    </form>
  );
}

export default function GuidePage() {
  const status = useAiStatus();
  const [turns, setTurns] = useState([]); // [{role, content, answer?}]
  const [question, setQuestion] = useState('');
  const [asking, setAsking] = useState(false);
  const [failure, setFailure] = useState(null);
  const endRef = useRef(null);

  useEffect(() => {
    if (turns.length || asking) endRef.current?.scrollIntoView?.({ block: 'end', behavior: 'smooth' });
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

  const reset = () => { setTurns([]); setFailure(null); setQuestion(''); };

  // A link like /guide?ask=... (the tour's "Ask the guide about this") asks that question once.
  const [searchParams, setSearchParams] = useSearchParams();
  const linkedQuestion = searchParams.get('ask');
  const linkedAsked = useRef(false);
  useEffect(() => {
    if (!linkedQuestion || linkedAsked.current || status.status === 'loading') return;
    linkedAsked.current = true;
    setSearchParams({}, { replace: true });
    if (enabled) Promise.resolve().then(() => ask(linkedQuestion.slice(0, MAX_QUESTION)));
  });

  return (
    <div className="page guide-page">
      <header className="guide-top">
        <div>
          <h1 className="guide-top__title">Project guide</h1>
          <p className="guide-top__sub">AI answers about how the credit risk engine works</p>
        </div>
        {turns.length > 0 && <Button size="sm" variant="secondary" icon="plus" onClick={reset}>New chat</Button>}
      </header>

      {status.status === 'loading' && (
        <div className="guide-empty" aria-busy="true"><span className="guide-typing" aria-hidden="true"><i /><i /><i /></span><span className="ds-visually-hidden" role="status">Loading the guide</span></div>
      )}

      {status.status === 'error' && (
        <InlineAlert tone="error" title="The guide is unavailable">{status.error.message}</InlineAlert>
      )}

      {status.status === 'ready' && !enabled && (
        <div className="guide-off">
          <span className="guide-hero__mark" aria-hidden="true"><Icon name="chat" size={26} /></span>
          <h2>The AI guide is switched off on this server</h2>
          <p>
            It needs an AI key on the engine: <code className="mono">GEMINI_API_KEY</code> (free tier) or <code className="mono">ANTHROPIC_API_KEY</code>.
            The same answers are in the project documents: {status.data.documents.slice(0, 5).join(', ')} and more.
          </p>
        </div>
      )}

      {enabled && (
        <>
          <div className="guide-thread" aria-live="polite">
            {turns.length === 0 && !asking && (
              <section className="guide-hero" aria-labelledby="guide-hero-title">
                <span className="guide-hero__mark" aria-hidden="true"><Icon name="chat" size={26} /></span>
                <h2 id="guide-hero-title" className="guide-hero__title">Ask about the credit risk engine</h2>
                <p className="guide-hero__lead">
                  How the model scores applications, why decisions come out the way they do, how fairness and drift are checked. Pick a question or ask your own.
                </p>
                <div className="guide-cards">
                  {status.data.suggested_questions.map((q) => {
                    const topic = topicFor(q);
                    return (
                      <button key={q} type="button" className="guide-card" onClick={() => ask(q)} aria-label={q}>
                        <span className="guide-card__topic"><Icon name={topic.icon} size={14} /> {topic.label}</span>
                        <span className="guide-card__question">{q}</span>
                        <Icon name="arrowRight" size={16} className="guide-card__go" />
                      </button>
                    );
                  })}
                </div>
              </section>
            )}

            {turns.map((turn, i) => (
              turn.role === 'user' ? (
                <div key={i} className="guide-msg guide-msg--user" aria-label="Question asked">
                  <p>{turn.content}</p>
                </div>
              ) : (
                <article key={i} className="guide-msg guide-msg--ai" aria-label="Guide answer">
                  <Avatar />
                  <div className="guide-answer">
                    <AnswerText text={turn.content} />
                    <div className="guide-meta">
                      <CopyAnswer text={turn.content} />
                    </div>
                  </div>
                </article>
              )
            ))}

            {asking && (
              <div className="guide-msg guide-msg--ai" role="status">
                <Avatar />
                <span className="guide-typing" aria-hidden="true"><i /><i /><i /></span>
                <span className="ds-visually-hidden">The guide is answering</span>
              </div>
            )}

            {failure && (
              <InlineAlert tone={failure.status === 429 ? 'info' : 'error'} title={failure.status === 429 ? 'Slow down a little' : 'No answer this time'} className="guide-alert">
                {failure.message}
              </InlineAlert>
            )}
            <div ref={endRef} />
          </div>

          {full ? (
            <div className="guide-composer">
              <InlineAlert tone="info" title="This conversation is full" action={<Button size="sm" onClick={reset}>New chat</Button>}>Start a new chat to keep asking.</InlineAlert>
            </div>
          ) : (
            <Composer value={question} onChange={setQuestion} onSubmit={() => ask(question)} disabled={asking} busy={asking} />
          )}
        </>
      )}
    </div>
  );
}
