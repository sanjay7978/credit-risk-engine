import Card from '../../design/components/Card';

const SUBTITLES = {
  REJECT: 'What the applicant would be told for this decline: the strongest adverse factors that may be stated, grouped by applicant characteristic.',
  MANUAL_REVIEW: 'What the applicant would be told if the underwriter declines: the strongest adverse factors that may be stated, grouped by applicant characteristic.',
};

/**
 * Principal reasons recorded with the case (src/reason_codes.py). Statements come from a
 * fixed list; factors that may not be stated are listed with the rationale, so a reviewer
 * can see what was deliberately left out.
 */
export default function PrincipalReasons({ principal, decision }) {
  const subtitle = SUBTITLES[decision] ?? SUBTITLES.REJECT;
  return (
    <Card
      as="section"
      id="reasons"
      className="reasons"
      aria-label="Principal reasons"
      eyebrow="Adverse-action preview"
      title="Principal reasons"
      subtitle={subtitle}
      footer={principal ? `Statements come from a fixed list with eligibility rules (${principal.version}). They name model factors, not causes, and have not had legal review.` : undefined}
    >
      {!principal ? (
        <p className="muted reasons__empty">
          Not available for this case: it was recorded before principal reasons were generated. The factors above are model attributions, not statements for the applicant.
        </p>
      ) : (
        <>
          {principal.reasons.length === 0 ? (
            <p className="muted reasons__empty">No factor with a statable reason raised the estimate.</p>
          ) : (
            <ol className="reasons__list">
              {principal.reasons.map((reason) => (
                <li key={reason.code} className="reasons__item">
                  <span className="reasons__statement">{reason.statement}</span>
                  <code className="mono reasons__code">{reason.code}</code>
                </li>
              ))}
            </ol>
          )}
          {principal.excluded.length > 0 && (
            <div className="reasons__excluded">
              <p className="reasons__label">Ranked as high but not stated</p>
              <ul className="reasons__excluded-list">
                {principal.excluded.map((item) => (
                  <li key={item.group}>
                    <span className="reasons__excluded-name">{item.label}</span>
                    <span className="reasons__excluded-why"> — {item.rationale}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </>
      )}
    </Card>
  );
}
