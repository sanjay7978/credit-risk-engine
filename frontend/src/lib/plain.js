/**
 * The decision in one plain sentence pair, built only from the recorded decision, the PD and the
 * thresholds the API returned. Returns null whenever it can't be said truthfully: thresholds
 * unknown, a hard rule involved, or a decision that doesn't match the PD's band.
 */

/** The band a PD falls in; the same rule as src/decision.py. */
function band(value, approve, review) {
  if (value < approve) return 'APPROVE';
  return value < review ? 'MANUAL_REVIEW' : 'REJECT';
}

/** "N in 100", with decimals only when rounding would land on or cross a threshold. */
function chanceText(pd, approve, review) {
  const exact = Number((pd * 100).toFixed(6));
  const lines = [approve, review].map((t) => Number((t * 100).toFixed(6)));
  if (exact < 1 && lines[0] >= 1) return 'less than 1';
  for (let digits = 0; digits <= 4; digits += 1) {
    const rounded = Number(exact.toFixed(digits));
    if (lines.every((line) => rounded === exact || (rounded !== line && (rounded < line) === (exact < line)))) {
      return String(rounded);
    }
  }
  return null;
}

export function plainDecision({ decision, pd, thresholds, policyRules }) {
  const approve = thresholds?.approve_threshold;
  const review = thresholds?.review_threshold;
  if (![pd, approve, review].every(Number.isFinite) || policyRules?.length) return null;
  if (band(pd, approve, review) !== decision) return null;
  const chance = chanceText(pd, approve, review);
  if (chance === null) return null;
  const [low, high] = [approve, review].map((t) => Number((t * 100).toFixed(4)));
  const policy = {
    APPROVE: `Applications below ${low} in 100 are approved automatically, so this one was approved.`,
    MANUAL_REVIEW: `Applications between ${low} and ${high} in 100 go to a person, so this one did.`,
    REJECT: `Applications at ${high} in 100 or more are declined, so this one was.`,
  }[decision];
  return `The model estimates a ${chance} in 100 chance that this applicant has trouble repaying. ${policy}`;
}
