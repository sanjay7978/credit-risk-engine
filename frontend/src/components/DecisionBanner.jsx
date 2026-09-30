export default function DecisionBanner({ decision, riskCategory, label, id, valueId, badgeId }) {
  return (
    <div className={`decision-banner ${decision}`} id={id}>
      <div>
        <div className="decision-label">{label}</div>
        <div className="decision-val" id={valueId}>{decision.replace('_', ' ')}</div>
      </div>
      <div className={`risk-badge ${riskCategory}`} id={badgeId}>
        {riskCategory} Risk
      </div>
    </div>
  );
}
