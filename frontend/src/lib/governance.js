/**
 * What the system does and does not claim. Each line is verified against the code
 * (src/decision.py, src/calibration.py, src/explain.py, src/mlops/gates.py,
 * src/predict.py). Shared by the landing page and the Model & system page so both say the
 * same thing.
 */
export const GOVERNANCE = [
  ['Decision thresholds', 'Illustrative project settings (src/decision.py), not an approved credit policy or regulatory standard.'],
  ['Probability of default', 'XGBoost output calibrated with Platt scaling fitted on a held-out validation split.'],
  ['Explanations', 'TreeSHAP attributions on the uncalibrated model’s log-odds. They describe model behavior, not causes, and have not been reviewed as adverse-action reasons.'],
  ['Fairness screening', 'Four-fifths-rule screening runs in the promotion gates as an exploratory diagnostic. It records flagged cohorts but does not block promotion.'],
  ['Out-of-distribution checks', 'Implemented in the engine but not applied to API assessments; cases carry no OOD flag.'],
  ['Scenarios', 'What-if and nearest-scenario results are model-based, never recorded, and not recommendations.'],
];
