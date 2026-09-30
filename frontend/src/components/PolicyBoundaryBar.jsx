export default function PolicyBoundaryBar({ currentPd, simulatedPd = null, cfPd = null }) {
  const MAX_DISPLAY_PD = 0.40;
  const currentPct = Math.min(98, Math.max(2, (currentPd / MAX_DISPLAY_PD) * 100));
  const simPct = simulatedPd !== null ? Math.min(98, Math.max(2, (simulatedPd / MAX_DISPLAY_PD) * 100)) : null;
  const cfPct = cfPd !== null ? Math.min(98, Math.max(2, (cfPd / MAX_DISPLAY_PD) * 100)) : null;

  return (
    <div className="policy-boundary-wrapper" id="policy-boundary-visualizer">
      <div className="boundary-header">
        <span className="boundary-title">Decision Policy Calibration & Risk Boundaries</span>
        <span className="boundary-subtitle">Approve &lt; 10% | Review 10%–20% | Reject &gt; 20%</span>
      </div>

      <div className="boundary-track-container">
        <div className="boundary-track">
          <div className="boundary-segment seg-approve" style={{ width: '25%' }}>
            <span className="segment-label">APPROVE</span>
          </div>
          <div className="boundary-segment seg-review" style={{ width: '25%' }}>
            <span className="segment-label">MANUAL REVIEW</span>
          </div>
          <div className="boundary-segment seg-reject" style={{ width: '50%' }}>
            <span className="segment-label">REJECT</span>
          </div>

          {/* Current Calibrated PD Pin */}
          <div
            className="pd-pin pin-current"
            style={{ left: `${currentPct}%` }}
            id="pin-current-pd"
            title={`Current Calibrated PD: ${(currentPd * 100).toFixed(2)}%`}
          >
            <div className="pin-badge">Current {(currentPd * 100).toFixed(1)}%</div>
            <div className="pin-line" />
            <div className="pin-dot" />
          </div>

          {/* Simulated PD Pin (if active) */}
          {simPct !== null && (
            <div
              className={`pd-pin pin-simulated ${simulatedPd <= currentPd ? 'improved' : 'worsened'}`}
              style={{ left: `${simPct}%` }}
              id="pin-simulated-pd"
              title={`Simulated Calibrated PD: ${(simulatedPd * 100).toFixed(2)}%`}
            >
              <div className="pin-badge">Simulated {(simulatedPd * 100).toFixed(1)}%</div>
              <div className="pin-line" />
              <div className="pin-dot" />
            </div>
          )}

          {/* Counterfactual Scenario Pin (if active and no sim active) */}
          {cfPct !== null && simPct === null && (
            <div
              className="pd-pin pin-counterfactual"
              style={{ left: `${cfPct}%` }}
              id="pin-counterfactual-pd"
              title={`Target Scenario PD: ${(cfPd * 100).toFixed(2)}%`}
            >
              <div className="pin-badge">Scenario {(cfPd * 100).toFixed(1)}%</div>
              <div className="pin-line" />
              <div className="pin-dot" />
            </div>
          )}
        </div>
      </div>

      <div className="boundary-legend">
        <div className="legend-item">
          <span className="legend-swatch swatch-approve" />
          <span>&lt; 10% Auto-Approve</span>
        </div>
        <div className="legend-item">
          <span className="legend-swatch swatch-review" />
          <span>10% – 20% Underwriter Review</span>
        </div>
        <div className="legend-item">
          <span className="legend-swatch swatch-reject" />
          <span>&gt; 20% Adverse Policy Decision</span>
        </div>
      </div>
    </div>
  );
}
