import { TERMS } from '../../lib/terms';

/** One plain-English line per term, placed where a page first uses it. */
export default function TermNote({ terms, className = '' }) {
  return terms.map((key) => {
    const [name, meaning] = TERMS[key];
    return <p key={key} className={`ds-term-note ${className}`}><strong>{name}:</strong> {meaning}</p>;
  });
}
