export default function MetricBoxes({ pd, rawProbability, pdId, rawId, style }) {
  return (
    <div className="metrics-row" style={style}>
      <div className="metric-box">
        <div className="metric-box-title">Calibrated PD</div>
        <div className="metric-box-val" id={pdId}>
          {(pd * 100).toFixed(2)}%
        </div>
      </div>
      <div className="metric-box">
        <div className="metric-box-title">Raw Model Score</div>
        <div className="metric-box-val" id={rawId}>
          {(rawProbability * 100).toFixed(2)}%
        </div>
      </div>
    </div>
  );
}
