import Button from '../../design/components/Button';
import Card from '../../design/components/Card';
import InlineAlert from '../../design/components/InlineAlert';

// Each line must stay true of that preset's data in src/presets.js.
const SAMPLE_CARDS = [
  { key: 'low_risk', title: 'Sample A', line: 'Has worked at a school for eight years and asks to borrow twice a year’s income.' },
  { key: 'medium_risk', title: 'Sample B', line: 'Four years in a sales job, with one child, asking to borrow two and a half times a year’s income.' },
  { key: 'high_risk', title: 'Sample C', line: 'A labourer just over a year into the job, asking to borrow five times a year’s income.' },
];

/** One-click scoring of the synthetic samples. `scoring` is null, 'form' or a sample key. */
export default function SampleCards({ scoring, failure, onScore }) {
  const failed = SAMPLE_CARDS.find((card) => card.key === failure?.key);
  return (
    <section className="assess-samples" aria-labelledby="assess-samples-title">
      <div>
        <h2 className="assess-heading" id="assess-samples-title">Pick a sample applicant</h2>
        <p className="assess-lead">All three are made up: not real people, and not rows from the training data.</p>
      </div>
      <div className="assess-samples__grid">
        {SAMPLE_CARDS.map((card) => (
          <Card key={card.key} title={card.title} className="assess-sample">
            <p className="assess-sample__line">{card.line}</p>
            <Button
              variant="primary"
              aria-label={`Score this applicant: ${card.title}`}
              loading={scoring === card.key}
              disabled={scoring !== null}
              onClick={() => onScore(card.key)}
            >
              Score this applicant
            </Button>
          </Card>
        ))}
      </div>
      <p className="assess-status" role="status">
        {scoring && scoring !== 'form' ? 'Scoring. This can take up to a minute if the server was asleep.' : ''}
      </p>
      {failed && (
        <InlineAlert
          tone="error"
          title={failure.title}
          action={<Button size="sm" aria-label={`Retry ${failed.title}`} disabled={scoring !== null} onClick={() => onScore(failed.key)}>Retry</Button>}
        >
          {failed.title}: {failure.text}
          {failure.detail && (
            <details className="alert-detail">
              <summary>Engine response</summary>
              <code>{failure.detail}</code>
            </details>
          )}
        </InlineAlert>
      )}
    </section>
  );
}
