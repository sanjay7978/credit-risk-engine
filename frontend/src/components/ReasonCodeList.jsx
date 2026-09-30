export default function ReasonCodeList({ codes, id }) {
  return (
    <div className="reasons-list" id={id}>
      {codes && codes.map((code, idx) => (
        <div className="reason-item" key={idx}>
          <div className={`reason-indicator ${code.direction}`}>
            {code.direction === 'increases_risk' ? '+' : '−'}
          </div>
          <div>
            <div className="reason-text">{code.reason}</div>
            <div className="reason-feature">
              Feature: {code.feature} (SHAP: {code.shap_value > 0 ? `+${code.shap_value.toFixed(4)}` : code.shap_value.toFixed(4)})
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}
