import Card from '../../design/components/Card';

const WHY = {
  APPROVE: 'This application was approved. Letters are written only for declines and counteroffers.',
  MANUAL_REVIEW: 'This case is waiting for an underwriter. A letter applies if it is declined or a counteroffer is issued.',
  REJECT: 'No principal reasons are recorded for this case, so a decline letter can’t be written.',
};

/** Stands in for the letter when the case calls for none (see letterKind). `decision` is the final one. */
export default function NoLetter({ decision }) {
  return (
    <Card as="section" id="letter" className="letter" aria-label="Letter to the applicant" eyebrow="Letter to the applicant" title="No letter for this case">
      <p className="case-letter__why">{WHY[decision]}</p>
    </Card>
  );
}
